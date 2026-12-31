import { useState } from 'react'
import {
  ArrowLeft,
  Check,
  ChevronRight,
  ClipboardCheck,
  Code2,
  Download,
  FileText,
  FlaskConical,
  GitBranch,
  HardDrive,
  KeyRound,
  Layers3,
  Play,
  Plus,
  Sparkles,
  Terminal,
} from 'lucide-react'
import { api } from '../api'
import {
  Button,
  Empty,
  Field,
  Header,
  Loading,
  Notice,
  Panel,
  PathField,
  Status,
  formatDate,
  json,
  useAction,
  useResource,
} from './shared'
import type { PageProps } from './shared'
import type { AssistantStatus, Env } from './models'

type Preset = 'python' | 'node' | 'cli' | 'script'
type Target = { username: string; key_path: string; host_fingerprint: string }
type Result = {
  environment_id: string
  name: string
  os: string
  status: string
  duration_seconds: number | null
  log: string
  error: string | null
  failures: string[]
}
type Run = {
  id: string
  project: string
  preset: Preset
  created_at: string
  status: string
  results: Result[]
}
const presets: Record<Preset, string> = {
  python: 'Python · pytest',
  node: 'Node.js · npm test',
  cli: 'Command-line executable',
  script: 'Shell script',
}

export function Testing({ navigate, refresh }: PageProps) {
  const runs = useResource<Run[]>('/runs', 3500)
  const guests = useResource<Env[]>('/environments', 6000)
  const action = useAction()
  const [creating, setCreating] = useState(false)
  const [selected, setSelected] = useState('')
  const [sourceType, setSourceType] = useState<'local' | 'git'>('local')
  const [source, setSource] = useState('')
  const [preset, setPreset] = useState<Preset>('python')
  const [args, setArgs] = useState('')
  const [timeout, setTimeoutValue] = useState(120)
  const [installDependencies, setInstallDependencies] = useState(false)
  const [targets, setTargets] = useState<Record<string, Target>>({})
  const detail = useResource<Run>(
    selected ? '/runs/' + selected : '',
    selected ? 3500 : 0,
  )
  const run = selected
    ? detail.value?.id === selected
      ? detail.value
      : runs.value?.find((r) => r.id === selected)
    : undefined
  const running = guests.value?.filter((e) => e.status === 'running') || []
  const eligibleTargets = Object.entries(targets).filter(([id]) =>
    running.some((env) => env.id === id),
  )
  function toggleTarget(id: string) {
    setTargets((prev) => {
      const next = { ...prev }
      if (next[id]) delete next[id]
      else next[id] = { username: '', key_path: '', host_fingerprint: '' }
      return next
    })
  }
  function updateTarget(id: string, field: keyof Target, value: string) {
    setTargets((prev) => ({ ...prev, [id]: { ...prev[id], [field]: value } }))
  }
  function submit() {
    void action.execute(async () => {
      const created = await api<Run>(
        '/runs',
        json({
          source_type: sourceType,
          source: source.trim(),
          preset,
          timeout_seconds: timeout,
          install_dependencies:
            (preset === 'python' || preset === 'node') && installDependencies,
          arguments: args
            .split(/\r?\n/)
            .map((a) => a.trim())
            .filter(Boolean),
          targets: eligibleTargets.map(([environment_id, values]) => ({
            environment_id,
            ...values,
          })),
        }),
      )
      runs.reload()
      refresh()
      setCreating(false)
      setSelected(created.id)
    })
  }
  function exportReport() {
    if (!run) return
    void action.execute(async () => {
      const markdown = await api<string>('/runs/' + run.id + '/report')
      const url = URL.createObjectURL(
        new Blob([markdown], { type: 'text/markdown' }),
      )
      const link = document.createElement('a')
      link.href = url
      link.download = 'omnios-' + run.id + '.md'
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    })
  }
  return (
    <>
      <Header
        title="Cross-Platform Testing"
        description="Run your project in isolated guests and compare the results."
      >
        {!creating && !selected && (
          <Button onClick={() => navigate('websites')}>Test a website</Button>
        )}
        {creating || selected ? (
          <Button
            icon={ArrowLeft}
            onClick={() => {
              setCreating(false)
              setSelected('')
            }}
          >
            All runs
          </Button>
        ) : (
          <Button
            variant="primary"
            icon={Plus}
            onClick={() => setCreating(true)}
          >
            New test run
          </Button>
        )}
      </Header>
      <Notice
        error={
          action.error ||
          (selected && detail.error) ||
          runs.error ||
          guests.error
        }
        retry={
          detail.error || runs.error || guests.error
            ? () => {
                detail.reload()
                runs.reload()
                guests.reload()
              }
            : undefined
        }
      />
      {creating ? (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            submit()
          }}
        >
          <div className="wv-two">
            <Panel title="Test configuration" icon={FlaskConical}>
              <div className="wv-body wv-stack">
                <div
                  className="wv-toggle"
                  role="group"
                  aria-label="Project source"
                >
                  <button
                    type="button"
                    aria-pressed={sourceType === 'local'}
                    onClick={() => {
                      setSourceType('local')
                      setSource('')
                    }}
                  >
                    <HardDrive size={15} />
                    Local project
                  </button>
                  <button
                    type="button"
                    aria-pressed={sourceType === 'git'}
                    onClick={() => {
                      setSourceType('git')
                      setSource('')
                    }}
                  >
                    <GitBranch size={15} />
                    Git repository
                  </button>
                </div>
                {sourceType === 'local' ? (
                  <PathField
                    label="Local project directory"
                    kind="project"
                    value={source}
                    onChange={setSource}
                    placeholder={'C:\\Projects\\my-app'}
                  />
                ) : (
                  <Field label="HTTPS repository URL">
                    <input
                      required
                      type="url"
                      value={source}
                      placeholder="https://github.com/owner/project"
                      onChange={(e) => setSource(e.target.value)}
                    />
                  </Field>
                )}
                <Field label="Test runner">
                  <select
                    value={preset}
                    onChange={(e) => {
                      setPreset(e.target.value as Preset)
                      setArgs('')
                    }}
                  >
                    {Object.entries(presets).map(([id, name]) => (
                      <option key={id} value={id}>
                        {name}
                      </option>
                    ))}
                  </select>
                </Field>
                {(preset === 'python' || preset === 'node') && (
                  <label className="wv-check">
                    <input
                      type="checkbox"
                      checked={installDependencies}
                      onChange={(e) => setInstallDependencies(e.target.checked)}
                    />
                    Install project dependencies in each guest
                  </label>
                )}
                <Field
                  label="Arguments"
                  hint={
                    preset === 'script' || preset === 'cli'
                      ? 'Enter a project-relative executable or script on the first line, then one argument per line.'
                      : 'Optional. Enter one argument per line.'
                  }
                >
                  <textarea
                    rows={3}
                    value={args}
                    onChange={(e) => setArgs(e.target.value)}
                    required={preset === 'cli' || preset === 'script'}
                    placeholder={
                      preset === 'script'
                        ? 'scripts/check.sh'
                        : preset === 'cli'
                          ? './bin/check'
                          : undefined
                    }
                  />
                </Field>
                <Field label="Timeout (seconds)">
                  <input
                    required
                    type="number"
                    min={5}
                    max={1800}
                    value={timeout || ''}
                    onChange={(e) => setTimeoutValue(Number(e.target.value))}
                  />
                </Field>
              </div>
            </Panel>
            <Panel title="Target environments" icon={Layers3}>
              <div className="wv-body wv-stack">
                {!guests.value && !guests.error && <Loading />}
                {guests.value && !running.length && (
                  <Empty
                    icon={Layers3}
                    title="No running environments"
                    detail="Start a Linux guest and enable its SSH server to run a test."
                    action="Open environments"
                    onAction={() => navigate('environments')}
                  />
                )}
                {running.map((env) => (
                  <div className="wv-target" key={env.id}>
                    <label className="wv-check">
                      <input
                        type="checkbox"
                        checked={!!targets[env.id]}
                        onChange={() => toggleTarget(env.id)}
                      />
                      <strong>{env.name}</strong>
                      <Status value={env.status} />
                    </label>
                    {targets[env.id] && (
                      <div className="wv-target-fields wv-stack">
                        <Field label="Guest username">
                          <input
                            required
                            value={targets[env.id].username}
                            onChange={(e) =>
                              updateTarget(env.id, 'username', e.target.value)
                            }
                          />
                        </Field>
                        <PathField
                          label="SSH key path on host"
                          kind="key"
                          hint="Choose a private key or the .pub file for a key loaded in ssh-agent."
                          placeholder={'C:\\Users\\you\\.ssh\\id_ed25519'}
                          value={targets[env.id].key_path}
                          onChange={(value) =>
                            updateTarget(env.id, 'key_path', value)
                          }
                        />
                        <Field label="Guest host-key fingerprint">
                          <input
                            required
                            placeholder="SHA256:…"
                            value={targets[env.id].host_fingerprint}
                            onChange={(e) =>
                              updateTarget(
                                env.id,
                                'host_fingerprint',
                                e.target.value,
                              )
                            }
                          />
                        </Field>
                      </div>
                    )}
                  </div>
                ))}
                {running.length > 0 && (
                  <details className="wv-details">
                    <summary>
                      <KeyRound size={15} /> SSH setup
                    </summary>
                    <p>
                      Install the test runner and SSH server in each guest. Add
                      your public key to the guest account's authorized_keys.
                      Read the guest fingerprint inside its console.
                    </p>
                    <pre>
                      ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub -E sha256
                    </pre>
                  </details>
                )}
              </div>
            </Panel>
          </div>
          <div className="wv-footer">
            <Button
              variant="primary"
              icon={Play}
              type="submit"
              disabled={action.busy || !eligibleTargets.length}
            >
              {action.busy ? 'Starting…' : 'Run tests'}
            </Button>
          </div>
        </form>
      ) : run ? (
        <>
          <Panel
            title={run.project}
            icon={FlaskConical}
            extra={<Status value={run.status} />}
          >
            <div className="wv-run-meta">
              <span>{presets[run.preset]}</span>
              <span>{formatDate(run.created_at)}</span>
              <Button
                icon={Download}
                onClick={exportReport}
                disabled={action.busy}
              >
                Export report
              </Button>
            </div>
            <div className="wv-body wv-stack">
              {run.results.map((result) => (
                <article key={result.environment_id} className="wv-result">
                  <div className="wv-result-head">
                    <strong>{result.name}</strong>
                    <Status value={result.status} />
                    <small>
                      {result.duration_seconds == null
                        ? '—'
                        : result.duration_seconds.toFixed(1) + ' s'}
                    </small>
                  </div>
                  <small>{result.os}</small>
                  {result.error && (
                    <p className="wv-errortext">{result.error}</p>
                  )}
                  {result.failures.length > 0 && (
                    <ul>
                      {result.failures.map((f, i) => (
                        <li key={i}>{f}</li>
                      ))}
                    </ul>
                  )}
                  {result.log && (
                    <details
                      className="wv-details"
                      open={result.status === 'failed'}
                    >
                      <summary>
                        <Terminal size={14} /> Execution log
                      </summary>
                      <pre>{result.log}</pre>
                    </details>
                  )}
                </article>
              ))}
            </div>
          </Panel>
        </>
      ) : (
        <Panel
          title="Test history"
          icon={ClipboardCheck}
          extra={
            runs.value && <span className="wv-count">{runs.value.length}</span>
          }
        >
          {!runs.value && !runs.error && <Loading />}
          {runs.value?.length === 0 && (
            <Empty
              icon={FlaskConical}
              title="No test runs yet"
              detail="Select a project and a running environment to record your first result."
              action="Configure a test run"
              onAction={() => setCreating(true)}
            />
          )}
          {runs.value?.map((r) => (
            <button
              className="wv-list-item"
              key={r.id}
              onClick={() => setSelected(r.id)}
            >
              <span className="wv-icon">
                <Code2 size={18} />
              </span>
              <span className="wv-item-main">
                <strong>{r.project}</strong>
                <small>
                  {presets[r.preset]} · {formatDate(r.created_at)}
                </small>
              </span>
              <Status value={r.status} />
              <ChevronRight size={16} />
            </button>
          ))}
        </Panel>
      )}
    </>
  )
}

type Analysis = {
  source: 'local' | 'local_model' | 'llm'
  summary: string
  findings: { cause: string; evidence: string; suggestion: string }[]
  tests: string[]
}
export function Assistant() {
  const runs = useResource<Run[]>('/runs')
  const [method, setMethod] = useState<Analysis['source']>('local')
  const service = useResource<AssistantStatus>(
    '/assistant/status',
    method === 'local_model' ? 1500 : 0,
  )
  const model = service.value?.local_model
  const [log, setLog] = useState('')
  const [mode, setMode] = useState<'log' | 'run'>('log')
  const [runId, setRunId] = useState('')
  const [result, setResult] = useState<Analysis>()
  const action = useAction()
  const download = useAction()
  async function install() {
    await download.execute(async () => {
      await api('/assistant/model', { method: 'POST' })
      service.reload()
    })
  }
  async function analyze() {
    await action.execute(async () => {
      setResult(undefined)
      setResult(
        await api<Analysis>(
          '/assistant/analyze',
          json({
            ...(mode === 'log' ? { log: log.trim() } : { run_id: runId }),
            use_llm: method === 'llm',
            use_local_model: method === 'local_model',
          }),
        ),
      )
    })
  }
  return (
    <>
      <Header
        title="AI Assistant"
        description="Investigate compatibility failures and find a test to verify each potential cause."
      />
      <Notice error={action.error || download.error || service.error || runs.error} />
      <div className="wv-two">
        <Panel title="Analysis input" icon={Terminal}>
          <form
            className="wv-body wv-stack"
            onSubmit={(e) => {
              e.preventDefault()
              void analyze()
            }}
          >
            <div
              className="wv-toggle"
              role="group"
              aria-label="Analysis source"
            >
              <button
                type="button"
                aria-pressed={mode === 'log'}
                onClick={() => setMode('log')}
              >
                <Terminal size={15} />
                Paste a log
              </button>
              <button
                type="button"
                aria-pressed={mode === 'run'}
                onClick={() => setMode('run')}
              >
                <FileText size={15} />
                Test report
              </button>
            </div>
            {mode === 'log' ? (
              <Field label="Error log">
                <textarea
                  required
                  rows={12}
                  maxLength={65536}
                  value={log}
                  onChange={(e) => setLog(e.target.value)}
                  placeholder="Paste the traceback or error output here…"
                />
              </Field>
            ) : (
              <Field label="Test run">
                <select
                  required
                  value={runId}
                  onChange={(e) => setRunId(e.target.value)}
                >
                  <option value="">Select a recorded run</option>
                  {runs.value?.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.project} · {formatDate(r.created_at)}
                    </option>
                  ))}
                </select>
              </Field>
            )}
            <Field label="Analysis method">
              <select
                value={method}
                disabled={action.busy}
                onChange={(event) => setMethod(event.target.value as Analysis['source'])}
              >
                <option value="local">Quick checks</option>
                <option value="local_model">Local AI · No API key</option>
                <option value="llm" disabled={!service.value?.llm_configured}>
                  Cloud AI{service.value?.llm_configured ? ' · ' + service.value.model : ' · API key required'}
                </option>
              </select>
            </Field>
            {method === 'local_model' && model && (
              <div className="wv-stack">
                <p className="wv-hint">
                  {model.state === 'unsupported'
                    ? 'Local AI requires Windows or Linux x64.'
                    : model.name + ' runs offline on your CPU. Logs stay on this computer.'}
                </p>
                {model.state === 'downloading' && (
                  <p role="status">Downloading local AI… {model.progress}%</p>
                )}
                {model.state === 'failed' && <Notice error={model.error} />}
                {(model.state === 'missing' || model.state === 'failed') && (
                  <Button type="button" icon={Download} onClick={install} disabled={download.busy}>
                    {model.state === 'failed' ? 'Retry download' : 'Download model'} ·{' '}
                    {(model.size_bytes / 1e9).toFixed(2)} GB
                  </Button>
                )}
              </div>
            )}
            {method === 'llm' && (
              <p className="wv-hint">Cloud AI sends the selected input to OpenAI and may incur API charges.</p>
            )}
            <Button
              type="submit"
              variant="primary"
              icon={Sparkles}
              disabled={
                action.busy ||
                !service.value ||
                (method === 'local_model' && model?.state !== 'ready') ||
                (mode === 'log' ? !log.trim() : !runId)
              }
            >
              {action.busy ? 'Analyzing…' : 'Analyze errors'}
            </Button>
          </form>
        </Panel>
        <Panel
          title="Analysis"
          icon={Sparkles}
          extra={
            result && (
              <span className="wv-count">
                {result.source === 'llm' ? 'Cloud AI' : result.source === 'local_model' ? 'Local AI' : 'Quick checks'}
              </span>
            )
          }
        >
          {!result ? (
            action.busy ? (
              <Loading />
            ) : (
              <Empty
                icon={Sparkles}
                title="Ready to analyze"
                detail="Add a log or a test report to see potential causes, evidence, and suggested tests."
              />
            )
          ) : (
            <div className="wv-body wv-analysis">
              <p>{result.summary}</p>
              {result.findings.map((f, i) => (
                <article key={i}>
                  <small>Potential cause</small>
                  <h3>{f.cause}</h3>
                  <blockquote>{f.evidence}</blockquote>
                  <p>{f.suggestion}</p>
                </article>
              ))}
              {result.tests.length > 0 && <h3>Tests to verify</h3>}
              {result.tests.map((t, i) => (
                <p key={i} className="wv-test-tip">
                  <Check size={15} />
                  {t}
                </p>
              ))}
            </div>
          )}
        </Panel>
      </div>
    </>
  )
}
