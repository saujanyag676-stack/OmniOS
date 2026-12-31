import { useEffect, useState } from 'react'
import {
  Activity,
  AppWindow,
  Box,
  Camera,
  Check,
  Cpu,
  Database,
  Disc3,
  HardDrive,
  History,
  Layers3,
  MemoryStick,
  Monitor,
  Moon,
  Play,
  Plus,
  RotateCcw,
  Search,
  Settings2,
  ShieldCheck,
  Square,
  Sun,
  Terminal,
  Trash2,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { api } from '../api'
import type { AssistantStatus, Env, Host, Snapshot } from './models'
import { engineLabel, gib } from './models'
import {
  Button,
  Empty,
  Field,
  Header,
  Loading,
  Notice,
  Panel,
  Status,
  formatDate,
  json,
  useAction,
  useResource,
} from './shared'
import type { PageProps } from './shared'

export function Environments({ navigate, refresh }: PageProps) {
  const machines = useResource<Env[]>('/environments', 5000)
  const [search, setSearch] = useState('')
  const [confirm, setConfirm] = useState('')
  const action = useAction()
  const visible = machines.value?.filter((e) =>
    (e.name + ' ' + e.os + ' ' + e.engine)
      .toLowerCase()
      .includes(search.toLowerCase()),
  )
  function change(env: Env, operation: string) {
    const removing = operation === 'delete'
    void action.execute(
      async () => {
        await api(
          '/environments/' + env.id + (removing ? '' : '/' + operation),
          {
            method: removing ? 'DELETE' : 'POST',
          },
        )
        setConfirm('')
        machines.reload()
        refresh()
      },
      env.name +
        (removing
          ? ' was deleted.'
          : operation === 'console'
            ? ' console opened.'
            : ' · ' + operation + ' requested.'),
    )
  }
  return (
    <>
      <Header
        title="Environments"
        description="Manage your virtual machines and open a guest console."
      >
        <Button
          variant="primary"
          icon={Plus}
          onClick={() => navigate('create')}
        >
          Create environment
        </Button>
      </Header>
      <Notice
        error={machines.error || action.error}
        text={action.notice}
        retry={machines.error ? machines.reload : undefined}
      />
      <Panel
        title="Environment library"
        icon={Layers3}
        extra={
          machines.value && (
            <span className="wv-count">{machines.value.length}</span>
          )
        }
      >
        {!!machines.value?.length && (
          <div className="wv-search">
            <Search size={16} />
            <input
              aria-label="Search environments"
              placeholder="Search environments…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        )}
        {!machines.value && !machines.error && <Loading />}
        {machines.value?.length === 0 && (
          <Empty
            icon={Box}
            title="Create your first environment"
            detail="Choose a Linux image, assign resources, and launch a guest from this workspace."
            action="Create environment"
            onAction={() => navigate('create')}
          />
        )}
        {!!machines.value?.length && !visible?.length && (
          <div className="wv-body">No environments match your search.</div>
        )}
        {visible?.map((env) => (
          <article className="wv-env" key={env.id}>
            <div className="wv-section-title">
              <div className="wv-env-name">
                <span className="wv-icon">
                  <Monitor size={20} />
                </span>
                <div>
                  <h3>{env.name}</h3>
                  <small>
                    {env.os} · {engineLabel(env.engine)}
                  </small>
                </div>
              </div>
              <Status value={env.status} />
            </div>
            <div className="wv-tags">
              <span>
                <Cpu size={13} />
                {env.cpu} vCPU
              </span>
              <span>
                <MemoryStick size={13} />
                {gib(env.memory_mb / 1024)} RAM
              </span>
              <span>
                <Database size={13} />
                {gib(env.disk_gb)} disk
              </span>
            </div>
            {env.status === 'unavailable' && (
              <p className="wv-hint">
                OmniOS could not read this guest's state. Check the
                virtualization engine in Settings.
              </p>
            )}
            <div className="wv-tools">
              {env.status === 'stopped' && (
                <Button
                  icon={Play}
                  disabled={action.busy}
                  onClick={() => change(env, 'start')}
                >
                  Start
                </Button>
              )}
              {env.status === 'stopped' && (
                <Button
                  icon={Disc3}
                  disabled={action.busy}
                  onClick={() =>
                    void action.execute(
                      async () => {
                        await api(
                          '/environments/' + env.id + '/installer',
                          json({ attached: !env.installer_attached }),
                        )
                        machines.reload()
                        refresh()
                      },
                      env.installer_attached
                        ? 'Installation media ejected.'
                        : 'Installation media attached.',
                    )
                  }
                >
                  {env.installer_attached ? 'Eject ISO' : 'Attach ISO'}
                </Button>
              )}
              {env.status === 'running' && (
                <>
                  <Button
                    icon={AppWindow}
                    disabled={action.busy}
                    onClick={() => change(env, 'console')}
                  >
                    Open console
                  </Button>
                  <Button
                    icon={Square}
                    disabled={action.busy}
                    onClick={() => change(env, 'stop')}
                  >
                    Shut down
                  </Button>
                  <Button
                    icon={RotateCcw}
                    disabled={action.busy}
                    onClick={() => change(env, 'restart')}
                  >
                    Restart
                  </Button>
                </>
              )}
              {env.status === 'stopped' && (
                <Button
                  variant="ghost"
                  icon={Trash2}
                  disabled={action.busy}
                  onClick={() => setConfirm(env.id)}
                >
                  Delete
                </Button>
              )}
              {env.status === 'unavailable' && (
                <Button icon={Settings2} onClick={() => navigate('settings')}>
                  Engine settings
                </Button>
              )}
            </div>
            {confirm === env.id && (
              <div className="wv-confirm">
                <p>
                  Delete <strong>{env.name}</strong>, its virtual disk, and its
                  snapshots? This permanently removes the guest's data.
                </p>
                <div className="wv-tools">
                  <Button disabled={action.busy} onClick={() => setConfirm('')}>
                    Cancel
                  </Button>
                  <Button
                    variant="danger"
                    disabled={action.busy}
                    onClick={() => change(env, 'delete')}
                  >
                    Delete environment
                  </Button>
                </div>
              </div>
            )}
          </article>
        ))}
      </Panel>
    </>
  )
}

export function Snapshots({ navigate, refresh }: PageProps) {
  const machines = useResource<Env[]>('/environments', 5000)
  const snapshots = useResource<Snapshot[]>('/snapshots', 5000)
  const action = useAction()
  const [envId, setEnvId] = useState('')
  const [name, setName] = useState('')
  const [selected, setSelected] = useState<{
    item: Snapshot
    operation: 'restore' | 'delete'
  }>()
  const stopped = machines.value?.filter((e) => e.status === 'stopped') || []
  const chosen = stopped.some((e) => e.id === envId)
    ? envId
    : stopped[0]?.id || ''
  async function createSnapshot() {
    await action.execute(async () => {
      await api(
        '/environments/' + chosen + '/snapshots',
        json({ name: name.trim() }),
      )
      setName('')
      snapshots.reload()
      refresh()
    }, 'Snapshot saved.')
  }
  async function updateSnapshot() {
    if (!selected) return
    const { item, operation } = selected
    await action.execute(
      async () => {
        const path = '/environments/' + item.env_id + '/snapshots/' + item.id
        await api(operation === 'restore' ? path + '/restore' : path, {
          method: operation === 'restore' ? 'POST' : 'DELETE',
        })
        setSelected(undefined)
        snapshots.reload()
        refresh()
      },
      operation === 'restore' ? 'Snapshot restored.' : 'Snapshot deleted.',
    )
  }
  return (
    <>
      <Header
        title="Snapshots"
        description="Save a recovery point before changing a guest. Snapshots depend on its virtual disk. Keep full backups separately."
      />
      <Notice
        error={action.error || machines.error || snapshots.error}
        text={action.notice}
      />
      <div className="wv-split">
        <Panel
          title="Snapshot history"
          icon={History}
          extra={
            snapshots.value && (
              <span className="wv-count">{snapshots.value.length}</span>
            )
          }
        >
          {!snapshots.value && !snapshots.error && <Loading />}
          {snapshots.value?.length === 0 && (
            <Empty
              title="No snapshots yet"
              detail="A saved recovery point will appear here with its guest and creation time."
              icon={Camera}
            />
          )}
          {snapshots.value?.map((s) => {
            const env = machines.value?.find((e) => e.id === s.env_id)
            return (
              <article className="wv-env" key={s.env_id + s.id}>
                <div className="wv-env-name">
                  <span className="wv-icon">
                    <Camera size={18} />
                  </span>
                  <div>
                    <h3>{s.name}</h3>
                    <small>
                      {env?.name || s.env_id} · {formatDate(s.created_at)}
                    </small>
                  </div>
                </div>
                <div className="wv-tools">
                  <Button
                    icon={RotateCcw}
                    disabled={action.busy || env?.status !== 'stopped'}
                    onClick={() =>
                      setSelected({ item: s, operation: 'restore' })
                    }
                  >
                    Restore
                  </Button>
                  <Button
                    icon={Trash2}
                    variant="ghost"
                    disabled={action.busy || env?.status !== 'stopped'}
                    onClick={() =>
                      setSelected({ item: s, operation: 'delete' })
                    }
                  >
                    Delete
                  </Button>
                </div>
                {selected?.item.id === s.id &&
                  selected.item.env_id === s.env_id && (
                    <div className="wv-confirm">
                      <p>
                        {selected.operation === 'restore'
                          ? 'Restore this guest to the saved recovery point? Changes made since then will be lost.'
                          : 'Permanently delete this recovery point?'}
                      </p>
                      <div className="wv-tools">
                        <Button
                          disabled={action.busy}
                          onClick={() => setSelected(undefined)}
                        >
                          Cancel
                        </Button>
                        <Button
                          variant="danger"
                          disabled={action.busy}
                          onClick={() => void updateSnapshot()}
                        >
                          {selected.operation === 'restore'
                            ? 'Restore snapshot'
                            : 'Delete snapshot'}
                        </Button>
                      </div>
                    </div>
                  )}
              </article>
            )
          })}
        </Panel>
        <Panel title="Save a snapshot" icon={Camera} className="wv-fit">
          <form
            className="wv-body wv-stack"
            onSubmit={(e) => {
              e.preventDefault()
              void createSnapshot()
            }}
          >
            <Field label="Stopped environment">
              <select
                required
                value={chosen}
                onChange={(e) => setEnvId(e.target.value)}
              >
                {!stopped.length && (
                  <option value="">No stopped environments</option>
                )}
                {stopped.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.name}
                  </option>
                ))}
              </select>
            </Field>
            <Field label="Snapshot name">
              <input
                required
                maxLength={48}
                placeholder="Before dependency upgrade"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </Field>
            <Button
              type="submit"
              variant="primary"
              icon={Plus}
              disabled={!chosen || !name.trim() || action.busy}
            >
              Save snapshot
            </Button>
            {!chosen && !!machines.value?.length && (
              <button
                type="button"
                className="wv-link"
                onClick={() => navigate('environments')}
              >
                Manage running environments
              </button>
            )}
          </form>
        </Panel>
      </div>
    </>
  )
}

function Meter({
  icon: Icon,
  title,
  value,
  subtitle,
}: {
  icon: LucideIcon
  title: string
  value: number
  subtitle: string
}) {
  return (
    <article className="wv-meter">
      <div>
        <span className="wv-icon">
          <Icon size={16} />
        </span>
        <h3>{title}</h3>
      </div>
      <strong>
        {Math.round(value)}
        <small>%</small>
      </strong>
      <progress max={100} value={value} />
      <p>{subtitle}</p>
    </article>
  )
}

export function Resources() {
  const host = useResource<Host>('/host', 3000)
  const guests = useResource<Env[]>('/environments', 4000)
  const [samples, setSamples] = useState<{ cpu: number; ram: number }[]>([])
  useEffect(() => {
    if (host.value) {
      const v = host.value
      setSamples((s) => [
        ...s.slice(-59),
        { cpu: v.cpu_percent, ram: v.memory_percent },
      ])
    }
  }, [host.value])
  const latest = host.value
  return (
    <>
      <Header
        title="Resource Monitor"
        description="Live host utilization and the resources assigned to each environment."
      />
      <Notice
        error={host.error || guests.error}
        retry={
          host.error || guests.error
            ? () => {
                host.reload()
                guests.reload()
              }
            : undefined
        }
      />
      {!latest && !host.error && <Loading />}
      {latest && (
        <>
          <div className="wv-meters">
            <Meter
              icon={Cpu}
              title="Host CPU"
              value={latest.cpu_percent}
              subtitle={latest.cpu_count + ' logical processors'}
            />
            <Meter
              icon={MemoryStick}
              title="Host memory"
              value={latest.memory_percent}
              subtitle={
                gib(latest.memory_available_gb) +
                ' available of ' +
                gib(latest.memory_total_gb)
              }
            />
            <Meter
              icon={HardDrive}
              title="Host storage"
              value={latest.disk_percent}
              subtitle={
                gib(latest.disk_free_gb) +
                ' free of ' +
                gib(latest.disk_total_gb)
              }
            />
          </div>
          <Panel
            title="Host activity"
            icon={Activity}
            extra={<span className="wv-count">{samples.length} samples</span>}
          >
            <div className="wv-body wv-stack">
              <div className="wv-legend">
                <span>
                  <i />
                  CPU
                </span>
                <span>
                  <i />
                  Memory
                </span>
              </div>
              <div className="wv-plot">
                <div className="wv-plot-labels">
                  <small>100%</small>
                  <small>50%</small>
                  <small>0%</small>
                </div>
                <svg
                  viewBox="0 0 600 104"
                  preserveAspectRatio="none"
                  role="img"
                  aria-label={
                    'Host activity, current CPU ' +
                    latest.cpu_percent +
                    ' percent, memory ' +
                    latest.memory_percent +
                    ' percent.'
                  }
                >
                  {[2, 52, 102].map((y) => (
                    <line x1="0" x2="600" y1={y} y2={y} key={y} />
                  ))}
                  {(['ram', 'cpu'] as const).map((key) => (
                    <g key={key} className={'wv-plot-' + key}>
                      <polyline
                        points={samples
                          .map(
                            (v, i) =>
                              ((60 - samples.length + i) * 599) / 59 +
                              ',' +
                              (102 - v[key]),
                          )
                          .join(' ')}
                      />
                      {samples.length > 0 && (
                        <circle
                          cx={599}
                          cy={102 - samples[samples.length - 1][key]}
                          r={1.8}
                        />
                      )}
                    </g>
                  ))}
                </svg>
              </div>
              <small className="wv-hint">
                Updates every 3 seconds while this view is open.
              </small>
            </div>
          </Panel>
        </>
      )}
      <Panel title="Environment resources" icon={Layers3}>
        {!guests.value && !guests.error && <Loading />}
        {guests.value?.length === 0 && (
          <Empty
            icon={Layers3}
            title="No guest allocations"
            detail="Guest CPU, memory, and disk measurements appear after an environment is created."
          />
        )}
        {!!guests.value?.length && (
          <div className="wv-scroll">
            <table>
              <thead>
                <tr>
                  <th>Environment</th>
                  <th>CPU usage</th>
                  <th>Allocated RAM</th>
                  <th>Resident memory</th>
                  <th>Virtual disk</th>
                </tr>
              </thead>
              <tbody>
                {guests.value.map((e) => (
                  <tr key={e.id}>
                    <td>
                      <strong>{e.name}</strong>
                      <small>
                        {engineLabel(e.engine)} · {e.status}
                      </small>
                    </td>
                    <td>
                      {e.cpu_percent == null
                        ? '—'
                        : e.cpu_percent.toFixed(1) + '%'}
                    </td>
                    <td>{gib(e.memory_mb / 1024)}</td>
                    <td>{e.rss_mb == null ? '—' : gib(e.rss_mb / 1024)}</td>
                    <td>
                      {gib(e.disk_used_gb)} / {gib(e.disk_gb)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>
    </>
  )
}

export function Settings({ theme, setTheme }: PageProps) {
  const host = useResource<Host>('/host')
  const assistant = useResource<AssistantStatus>(
    '/assistant/status',
  )
  return (
    <>
      <Header
        title="Settings"
        description="Configure your workspace appearance and inspect local services."
      />
      <Notice
        error={host.error || assistant.error}
        retry={
          host.error || assistant.error
            ? () => {
                host.reload()
                assistant.reload()
              }
            : undefined
        }
      />
      <div className="wv-two">
        <Panel title="Appearance" icon={Settings2}>
          <div className="wv-body wv-stack">
            <h3>Workspace theme</h3>
            <div className="wv-theme-grid">
              {(['dark', 'light'] as const).map((t) => (
                <button
                  aria-pressed={theme === t}
                  onClick={() => setTheme(t)}
                  className={'wv-theme ' + t}
                  key={t}
                >
                  <span className="wv-theme-preview" aria-hidden="true">
                    <i />
                    <b />
                    <b />
                    <b />
                  </span>
                  <span>
                    {t === 'dark' ? <Moon size={15} /> : <Sun size={15} />}{' '}
                    {t === 'dark' ? 'Dark' : 'Light'}
                    {theme === t && <Check size={15} className="wv-selected" />}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </Panel>
        <Panel title="Local services" icon={ShieldCheck}>
          {!host.value && !host.error && <Loading />}
          <dl className="wv-kv">
            <dt>Backend</dt>
            <dd>
              {host.value ? (
                <Status value="connected" />
              ) : host.error ? (
                'Unavailable'
              ) : (
                'Checking…'
              )}
            </dd>
            <dt>Host</dt>
            <dd>{host.value?.hostname || '—'}</dd>
            <dt>Platform</dt>
            <dd>
              {host.value
                ? host.value.platform + ' · ' + host.value.architecture
                : '—'}
            </dd>
            <dt>AI provider</dt>
            <dd>
              {!assistant.value
                ? '—'
                : assistant.value.local_model?.state === 'ready'
                  ? assistant.value.local_model.name
                  : assistant.value.llm_configured
                    ? assistant.value.model
                    : 'Quick checks'}
            </dd>
          </dl>
        </Panel>
      </div>
      <Panel title="Virtualization engines" icon={Terminal}>
        {host.value?.engines.map((e) => (
          <div className="wv-engine" key={e.id}>
            <div className="wv-env-name">
              <span className="wv-icon">
                <Monitor size={18} />
              </span>
              <h3>{engineLabel(e.id)}</h3>
              <Status value={e.available ? 'available' : 'unavailable'} />
            </div>
            <p>{e.detail}</p>
          </div>
        ))}
        {!host.value && !host.error && <Loading />}
        <div className="wv-body wv-tools">
          <Button icon={RotateCcw} onClick={host.reload}>
            Check again
          </Button>
        </div>
      </Panel>
    </>
  )
}
