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
const desktop = process.argv.includes('--desktop')
const windows =
  triple === 'x86_64-pc-windows-msvc' ||
  triple === 'x86_64-pc-windows-gnullvm' ||
  triple === 'x86_64-pc-windows-gnu'
if (desktop && windows) {
  const runtime = spawnSync(
    python,
    [join(root, 'scripts', 'package-runtime.py'), work],
    {
      cwd: root,
      env: { ...process.env, PYTHONPATH: join(root, 'backend') },
      stdio: 'inherit',
    },
  )
  if (runtime.status !== 0) process.exit(runtime.status || 1)
}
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

if (desktop) {
  const cli = join(root, 'node_modules', '@tauri-apps', 'cli', 'tauri.js')
  function tauri(...args) {
    const result = spawnSync(process.execPath, [cli, ...args], {
      cwd: root,
      stdio: 'inherit',
    })
    if (result.status !== 0) process.exit(result.status || 1)
  }

  if (windows) {
    tauri('build', '--no-bundle')
    const resources = {
      [join(work, 'runtime', 'qemu')]: 'qemu/',
      [join(work, 'runtime', 'media')]: 'media/',
      [join(work, 'runtime', 'third-party.md')]: 'third-party.md',
    }
    if (triple.endsWith('-windows-gnullvm')) {
      // Tauri's NSIS auto-inclusion of the WebView2 loader only matches "-gnu".
      const metadata = spawnSync(
        'cargo',
        [
          'metadata',
          '--no-deps',
          '--format-version',
          '1',
          '--manifest-path',
          join(root, 'src-tauri', 'Cargo.toml'),
        ],
        { cwd: root, encoding: 'utf8' },
      )
      if (metadata.status !== 0)
        throw new Error('Could not locate the native release directory.')
      const loader = resolve(
        JSON.parse(metadata.stdout).target_directory,
        'release',
        'WebView2Loader.dll',
      )
      resources[loader] = 'WebView2Loader.dll'
    }
    tauri('bundle', '--config', JSON.stringify({ bundle: { resources } }))
  } else {
    tauri('build')
  }
}
