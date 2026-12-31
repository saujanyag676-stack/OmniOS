import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  ArrowUpRight,
  CheckCircle2,
  Download,
  Expand,
  Globe,
  History,
  Laptop,
  Play,
  Plus,
  RefreshCw,
  X,
} from 'lucide-react'
import { api } from '../api'
import type { WebSummary } from '../model'
import {
  Button,
  Field,
  Header,
  Loading,
  Notice,
  Panel,
  Status,
  errorMessage,
  formatDate,
  json,
  useAction,
  useResource,
} from './shared'
import type { PageProps } from './shared'
import './websites.css'

type Target = WebSummary['targets'][number]
type Check = {
  url: string
  expected_text: string
  viewport: 'desktop' | 'mobile'
}
type Outcome = {
  target: Target
  status: string
  browser: string
  os_version?: string
  duration_ms?: number
  title?: string
  http_status?: number
  failures: string[]
  log: string[]
  screenshot: boolean
}
type WebRun = Omit<WebSummary, 'url'> & {
  check: Check
  results: Outcome[]
  repository: string
  workflow_id: number | null
  report_ready: boolean
  sync_error?: string
}
type Settings = { windows: boolean; github_cli: boolean; repository: string }

const labels = {
  windows: ['Windows', 'Edge · This computer'],
  ubuntu: ['Ubuntu', 'Chrome · GitHub Actions'],
  macos: ['macOS', 'WebKit · GitHub Actions'],
}
const targets: Target[] = ['windows', 'ubuntu', 'macos']

function NewCheck({
  settings,
  onStart,
}: {
  settings: Settings
  onStart: (id: string) => void
}) {
  const [url, setUrl] = useState('')
  const [expected, setExpected] = useState('')
  const [viewport, setViewport] = useState<Check['viewport']>('desktop')
  const [selection, setSelection] = useState<Target[]>(
    settings.windows ? ['windows'] : [],
  )
  const [repository, setRepository] = useState(settings.repository)
  const [consent, setConsent] = useState(false)
  const action = useAction()
  const remote = selection.some((target) => target !== 'windows')
  const canRun =
    url.trim() &&
    selection.length &&
    (!remote || (consent && settings.github_cli && repository.trim()))
  function toggle(target: Target) {
    setSelection(
      selection.includes(target)
        ? selection.filter((t) => t !== target)
        : [...selection, target],
    )
    setConsent(false)
  }
  function start() {
    void action.execute(async () => {
      const result = await api<{ id: string }>(
        '/web/runs',
        json({
          check: { url: url.trim(), expected_text: expected.trim(), viewport },
          targets: targets.filter((target) => selection.includes(target)),
          repository: remote ? repository.trim() : settings.repository,
          public_consent: remote && consent,
        }),
      )
      onStart(result.id)
    })
  }
  return (
    <Panel title="New website check" icon={Globe}>
      <form
        className="wv-body wv-stack"
        onSubmit={(e) => {
          e.preventDefault()
          start()
        }}
      >
        <Field
          label="Website URL"
          hint={
            remote
              ? 'Use a public HTTPS address without credentials, query parameters or fragments.'
              : 'Use an HTTP or HTTPS URL. Localhost works on Windows.'
          }
        >
          <input
            type="url"
            placeholder="https://your-site.com"
            required
            maxLength={2048}
            value={url}
            onChange={(e) => {
              setUrl(e.target.value)
              setConsent(false)
            }}
          />
        </Field>
        <div className="wv-two">
          <Field label="Expected text (optional)">
            <input
              maxLength={160}
              placeholder="A heading or button label"
              value={expected}
              onChange={(e) => {
                setExpected(e.target.value)
                setConsent(false)
              }}
            />
          </Field>
          <Field label="Viewport">
            <select
              value={viewport}
              onChange={(e) => setViewport(e.target.value as Check['viewport'])}
            >
              <option value="desktop">Desktop · 1366 × 768</option>
              <option value="mobile">Narrow screen · 390 × 844</option>
            </select>
          </Field>
        </div>
        <div className="wv-section-title">
          <h3>Test targets</h3>
          <button
            type="button"
            className="wv-link"
            onClick={() => {
              setSelection(settings.windows ? targets : targets.slice(1))
              setConsent(false)
            }}
          >
            Select all
          </button>
        </div>
        <div className="web-grid">
          {targets.map((target) => (
            <label
              key={target}
              className={
                'web-target ' + (selection.includes(target) ? 'selected' : '')
              }
            >
              <input
                type="checkbox"
                checked={selection.includes(target)}
                disabled={target === 'windows' && !settings.windows}
                onChange={() => toggle(target)}
              />
              <span>
                <strong>{labels[target][0]}</strong>
                <small>{labels[target][1]}</small>
              </span>
            </label>
          ))}
        </div>
        {remote && (
          <div className="web-remote wv-stack wv-tight">
            <Field
              label="Public GitHub repository"
              hint="Use a public OmniOS fork with Actions enabled and write access. Sign in with GitHub CLI using gh auth login."
            >
              <input
                required
                value={repository}
                onChange={(e) => {
                  setRepository(e.target.value)
                  setConsent(false)
                }}
                placeholder="owner/repository"
              />
            </Field>
            {!settings.github_cli && (
              <Notice error="GitHub CLI is missing. Install it and sign in, then reopen OmniOS." />
            )}
            <label className="wv-check">
              <input
                type="checkbox"
                checked={consent}
                onChange={(e) => setConsent(e.target.checked)}
              />
              I agree to share this URL, expected text, screenshots and logs in
              a public GitHub Actions run.
            </label>
          </div>
        )}
        <Notice error={action.error} />
        <div className="wv-tools">
          <Button
            type="submit"
            variant="primary"
            disabled={!canRun || action.busy}
            icon={Play}
          >
            {action.busy ? 'Starting…' : 'Run website check'}
          </Button>
          <small>
            Checks page load, visible text, JavaScript errors and horizontal
            overflow.
          </small>
        </div>
      </form>
    </Panel>
  )
}

function Screenshot({ run, result }: { run: string; result: Outcome }) {
  const [source, setSource] = useState('')
  const [error, setError] = useState('')
  const modal = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    let active = true
    let url = ''
    api<Blob>('/web/runs/' + run + '/' + result.target + '/screen')
      .then((blob) => {
        if (active) {
          url = URL.createObjectURL(blob)
          setSource(url)
        }
      })
      .catch((e) => {
        if (active) setError(errorMessage(e))
      })
    return () => {
      active = false
      if (url) URL.revokeObjectURL(url)
    }
  }, [run, result.target])
  if (error) return <Notice error={error} />
  if (!source) return <Loading />
  const title = labels[result.target][0] + ' screenshot'
  return (
    <>
      <button
        className="web-preview"
        onClick={() => modal.current?.showModal()}
        aria-label={'Enlarge ' + title}
      >
        <img src={source} alt={title} />
        <Expand size={16} />
      </button>
      <dialog
        className="web-modal"
        ref={modal}
        onClick={(e) => {
          if (e.target === modal.current) modal.current.close()
        }}
      >
        <div className="wv-section-title">
          <h3>{title}</h3>
          <Button icon={X} onClick={() => modal.current?.close()}>
            Close
          </Button>
        </div>
        <img src={source} alt={title} />
      </dialog>
    </>
  )
}

function Results({ run }: { run: WebRun }) {
  const action = useAction()
  const finished = run.results.filter(
    (r) => r.status === 'passed' || r.status === 'failed',
  ).length
  const complete =
    run.report_ready &&
    (run.status === 'passed' || run.status === 'failed') &&
    finished === run.targets.length &&
    run.targets.every((target) => run.results.some((r) => r.target === target))
  const workflow =
    run.workflow_id &&
    'https://github.com/' + run.repository + '/actions/runs/' + run.workflow_id
  function exportReport() {
    if (!complete) return
    void action.execute(async () => {
      const blob = await api<Blob>('/web/runs/' + run.id + '/report')
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = 'omnios-website-' + run.id + '.zip'
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    })
  }
  return (
    <>
      <Panel
        title="Website comparison"
        icon={Globe}
        extra={<Status value={run.status} />}
      >
        <div className="wv-body wv-stack wv-tight">
          <strong className="web-url">{run.check.url}</strong>
          <div className="wv-tools">
            <small>
              {formatDate(run.created_at)} ·{' '}
              {run.check.viewport === 'desktop' ? '1366 × 768' : '390 × 844'} ·{' '}
              {finished} of {run.targets.length} finished
            </small>
            {workflow && (
              <a
                className="web-action"
                href={workflow}
                target="_blank"
                rel="noopener noreferrer"
              >
                GitHub run <ArrowUpRight size={13} />
              </a>
            )}
            <Button
              icon={Download}
              disabled={!complete || action.busy}
              onClick={exportReport}
            >
              Export report
            </Button>
          </div>
          {!complete && !run.sync_error && (
            <small role="status">
              {finished !== run.targets.length
                ? 'Export will be available after every selected test finishes.'
                : run.status === 'running'
                  ? 'Waiting for final workflow confirmation.'
                  : 'The report is incomplete. A screenshot is missing.'}
            </small>
          )}
          <Notice error={run.sync_error} />
          {run.check.expected_text && (
            <small>Expected text · {run.check.expected_text}</small>
          )}
          <Notice error={action.error} />
        </div>
      </Panel>
      <div className="web-grid">
        {run.results.map((r) => (
          <Panel
            key={r.target}
            title={labels[r.target][0]}
            icon={Laptop}
            extra={<Status value={r.status} />}
          >
            <div className="wv-body wv-stack wv-tight">
              <small>
                {r.browser}
                {r.os_version ? ' · OS ' + r.os_version : ''}
              </small>
              {r.duration_ms !== undefined && (
                <strong>
                  {r.http_status ? 'HTTP ' + r.http_status + ' · ' : ''}
                  {(r.duration_ms / 1000).toFixed(2)} s
                </strong>
              )}
              {r.screenshot && <Screenshot run={run.id} result={r} />}
              {r.status === 'running' || r.status === 'queued' ? (
                <small>
                  {r.target === 'windows'
                    ? 'Running in local Edge…'
                    : 'Waiting for GitHub Actions…'}
                </small>
              ) : (
                <>
                  {r.title && <h3 className="web-url">{r.title}</h3>}
                  {r.failures.map((message, i) => (
                    <Notice key={i} error={message} />
                  ))}
                  {r.status === 'passed' && (
                    <span className="web-success">
                      <CheckCircle2 size={14} />
                      All page checks passed
                    </span>
                  )}
                  {r.log.length > 0 && (
                    <details>
                      <summary>Browser log ({r.log.length})</summary>
                      <pre>{r.log.join('\n')}</pre>
                    </details>
                  )}
                </>
              )}
            </div>
          </Panel>
        ))}
      </div>
    </>
  )
}

export function Websites({ navigate, refresh }: PageProps) {
  const [id, setId] = useState(() => location.hash.split('/')[2] || '')
  const [creating, setCreating] = useState(false)
  const settings = useResource<Settings>('/web/settings')
  const history = useResource<WebSummary[]>('/web/runs', 5000)
  const detail = useResource<WebRun>(id ? '/web/runs/' + id : '', 3500)
  useEffect(() => {
    const update = () => {
      setId(location.hash.split('/')[2] || '')
      setCreating(false)
    }
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  const showForm = !id && (creating || history.value?.length === 0)
  const selected = detail.value?.id === id ? detail.value : undefined
  return (
    <>
      <Header
        title="Website Testing"
        description="Run the same page checks across browsers and compare their screenshots."
      >
        {id || creating ? (
          <Button
            icon={ArrowLeft}
            onClick={() => {
              setCreating(false)
              navigate('websites')
            }}
          >
            All runs
          </Button>
        ) : (
          <Button
            icon={Plus}
            variant="primary"
            onClick={() => setCreating(true)}
          >
            New website check
          </Button>
        )}
      </Header>
      <Notice
        error={history.error || settings.error || (id ? detail.error : '')}
        retry={() => {
          history.reload()
          settings.reload()
          detail.reload()
        }}
      />
      {id ? (
        selected ? (
          <Results key={id} run={selected} />
        ) : (
          <Loading />
        )
      ) : showForm ? (
        settings.value ? (
          <NewCheck
            settings={settings.value}
            onStart={(run) => {
              history.reload()
              refresh()
              navigate('websites/' + run)
            }}
          />
        ) : (
          <Loading />
        )
      ) : (
        <Panel
          title="Website runs"
          icon={History}
          extra={
            <Button icon={RefreshCw} onClick={history.reload}>
              Refresh
            </Button>
          }
        >
          {!history.value && <Loading />}
          {history.value?.map((run) => (
            <button
              key={run.id}
              className="wv-list-item"
              onClick={() => navigate('websites/' + run.id)}
            >
              <span className="wv-icon">
                <Globe size={17} />
              </span>
              <span className="wv-item-main">
                <strong>{run.url}</strong>
                <small>
                  {run.targets.map((target) => labels[target][0]).join(' · ')} ·{' '}
                  {formatDate(run.created_at)}
                </small>
              </span>
              <Status value={run.status} />
            </button>
          ))}
        </Panel>
      )}
    </>
  )
}
