import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Activity,
  ArrowDownLeft,
  ArrowUpRight,
  Box,
  ChevronRight,
  CirclePlus,
  Command,
  FlaskConical,
  Globe,
  Layers3,
  LayoutDashboard,
  Menu,
  Monitor,
  Moon,
  Search,
  Settings,
  Sparkles,
  Sun,
  X,
  Aperture,
  type LucideIcon,
} from 'lucide-react'
import { api } from './api'
import Dashboard from './Dashboard'
import Views from './Views'
import type {
  Page,
  Host,
  Environment,
  Run,
  Telemetry,
  WebSummary,
} from './model'

export const links: {
  page: Page
  label: string
  icon: LucideIcon
  group: string
}[] = [
  {
    page: 'dashboard',
    label: 'Dashboard',
    icon: LayoutDashboard,
    group: 'Workspace',
  },
  {
    page: 'environments',
    label: 'Environments',
    icon: Layers3,
    group: 'Workspace',
  },
  {
    page: 'create',
    label: 'Create Environment',
    icon: CirclePlus,
    group: 'Workspace',
  },
  {
    page: 'websites',
    label: 'Website Testing',
    icon: Globe,
    group: 'Developer tools',
  },
  {
    page: 'testing',
    label: 'Cross-Platform Testing',
    icon: FlaskConical,
    group: 'Developer tools',
  },
  {
    page: 'assistant',
    label: 'AI Assistant',
    icon: Sparkles,
    group: 'Developer tools',
  },
  {
    page: 'resources',
    label: 'Resource Monitor',
    icon: Activity,
    group: 'Developer tools',
  },
  {
    page: 'snapshots',
    label: 'Snapshots',
    icon: Aperture,
    group: 'Developer tools',
  },
  { page: 'settings', label: 'Settings', icon: Settings, group: 'Preferences' },
]
function currentPage(): Page {
  const slug = location.hash.slice(1).replace(/^\//, '').split('/')[0]
  return links.find((link) => link.page === slug)?.page || 'dashboard'
}

export default function App() {
  const [page, setPage] = useState<Page>(currentPage)
  const [theme, setTheme] = useState<'dark' | 'light'>(() =>
    localStorage.getItem('omnios-theme') === 'light' ? 'light' : 'dark',
  )
  const [mobile, setMobile] = useState(false)
  const [search, setSearch] = useState(false)
  const [query, setQuery] = useState('')
  const [host, setHost] = useState<Host>()
  const [environments, setEnvironments] = useState<Environment[]>([])
  const [runs, setRuns] = useState<Run[]>([])
  const [websiteRuns, setWebsiteRuns] = useState<WebSummary[]>([])
  const [telemetry, setTelemetry] = useState<Telemetry>({
    samples: [],
    errors: [],
  })
  const [failure, setFailure] = useState('')
  const [online, setOnline] = useState(false)
  const busy = useRef(false)
  const searchBox = useRef<HTMLDialogElement>(null)
  const refresh = useCallback(async () => {
    if (busy.current) return
    busy.current = true
    try {
      const [machine, envs, history, metrics, websites] = await Promise.all([
        api<Host>('/host'),
        api<Environment[]>('/environments'),
        api<Run[]>('/runs'),
        api<Telemetry>('/telemetry'),
        api<WebSummary[]>('/web/runs'),
      ])
      setHost(machine)
      setEnvironments(envs)
      setRuns(history)
      setWebsiteRuns(websites)
      setTelemetry(metrics)
      setFailure('')
      setOnline(true)
    } catch (error) {
      setFailure(error instanceof Error ? error.message : String(error))
      setOnline(false)
    } finally {
      busy.current = false
    }
  }, [])
  const navigate = (to: string) => {
    if (!links.some((link) => link.page === to.split('/')[0])) return
    location.hash = '/' + to
    setPage(currentPage())
    setMobile(false)
    setSearch(false)
    window.scrollTo(0, 0)
  }
  useEffect(() => {
    const onHash = () => {
      setPage(currentPage())
      setMobile(false)
    }
    const onKey = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setSearch((value) => !value)
        setQuery('')
      }
      if (event.key === 'Escape') setMobile(false)
    }
    window.addEventListener('hashchange', onHash)
    window.addEventListener('keydown', onKey)
    void refresh()
    const timer = window.setInterval(() => {
      if (!document.hidden) void refresh()
    }, 3000)
    return () => {
      clearInterval(timer)
      window.removeEventListener('hashchange', onHash)
      window.removeEventListener('keydown', onKey)
    }
  }, [refresh])
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('omnios-theme', theme)
  }, [theme])
  useEffect(() => {
    if (search) searchBox.current?.showModal()
    else searchBox.current?.close()
  }, [search])
  const title = links.find((link) => link.page === page)!.label
  useEffect(() => {
    document.title = title + ' · OmniOS'
  }, [title])
  const matches = links.filter((link) =>
    link.label.toLowerCase().includes(query.toLowerCase()),
  )
  return (
    <div className="app-shell">
      {mobile && (
        <button
          className="mobile-shade"
          aria-label="Close navigation"
          onClick={() => setMobile(false)}
        />
      )}
      <aside className={'sidebar' + (mobile ? ' open' : '')}>
        <a
          className="brand"
          href="#/dashboard"
          onClick={() => setMobile(false)}
          aria-label="OmniOS dashboard"
        >
          <img src="/mark.svg" alt="" />
          <span>
            Omni<span className="brand-os">OS</span>
          </span>
        </a>
        <nav aria-label="Main navigation">
          {['Workspace', 'Developer tools', 'Preferences'].map((group) => (
            <div className="nav-group" key={group}>
              <div className="nav-label">{group}</div>
              {links
                .filter((link) => link.group === group)
                .map(({ page: slug, label, icon: Icon }) => (
                  <a
                    href={'#/' + slug}
                    key={slug}
                    onClick={() => setMobile(false)}
                    className={'nav-link ' + (slug === page ? 'selected' : '')}
                    aria-current={slug === page ? 'page' : undefined}
                  >
                    <Icon size={17} />
                    <span>{label}</span>
                    {slug === page && <i />}
                  </a>
                ))}
            </div>
          ))}
        </nav>
        <div className="side-footer">
          <div className="side-device">
            <div className="device-icon">
              <Monitor size={18} />
            </div>
            <div>
              <strong>Local workspace</strong>
              <small>
                {online
                  ? 'Connected'
                  : failure
                    ? 'Disconnected'
                    : 'Connecting…'}
              </small>
            </div>
            <span className={'dot ' + (online ? 'live' : 'idle')} />
          </div>
          <div className="version">
            <span>OmniOS Desktop</span>
            <code>v0.2.0</code>
          </div>
        </div>
      </aside>
      <main className="main-column">
        <header className="topbar">
          <button
            className="icon-button mobile-menu"
            aria-label="Show navigation"
            onClick={() => setMobile(true)}
          >
            <Menu size={19} />
          </button>
          <div className="breadcrumbs">
            <Box size={16} />
            <span>Workspace</span>
            <ChevronRight size={13} />
            <strong>{title}</strong>
          </div>
          <div className="top-actions">
            <button
              className="search-btn"
              onClick={() => {
                setSearch(true)
                setQuery('')
              }}
            >
              <Search size={15} />
              <span>Search workspace</span>
              <kbd>Ctrl K</kbd>
            </button>
            <span className="top-divider" />
            <button
              className="icon-button"
              title={
                'Switch to ' + (theme === 'dark' ? 'light' : 'dark') + ' theme'
              }
              aria-label="Switch theme"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
            >
              {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
            </button>
          </div>
        </header>
        {failure && (
          <div role="alert" className="offline-banner">
            <strong>Connection issue</strong>
            <span>{failure}</span>
            <button onClick={() => void refresh()}>Retry</button>
          </div>
        )}
        {page === 'dashboard' ? (
          <Dashboard
            host={host}
            envs={environments}
            runs={runs}
            websiteRuns={websiteRuns}
            metrics={telemetry}
            online={online}
            navigate={navigate}
          />
        ) : (
          <Views
            key={page}
            page={page}
            navigate={navigate}
            refresh={() => void refresh()}
            theme={theme}
            setTheme={setTheme}
          />
        )}
      </main>
      <dialog
        className="command-dialog"
        ref={searchBox}
        onCancel={() => setSearch(false)}
        onClick={(e) => {
          if (e.target === searchBox.current) setSearch(false)
        }}
      >
        <div className="command-head">
          <Search size={19} />
          <input
            aria-label="Find a workspace page"
            value={query}
            autoFocus
            placeholder="Find a workspace page…"
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && matches[0]) navigate(matches[0].page)
            }}
          />
          <button
            className="icon-button"
            aria-label="Close search"
            onClick={() => setSearch(false)}
          >
            <X size={17} />
          </button>
        </div>
        <div className="command-results">
          {matches.map(({ page: slug, label, icon: Icon }) => (
            <button key={slug} onClick={() => navigate(slug)}>
              <Icon size={16} />
              {label}
              <ArrowUpRight size={14} />
            </button>
          ))}
          {!matches.length && <p>No matching pages.</p>}
        </div>
        <div className="command-footer">
          <Command size={13} /> Workspace navigation{' '}
          <span>
            <ArrowDownLeft size={13} /> Enter to open
          </span>
        </div>
      </dialog>
    </div>
  )
}
