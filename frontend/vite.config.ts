import { defineConfig, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import { spawn } from 'node:child_process'
import { randomBytes } from 'node:crypto'
import { createInterface } from 'node:readline'
import { fileURLToPath } from 'node:url'
import { resolve } from 'node:path'
import http from 'node:http'

const root = fileURLToPath(new URL('..', import.meta.url))

function localService(): Plugin {
  return {
    name: 'omnios-local-service',
    configureServer(server) {
      if (process.env.TAURI_ENV_PLATFORM) return
      const token = randomBytes(32).toString('hex')
      const python =
        process.env.OMNIOS_PYTHON ||
        resolve(
          root,
          process.platform === 'win32'
            ? '.venv/Scripts/python.exe'
            : '.venv/bin/python',
        )
      const child = spawn(python, ['-u', resolve(root, 'backend/service.py')], {
        cwd: root,
        windowsHide: true,
        stdio: ['ignore', 'pipe', 'inherit'],
        env: {
          ...process.env,
          OMNIOS_DATA_DIR:
            process.env.OMNIOS_DATA_DIR || resolve(root, '.omnios-dev', 'data'),
          OMNIOS_SESSION_TOKEN: token,
          OMNIOS_PORT: '0',
          OMNIOS_PARENT_PID: String(process.pid),
        },
      })
      let port = 0
      let failure = 'Starting the local service'
      child.on('error', (error) => {
        failure =
          'Python service could not start. Install backend dependencies. ' +
          error.message
      })
      child.on('exit', () => {
        port = 0
        failure = 'Local service stopped. Check the development terminal.'
      })
      createInterface({ input: child.stdout }).on('line', (line) => {
        try {
          const msg = JSON.parse(line)
          if (Number.isInteger(msg.port)) port = msg.port
        } catch {
          /* service diagnostics use stderr */
        }
      })
      server.httpServer?.on('close', () => child.kill())
      process.once('exit', () => child.kill())
      server.middlewares.use('/api', (req, res) => {
        const hostname = req.headers.host?.split(':')[0]
        const origin = req.headers.origin
        if (
          !['localhost', '127.0.0.1'].includes(hostname || '') ||
          (origin && origin !== 'http://' + req.headers.host) ||
          req.headers['x-omnios-client'] !== 'workspace'
        ) {
          res.writeHead(403).end()
          return
        }
        const unavailable = () => {
          if (!res.headersSent)
            res.writeHead(503, { 'Content-Type': 'application/json' })
          res.end(JSON.stringify({ detail: failure }))
        }
        if (!port) {
          unavailable()
          return
        }
        const upstream = http.request(
          {
            hostname: '127.0.0.1',
            port,
            path: '/api' + req.url,
            method: req.method,
            headers: {
              authorization: 'Bearer ' + token,
              'content-type': req.headers['content-type'] || 'application/json',
            },
          },
          (response) => {
            res.writeHead(response.statusCode || 502, response.headers)
            response.pipe(res)
          },
        )
        upstream.on('error', unavailable)
        req.pipe(upstream)
      })
    },
  }
}
export default defineConfig({
  root: resolve(root, 'frontend'),
  plugins: [react(), localService()],
  clearScreen: false,
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    cors: false,
    fs: {
      strict: true,
      allow: [resolve(root, 'frontend'), resolve(root, 'node_modules')],
    },
  },
  build: { outDir: 'dist', emptyOutDir: true },
})
