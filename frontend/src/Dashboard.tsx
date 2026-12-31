import { useId, useState } from 'react'
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  Box,
  Check,
  ChevronDown,
  ChevronRight,
  CircleAlert,
  CirclePlay,
  Clock3,
  Cpu,
  Database,
  FlaskConical,
  Globe,
  HardDrive,
  Layers3,
  MemoryStick,
  Monitor,
  Network,
  Plus,
  Server,
  Sparkles,
  SquareTerminal,
  type LucideIcon,
} from 'lucide-react'
import type { Environment, Host, Run, Telemetry, WebSummary } from './model'

type Props = {
  host?: Host
  envs: Environment[]
  runs: Run[]
  websiteRuns: WebSummary[]
  metrics: Telemetry
  online: boolean
  navigate: (to: string) => void
}
function Metric({
  label,
  value,
  unit,
  detail,
  icon: Icon,
  tone,
}: {
  label: string
  value: string | number
  unit?: string
  detail: string
  icon: LucideIcon
  tone: string
}) {
  return (
    <div className={'metric ' + tone}>
      <div className="metric-label">
        {label}
        <span className="metric-icon">
          <Icon size={17} />
        </span>
      </div>
      <div className="metric-num">
        {value}
        <small>{unit}</small>
      </div>
      <div className="metric-detail">{detail}</div>
    </div>
  )
}
function ActivityChart({ metrics }: { metrics: Telemetry }) {
  const [seconds, setSeconds] = useState(60)
  const fill = useId().replace(/:/g, '')
  const end = metrics.samples.at(-1)?.at ?? Math.floor(Date.now() / 1000)
  const points = metrics.samples.filter((sample) => sample.at >= end - seconds)
  const x = (t: number) => ((t - end + seconds) / seconds) * 600
  const y = (percent: number) => 115 - percent * 1.1
  const line = (key: 'cpu' | 'memory') =>
    points
      .map(
        (sample, index) =>
          (index ? 'L' : 'M') +
          x(sample.at).toFixed(2) +
          ',' +
          y(sample[key]).toFixed(2),
      )
      .join(' ')
  const area = points.length
    ? line('cpu') + ' L600,115 L' + x(points[0].at) + ',115 Z'
    : ''
  const latest = points.at(-1)
  return (
    <section className="panel chart-panel">
      <div className="panel-heading">
        <h2>
          <Activity size={17} />
          Resource activity
        </h2>
        <label className="period">
          <select
            aria-label="Resource chart time range"
            value={seconds}
            onChange={(e) => setSeconds(Number(e.target.value))}
          >
            <option value={60}>Last minute</option>
            <option value={300}>Last 5 min</option>
          </select>
          <ChevronDown size={12} />
        </label>
      </div>
      <div className="chart-legend">
        <span>
          <i className="legend-line violet" />
          CPU
        </span>
        <span>
          <i className="legend-line aqua" />
          Memory
        </span>
      </div>
      <div className="graph">
        <div className="axis-y">
          <span>100%</span>
          <span>50%</span>
          <span>0%</span>
        </div>
        <div className="plot-area">
          <svg
            viewBox="0 0 600 120"
            preserveAspectRatio="none"
            role="img"
            aria-label={
              'Host CPU and memory usage over the last ' + seconds + ' seconds'
            }
          >
            <defs>
              <linearGradient id={fill} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#a080fa" stopOpacity=".28" />
                <stop offset="100%" stopColor="#a080fa" stopOpacity=".01" />
              </linearGradient>
            </defs>
            {[5, 60, 115].map((v) => (
              <line
                key={v}
                x1="0"
                x2="600"
                y1={v}
                y2={v}
                stroke="var(--chart-grid)"
                strokeDasharray="3 5"
                vectorEffect="non-scaling-stroke"
              />
            ))}
            <path d={area} fill={'url(#' + fill + ')'} />
            <path
              d={line('memory')}
              stroke="#55c5ad"
              strokeWidth="2"
              vectorEffect="non-scaling-stroke"
              fill="none"
            />
            <path
              d={line('cpu')}
              stroke="#a185fa"
              strokeWidth="2.3"
              vectorEffect="non-scaling-stroke"
              fill="none"
              strokeLinejoin="round"
            />
            {latest && (
              <>
                <circle cx="598" cy={y(latest.cpu)} r="2.8" fill="#b49aff" />
                <circle cx="598" cy={y(latest.memory)} r="2.8" fill="#55c5ad" />
              </>
            )}
          </svg>
          {!points.length && (
            <div className="chart-wait">Waiting for host samples…</div>
          )}
          <div className="axis-x">
            <span>−{seconds === 60 ? '60s' : '5m'}</span>
            <span>−{seconds === 60 ? '45s' : '3m 45s'}</span>
            <span>−{seconds === 60 ? '30s' : '2m 30s'}</span>
            <span>−{seconds === 60 ? '15s' : '1m 15s'}</span>
            <span>Now</span>
          </div>
        </div>
      </div>
    </section>
  )
}
function Action({
  icon: Icon,
  title,
  subtitle,
  click,
  tone,
}: {
  icon: LucideIcon
  title: string
  subtitle: string
  click: () => void
  tone: string
}) {
  return (
    <button className="action-row" onClick={click}>
      <span className={'action-icon ' + tone}>
        <Icon size={17} />
      </span>
      <span>
        <strong>{title}</strong>
        <small>{subtitle}</small>
      </span>
      <ChevronRight size={15} />
    </button>
  )
}
export default function Dashboard({
  host,
  envs,
  runs,
  websiteRuns,
  metrics,
  online,
  navigate,
}: Props) {
  const engines =
    host?.engines
      .filter((e) => e.available)
      .map((e) => (e.id === 'virtualbox' ? 'VirtualBox' : 'QEMU')) || []
  const running = envs.filter((e) => e.status === 'running').length
  const currentCpu = metrics.samples.at(-1)?.cpu ?? host?.cpu_percent
  const platform = host?.platform || 'Detecting host'
  const issue = metrics.errors[0]
  const activity = [
    ...runs.map((r) => ({
      ...r,
      label: r.project,
      route: 'testing',
      icon: FlaskConical,
    })),
    ...websiteRuns.map((r) => ({
      ...r,
      label: r.url,
      route: 'websites/' + r.id,
      icon: Globe,
    })),
  ].sort((a, b) => b.created_at.localeCompare(a.created_at))
  const failedRun = activity.find((r) => r.status === 'failed')
  return (
    <div className="dashboard">
      <div className="page-title">
        <div>
          <h1>Dashboard</h1>
          <p>Your environments, test runs, and host resources at a glance.</p>
        </div>
        <button className="primary-action" onClick={() => navigate('create')}>
          <Plus size={17} />
          Create environment
        </button>
      </div>
      <section className="host-hero" aria-label="Local host overview">
        <div className="hero-art" aria-hidden="true" />
        <div className="hero-copy">
          <div className="hero-context">
            <span className="tiny-rule" />
            <span>Host overview</span>
          </div>
          <div className="hero-title">
            <h2>Local workstation</h2>
            <span className={'status-pill ' + (online ? '' : 'waiting')}>
              <i />
              {online ? 'Online' : 'Connecting'}
            </span>
          </div>
          <div className="host-meta">
            <span>
              <Monitor size={14} />
              {platform}
            </span>
            <b /> <span>{host?.architecture || '—'}</span>
          </div>
          <div className="hero-tags">
            <span>
              <Cpu size={13} />
              {host ? host.cpu_count + ' logical cores' : 'Detecting CPU'}
            </span>
            <span>
              <MemoryStick size={14} />
              {host
                ? host.memory_total_gb.toFixed(1) + ' GiB RAM'
                : 'Detecting RAM'}
            </span>
            <span>
              <Layers3 size={13} />
              {engines.join(' + ') || (host ? 'No engine' : 'Detecting engine')}
            </span>
          </div>
        </div>
      </section>
      <div className="metrics-grid">
        <Metric
          label="Environments"
          value={host ? envs.length : '—'}
          detail="Total in workspace"
          icon={Layers3}
          tone="purple"
        />
        <Metric
          label="Running"
          value={host ? running : '—'}
          detail="Active VM sessions"
          icon={CirclePlay}
          tone="mint"
        />
        <Metric
          label="Available memory"
          value={host ? host.memory_available_gb.toFixed(1) : '—'}
          unit="GiB"
          detail={
            host
              ? 'of ' + host.memory_total_gb.toFixed(1) + ' GiB installed'
              : 'Waiting for host'
          }
          icon={MemoryStick}
          tone="blue"
        />
        <Metric
          label="CPU utilization"
          value={currentCpu === undefined ? '—' : Math.round(currentCpu)}
          unit="%"
          detail="Across all logical cores"
          icon={Cpu}
          tone="orange"
        />
      </div>
      <div className="dashboard-columns">
        <ActivityChart metrics={metrics} />
        <section className="panel actions-panel">
          <div className="panel-heading">
            <h2>
              <SquareTerminal size={17} />
              Quick actions
            </h2>
          </div>
          <Action
            icon={Box}
            title="Create environment"
            subtitle="Configure a new virtual machine"
            click={() => navigate('create')}
            tone="purple"
          />
          <Action
            icon={Globe}
            title="Test a website"
            subtitle="Compare Windows, Ubuntu and macOS"
            click={() => navigate('websites')}
            tone="blue"
          />
          <Action
            icon={FlaskConical}
            title="Run compatibility tests"
            subtitle="Compare results across guests"
            click={() => navigate('testing')}
            tone="mint"
          />
          <Action
            icon={Sparkles}
            title="Analyze error logs"
            subtitle="Investigate a test failure"
            click={() => navigate('assistant')}
            tone="amber"
          />
        </section>
      </div>
      <div className="dashboard-columns">
        <section className="panel">
          <div className="panel-heading">
            <h2>
              <Layers3 size={17} />
              Environments
            </h2>
            <button
              className="text-action"
              onClick={() => navigate('environments')}
            >
              View all
              <ArrowRight size={13} />
            </button>
          </div>
          {envs.length ? (
            <div className="summary-list">
              {envs.slice(0, 3).map((e) => (
                <button key={e.id} onClick={() => navigate('environments')}>
                  <Server size={16} />
                  <strong>{e.name}</strong>
                  <small>{e.status}</small>
                </button>
              ))}
            </div>
          ) : (
            <div className="small-empty">
              <div className="empty-emblem">
                <Box size={22} />
              </div>
              <div>
                <strong>
                  {online ? 'No environments yet' : 'Waiting for environments'}
                </strong>
                <p>
                  {online
                    ? 'Create your first Linux environment to get started.'
                    : 'Connecting to the local service.'}
                </p>
              </div>
            </div>
          )}
        </section>
        <section className="panel storage-panel">
          <div className="panel-heading">
            <h2>
              <HardDrive size={17} />
              Host storage
            </h2>
            <button
              className="icon-button"
              aria-label="Open resource monitor"
              onClick={() => navigate('resources')}
            >
              <ArrowUpRight size={16} />
            </button>
          </div>
          <div className="storage-numbers">
            <strong>
              {host ? host.disk_free_gb.toFixed(0) : '—'}{' '}
              <small>GiB free</small>
            </strong>
            <span>{host ? Math.round(host.disk_percent) + '% used' : '—'}</span>
          </div>
          <div className="storage-track">
            <i style={{ width: (host?.disk_percent || 0) + '%' }} />
          </div>
        </section>
      </div>
      <div className="dashboard-columns">
        <section className="panel">
          <div className="panel-heading">
            <h2>
              <Clock3 size={17} />
              Recent testing activity
            </h2>
            <button className="text-action" onClick={() => navigate('testing')}>
              Test runs
              <ArrowRight size={13} />
            </button>
          </div>
          {activity.length ? (
            <div className="summary-list">
              {activity.slice(0, 3).map((r) => (
                <button key={r.id} onClick={() => navigate(r.route)}>
                  <r.icon size={16} />
                  <strong>{r.label}</strong>
                  <small>{r.status}</small>
                </button>
              ))}
            </div>
          ) : (
            <div className="list-note">
              <FlaskConical size={15} />{' '}
              {online ? 'No test runs recorded.' : 'Waiting for test history.'}
            </div>
          )}
        </section>
        <section className="panel">
          <div className="panel-heading">
            <h2>
              <CircleAlert size={17} />
              Recent errors
            </h2>
          </div>
          <div className="list-note">
            {issue ? (
              <>
                <CircleAlert size={15} />
                <span>
                  {issue.method} {issue.path} · HTTP {issue.status}
                </span>
              </>
            ) : failedRun ? (
              <button onClick={() => navigate(failedRun.route)}>
                {failedRun.label} · Failed test run
              </button>
            ) : (
              <>
                <Check size={15} />
                {online
                  ? 'No errors recorded in this session.'
                  : 'Waiting for the local service.'}
              </>
            )}
          </div>
        </section>
      </div>
      <footer className="dash-footer">
        <span>
          <Network size={12} />
          Local workspace
        </span>
        <span>
          <Database size={12} />
          {host?.hostname || 'Detecting host'}
        </span>
      </footer>
    </div>
  )
}
