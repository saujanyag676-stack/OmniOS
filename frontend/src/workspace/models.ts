export type Engine = 'qemu' | 'virtualbox'
export type AssistantStatus = {
  llm_configured: boolean
  model: string
  local_model: {
    name: string
    size_bytes: number
    state: 'missing' | 'downloading' | 'ready' | 'failed' | 'unsupported'
    progress?: number
    error?: string
  }
}
export const engineLabel = (id: string) =>
  id === 'virtualbox' ? 'VirtualBox' : id === 'qemu' ? 'QEMU' : id
export type Allocation = { cpu: number; memory_mb: number; disk_gb: number }
export type Host = {
  hostname: string
  platform: string
  architecture: string
  cpu_count: number
  cpu_percent: number
  memory_total_gb: number
  memory_available_gb: number
  memory_percent: number
  disk_total_gb: number
  disk_free_gb: number
  disk_percent: number
  engines: { id: Engine; available: boolean; detail: string }[]
  limits: { max_cpu: number; max_memory_mb: number; max_disk_gb: number }
  recommendation: Allocation
}
export type Env = Allocation & {
  id: string
  name: string
  os: string
  engine: Engine
  image_id: string
  status: string
  ssh_port: number
  created_at: string
  cpu_percent: number | null
  rss_mb: number | null
  disk_used_gb: number
  installer_attached: boolean
}
export type ImageItem = {
  id: string
  name: string
  sha256: string
  size_bytes: number
}
export type CatalogItem = Pick<ImageItem, 'id' | 'name' | 'sha256'> & {
  url: string
  bundled: boolean
}
export type Snapshot = {
  id: string
  name: string
  env_id: string
  created_at: string
}
export const gib = (value: number) =>
  value.toLocaleString([], { maximumFractionDigits: 1 }) + ' GiB'
