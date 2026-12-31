import { useCallback, useEffect, useId, useState } from 'react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import {
  AlertCircle,
  ArrowRight,
  CheckCircle2,
  FolderOpen,
  LoaderCircle,
  RotateCw,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import { invoke, isTauri } from '@tauri-apps/api/core'
import { api } from '../api'

export type PageProps = {
  navigate: (page: string) => void
  refresh: () => void
  theme: 'light' | 'dark'
  setTheme: (theme: 'light' | 'dark') => void
}

export const json = (body: unknown, method = 'POST'): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export function errorMessage(reason: unknown) {
  return reason instanceof Error
    ? reason.message
    : 'The request could not be completed.'
}

export function useResource<T>(path: string, interval = 0) {
  const [value, setValue] = useState<T>()
  const [error, setError] = useState('')
  const [revision, setRevision] = useState(0)
  const reload = useCallback(() => setRevision((n) => n + 1), [])
  useEffect(() => {
    if (!path) return
    let active = true
    let failures = 0
    let timer: ReturnType<typeof setTimeout>
    const poll = async () => {
      let nextDelay = interval
      try {
        const result = await api<T>(path)
        failures = 0
        if (active) {
          setValue(result)
          setError('')
        }
      } catch (e) {
        failures += 1
        nextDelay = Math.min(1000 * 2 ** Math.min(failures - 1, 4), 15000)
        const message = errorMessage(e)
        if (active)
          setError(
            message === 'Starting the local service' && failures < 4
              ? ''
              : message,
          )
      } finally {
        if (active && nextDelay) timer = setTimeout(poll, nextDelay)
      }
    }
    void poll()
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [path, interval, revision])
  return { value, error, reload }
}

export function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  async function execute(operation: () => Promise<void>, success = '') {
    setError('')
    setNotice('')
    setBusy(true)
    try {
      await operation()
      setNotice(success)
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, notice, execute }
}

export function Header({
  title,
  description,
  children,
}: {
  title: string
  description: string
  children?: ReactNode
}) {
  return (
    <div className="wv-header">
      <div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {children && <div className="wv-tools">{children}</div>}
    </div>
  )
}

export function Panel({
  title,
  icon: Icon,
  extra,
  children,
  className = '',
}: {
  title: string
  icon?: LucideIcon
  extra?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={'wv-panel ' + className}>
      <div className="wv-panel-head">
        <h2>
          {Icon && <Icon size={17} aria-hidden="true" />}
          {title}
        </h2>
        {extra}
      </div>
      {children}
    </section>
  )
}

export function Button({
  children,
  icon: Icon,
  variant = 'secondary',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  icon?: LucideIcon
  variant?: 'primary' | 'secondary' | 'danger' | 'ghost'
}) {
  return (
    <button
      type="button"
      {...props}
      className={'wv-btn wv-' + variant + ' ' + (props.className || '')}
    >
      {Icon && <Icon size={15} aria-hidden="true" />}
      {children}
    </button>
  )
}

export function Notice({
  error,
  text,
  retry,
}: {
  error?: string
  text?: string
  retry?: () => void
}) {
  if (!error && !text) return null
  const Icon = error ? AlertCircle : CheckCircle2
  return (
    <div
      className={'wv-notice ' + (error ? 'wv-error' : 'wv-success')}
      role={error ? 'alert' : 'status'}
    >
      <Icon size={16} />
      <span>{error || text}</span>
      {retry && (
        <button onClick={retry} title="Retry" aria-label="Retry">
          <RotateCw size={15} />
        </button>
      )}
    </div>
  )
}

export function Loading() {
  return (
    <div className="wv-loading" role="status">
      <LoaderCircle className="wv-spin" size={17} /> Loading…
    </div>
  )
}

export function Empty({
  icon: Icon,
  title,
  detail,
  action,
  onAction,
}: {
  icon: LucideIcon
  title: string
  detail: string
  action?: string
  onAction?: () => void
}) {
  return (
    <div className="wv-empty">
      <div className="wv-empty-icon">
        <Icon size={24} strokeWidth={1.5} />
      </div>
      <h3>{title}</h3>
      <p>{detail}</p>
      {action && (
        <Button icon={ArrowRight} onClick={onAction}>
          {action}
        </Button>
      )}
    </div>
  )
}

export function Field({
  label,
  hint,
  children,
}: {
  label: string
  hint?: string
  children: ReactNode
}) {
  return (
    <label className="wv-field">
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  )
}

export function PathField({
  kind,
  label,
  value,
  onChange,
  placeholder,
  hint,
}: {
  kind: 'key' | 'iso' | 'project'
  label: string
  value: string
  onChange: (value: string) => void
  placeholder?: string
  hint?: string
}) {
  const id = useId()
  const action = useAction()
  function browse() {
    void action.execute(async () => {
      const picked = await invoke<string | null>('pick_workspace_path', {
        kind,
      })
      if (picked) onChange(picked)
    })
  }
  return (
    <div className="wv-field">
      <label htmlFor={id}>{label}</label>
      <div className="wv-path">
        <input
          id={id}
          required
          type="text"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          aria-describedby={hint ? id + '-hint' : undefined}
        />
        {isTauri() && (
          <Button
            icon={FolderOpen}
            onClick={browse}
            disabled={action.busy}
            aria-label={'Browse for ' + label.toLowerCase()}
          >
            Browse
          </Button>
        )}
      </div>
      {hint && <small id={id + '-hint'}>{hint}</small>}
      <Notice error={action.error} />
    </div>
  )
}

export function Status({ value }: { value: string }) {
  const tone = [
    'running',
    'passed',
    'ready',
    'available',
    'connected',
  ].includes(value.toLowerCase())
    ? 'good'
    : ['failed', 'error', 'interrupted', 'unavailable'].includes(
          value.toLowerCase(),
        )
      ? 'bad'
      : 'neutral'
  return (
    <span className={'wv-pill wv-' + tone}>
      <i />
      {value}
    </span>
  )
}

export function formatDate(value: string) {
  const d = new Date(value)
  return Number.isNaN(d.valueOf())
    ? value
    : d.toLocaleString([], {
        month: 'short',
        day: 'numeric',
        hour: 'numeric',
        minute: '2-digit',
      })
}
