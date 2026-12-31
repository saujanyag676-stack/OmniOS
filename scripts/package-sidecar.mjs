import { spawnSync } from 'node:child_process'
import { mkdirSync, copyFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { join, resolve } from 'node:path'

const root = fileURLToPath(new URL('..', import.meta.url))
const python =
  process.env.OMNIOS_PYTHON ||
  join(
    root,
    process.platform === 'win32'
      ? '.venv/Scripts/python.exe'
      : '.venv/bin/python',
  )
const suffix = process.platform === 'win32' ? '.exe' : ''
const version = spawnSync('rustc', ['-vV'], { encoding: 'utf8' })
const triple =
  process.env.OMNIOS_TARGET || version.stdout?.match(/^host: (\S+)$/m)?.[1]
if (!triple)
  throw new Error(
    'Install the Rust toolchain or set OMNIOS_TARGET for the build host.',
  )
const work = join(root, '.omnios-dev', 'package')
mkdirSync(work, { recursive: true })
const bundle = spawnSync(
  python,
  [
    '-m',
    'PyInstaller',
    '--noconfirm',
    '--onefile',
    '--noupx',
    '--name',
    'omnios-service',
    '--collect-submodules',
    'uvicorn',
    '--collect-submodules',
    'omnios',
    '--paths',
    join(root, 'backend'),
    '--workpath',
    join(work, 'build'),
    '--specpath',
    work,
    '--distpath',
    join(work, 'dist'),
    join(root, 'backend', 'service.py'),
  ],
  { cwd: root, stdio: 'inherit' },
)
if (bundle.status !== 0) process.exit(bundle.status || 1)
const out = join(root, 'src-tauri', 'binaries')
mkdirSync(out, { recursive: true })
copyFileSync(
  join(work, 'dist', 'omnios-service' + suffix),
  join(out, 'omnios-service-' + triple + suffix),
)

if (process.argv.includes('--desktop')) {
  const cli = join(root, 'node_modules', '@tauri-apps', 'cli', 'tauri.js')
  function tauri(...args) {
    const result = spawnSync(process.execPath, [cli, ...args], { cwd: root, stdio: 'inherit' })
    if (result.status !== 0) process.exit(result.status || 1)
  }

  if (triple.endsWith('-windows-gnullvm')) {
    // Tauri's NSIS auto-inclusion of the WebView2 loader only matches "-gnu".
    tauri('build', '--no-bundle')
    const metadata = spawnSync(
      'cargo',
      ['metadata', '--no-deps', '--format-version', '1', '--manifest-path', join(root, 'src-tauri', 'Cargo.toml')],
      { cwd: root, encoding: 'utf8' },
    )
    if (metadata.status !== 0) throw new Error('Could not locate the native release directory.')
    const loader = resolve(JSON.parse(metadata.stdout).target_directory, 'release', 'WebView2Loader.dll')
    tauri('bundle', '--config', JSON.stringify({ bundle: { resources: { [loader]: 'WebView2Loader.dll' } } }))
  } else {
    tauri('build')
  }
}
