import type { Env, Host as HostInfo } from './workspace/models'

export type Page =
  | 'dashboard'
  | 'environments'
  | 'create'
  | 'testing'
  | 'assistant'
  | 'resources'
  | 'snapshots'
  | 'settings'
export type Host = HostInfo
export type Environment = Env
export type Run = {
  id: string
  project: string
  status: string
  created_at: string
  results: { name: string; error?: string; status: string }[]
}
export type Telemetry = {
  samples: { at: number; cpu: number; memory: number }[]
  errors: { at: string; path: string; method: string; status: number }[]
}
