import { useEffect, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Box,
  Check,
  CheckCircle2,
  ChevronRight,
  Cpu,
  Disc3,
  Download,
  FilePlus2,
  HardDrive,
  Layers3,
  MemoryStick,
  Monitor,
  PackageCheck,
  Plus,
  ShieldCheck,
} from 'lucide-react'
import { api } from '../api'
import { engineLabel, gib } from './models'
import type {
  Allocation,
  CatalogItem,
  Engine,
  Env,
  Host,
  ImageItem,
} from './models'
import {
  Button,
  Field,
  Header,
  Loading,
  Notice,
  Panel,
  PathField,
  errorMessage,
  json,
  useAction,
  useResource,
} from './shared'
import type { PageProps } from './shared'

type DownloadJob = {
  id: string
  status: 'queued' | 'downloading' | 'complete' | 'failed'
  progress: number
  error?: string
}

function ImageLibrary({
  onSelect,
  selected,
  onStart,
  recommended,
  busy,
}: {
  onSelect: (image: ImageItem) => void
  selected?: ImageItem
  onStart: (image: ImageItem) => Promise<void>
  recommended?: Allocation
  busy: boolean
}) {
  const images = useResource<ImageItem[]>('/images')
  const catalog = useResource<CatalogItem[]>('/images/catalog')
  const [mode, setMode] = useState<'catalog' | 'import'>('catalog')
  const [path, setPath] = useState('')
  const [digest, setDigest] = useState('')
  const [job, setJob] = useState<DownloadJob>()
  const [pollError, setPollError] = useState('')
  const [retry, setRetry] = useState(0)
  const action = useAction()
  const downloadPending =
    job?.status === 'queued' || job?.status === 'downloading'
  useEffect(() => {
    if (!job?.id || !downloadPending) return
    let active = true
    let timer: ReturnType<typeof setTimeout>
    const id = job.id
    const poll = async () => {
      try {
        const update = await api<DownloadJob>('/images/download/' + id)
        if (!active) return
        setJob(update)
        setPollError('')
        if (update.status === 'complete') images.reload()
        else if (update.status !== 'failed') timer = setTimeout(poll, 900)
      } catch (e) {
        if (active) setPollError(errorMessage(e))
      }
    }
    timer = setTimeout(poll, 500)
    return () => {
      active = false
      clearTimeout(timer)
    }
  }, [job?.id, downloadPending, retry, images.reload])
  function download(item: CatalogItem) {
    void action.execute(async () => {
      setPollError('')
      const started = await api<DownloadJob>(
        '/images/download',
        json({ catalog_id: item.id }),
      )
      setJob(started)
      if (started.status === 'complete') images.reload()
    })
  }
  function useIncludedImage(item: CatalogItem, start: boolean) {
    void action.execute(async () => {
      const existing = images.value?.find((img) => img.id === item.sha256)
      const verified =
        existing ??
        (await api<ImageItem>('/images/bundled', json({ catalog_id: item.id })))
      onSelect(verified)
      images.reload()
      if (start) await onStart(verified)
    }, 'Image selected. Continue to configure resources.')
  }
  function importImage() {
    void action.execute(async () => {
      const imported = await api<ImageItem>(
        '/images/import',
        json({ path: path.trim(), sha256: digest.trim() }),
      )
      onSelect(imported)
      images.reload()
      setPath('')
      setDigest('')
    }, 'Image verified and added to the library.')
  }
  return (
    <div className="wv-body wv-stack">
      <Notice
        error={
          images.error ||
          catalog.error ||
          action.error ||
          (job?.status === 'failed'
            ? job.error || 'Image download failed.'
            : '')
        }
        text={action.notice}
      />
      {!images.value && !images.error && <Loading />}
      {!!images.value?.length && (
        <div className="wv-stack wv-tight">
          <h3>Image library</h3>
          {images.value.map((img) => (
            <button
              type="button"
              key={img.id}
              className={
                'wv-choice ' + (selected?.id === img.id ? 'selected' : '')
              }
              onClick={() => onSelect(img)}
            >
              <span className="wv-icon">
                <Disc3 size={19} />
              </span>
              <span className="wv-item-main">
                <strong>{img.name}</strong>
                <small>
                  {gib(img.size_bytes / 1024 ** 3)} · SHA-256 verified
                </small>
              </span>
              {selected?.id === img.id ? (
                <CheckCircle2 size={17} />
              ) : (
                <ChevronRight size={16} />
              )}
            </button>
          ))}
        </div>
      )}
      <h3>Add an installation image</h3>
      <div
        className="wv-toggle"
        role="group"
        aria-label="Installation media source"
      >
        <button
          type="button"
          aria-pressed={mode === 'catalog'}
          onClick={() => setMode('catalog')}
        >
          <Download size={15} />
          {catalog.value?.some((item) => item.bundled)
            ? 'Official images'
            : 'Official downloads'}
        </button>
        <button
          type="button"
          aria-pressed={mode === 'import'}
          onClick={() => setMode('import')}
        >
          <FilePlus2 size={15} />
          Import ISO
        </button>
      </div>
      {mode === 'catalog' ? (
        <>
          {!catalog.value && !catalog.error && <Loading />}
          {catalog.value?.length === 0 && (
            <p className="wv-hint">
              The official catalog is empty. Import a Linux ISO using its
              publisher's SHA-256 checksum.
            </p>
          )}
          {catalog.value?.map((item) => (
            <div className="wv-catalog flex-wrap" key={item.id}>
              <span className="wv-icon">
                <Disc3 size={18} />
              </span>
              <span className="wv-item-main">
                <strong>{item.name}</strong>
                <small>
                  {item.bundled
                    ? 'Included with OmniOS · Available offline'
                    : new URL(item.url).hostname}
                </small>
                {item.bundled && recommended && (
                  <small>
                    QEMU · {recommended.cpu} vCPU · {recommended.memory_mb} MiB
                    RAM · {recommended.disk_gb} GiB disk
                  </small>
                )}
              </span>
              {item.bundled && recommended && (
                <Button
                  variant="primary"
                  icon={Monitor}
                  disabled={action.busy || busy || downloadPending}
                  onClick={() => useIncludedImage(item, true)}
                >
                  {busy
                    ? 'Starting…'
                    : action.busy
                      ? 'Verifying…'
                      : 'Start Alpine Linux'}
                </Button>
              )}
              <Button
                icon={item.bundled ? ShieldCheck : Download}
                disabled={action.busy || busy || downloadPending}
                onClick={() =>
                  item.bundled ? useIncludedImage(item, false) : download(item)
                }
              >
                {item.bundled ? 'Use included image' : 'Download'}
              </Button>
            </div>
          ))}
        </>
      ) : (
        <form
          className="wv-stack"
          onSubmit={(e) => {
            e.preventDefault()
            importImage()
          }}
        >
          <PathField
            label="Local ISO path"
            kind="iso"
            value={path}
            onChange={setPath}
            placeholder={'C:\\Images\\linux-amd64.iso'}
          />
          <Field
            label="Publisher's SHA-256 checksum"
            hint="Copy the 64-character digest for this exact ISO from the publisher's verified release manifest."
          >
            <input
              required
              pattern="[A-Fa-f0-9]{64}"
              title="64 hexadecimal characters"
              value={digest}
              onChange={(e) => setDigest(e.target.value)}
              placeholder="SHA-256 digest"
              spellCheck={false}
            />
          </Field>
          <Button
            type="submit"
            icon={ShieldCheck}
            disabled={action.busy || downloadPending}
          >
            {action.busy ? 'Verifying image…' : 'Verify and import'}
          </Button>
        </form>
      )}
      {downloadPending && (
        <div className="wv-stack wv-tight" role="status">
          <small>
            {job.status === 'queued'
              ? 'Queued for download'
              : 'Downloading image'}{' '}
            · {Math.round(job.progress)}%
          </small>
          <progress value={job.progress} max={100} />
        </div>
      )}
      {job?.status === 'complete' && (
        <Notice text="Download verified. Select the image from your library." />
      )}
      <Notice
        error={pollError}
        retry={pollError ? () => setRetry((n) => n + 1) : undefined}
      />
    </div>
  )
}

export function Create({ navigate, refresh }: PageProps) {
  const host = useResource<Host>('/host')
  const [step, setStep] = useState(0)
  const [image, setImage] = useState<ImageItem>()
  const [engine, setEngine] = useState<Engine>()
  const [name, setName] = useState('')
  const [allocation, setAllocation] = useState<Allocation>()
  const [created, setCreated] = useState<Env>()
  const action = useAction()
  const machine = host.value
  const resources = allocation || machine?.recommendation
  const available = machine?.engines.filter((item) => item.available) || []
  const targetEngine = engine || available[0]?.id
  const stages = ['Operating system', 'Resources', 'Review']
  async function start(env: Env) {
    await api('/environments/' + env.id + '/start', { method: 'POST' })
    refresh()
    navigate('environments')
  }
  async function create(
    image: ImageItem,
    name: string,
    engine: Engine,
    allocation: Allocation,
  ) {
    const env = await api<Env>(
      '/environments',
      json({ name, engine, image_id: image.id, ...allocation }),
    )
    setCreated(env)
    refresh()
    return env
  }
  function provision() {
    if (!image || !targetEngine || !resources) return
    void action.execute(async () => {
      await create(image, name.trim(), targetEngine, resources)
    })
  }
  const recommended = machine?.recommendation
  const quickStart =
    available.some((e) => e.id === 'qemu') &&
    recommended &&
    recommended.cpu >= 1 &&
    recommended.memory_mb >= 256 &&
    recommended.disk_gb >= 1
      ? recommended
      : undefined
  async function launchAlpine(image: ImageItem) {
    if (!quickStart) return
    await action.execute(async () => {
      const existing = await api<Env[]>('/environments')
      const names = new Set(existing.map((env) => env.name.toLowerCase()))
      let name = 'Alpine Linux'
      for (let i = 2; names.has(name.toLowerCase()); i++)
        name = 'Alpine Linux ' + i
      const env = await create(image, name, 'qemu', quickStart)
      await start(env)
    })
  }
  if (created)
    return (
      <>
        <Header
          title="Environment created"
          description="Your Linux guest is ready for installation."
        />
        <Panel title={created.name} icon={PackageCheck}>
          <div className="wv-body wv-stack">
            <p>
              Start the environment to open its console and complete the Linux
              installer.
            </p>
            <div className="wv-tags">
              <span>{engineLabel(created.engine)}</span>
              <span>{created.cpu} vCPU</span>
              <span>{gib(created.memory_mb / 1024)} RAM</span>
              <span>{gib(created.disk_gb)} disk</span>
            </div>
            <Notice error={action.error} />
            <div className="wv-tools">
              <Button onClick={() => navigate('environments')}>
                View environments
              </Button>
              <Button
                variant="primary"
                icon={Monitor}
                disabled={action.busy}
                onClick={() => void action.execute(() => start(created))}
              >
                {action.busy ? 'Starting…' : 'Start environment'}
              </Button>
            </div>
          </div>
        </Panel>
      </>
    )
  return (
    <>
      <Header
        title="Create Environment"
        description="Set up an isolated Linux workspace on this computer."
      />
      <div className="wv-steps" aria-label="Setup progress">
        {stages.map((title, i) => (
          <div
            key={title}
            aria-current={i === step ? 'step' : undefined}
            className={i <= step ? 'active' : ''}
          >
            <i>{i < step ? <Check size={14} /> : i + 1}</i>
            <span>{title}</span>
            {i < 2 && <ChevronRight size={14} />}
          </div>
        ))}
      </div>
      <Notice
        error={host.error || action.error}
        retry={host.error ? host.reload : undefined}
      />
      <div className="wv-split">
        <div>
          {step === 0 && (
            <Panel title="Installation media" icon={Disc3}>
              <ImageLibrary
                onSelect={setImage}
                selected={image}
                onStart={launchAlpine}
                recommended={quickStart}
                busy={action.busy}
              />
            </Panel>
          )}
          {step === 1 && machine && resources && (
            <Panel title="Environment settings" icon={Cpu}>
              <form
                id="wv-allocation"
                className="wv-body wv-stack"
                onSubmit={(e) => {
                  e.preventDefault()
                  if (targetEngine) setStep(2)
                }}
              >
                <Field label="Environment name">
                  <input
                    autoFocus
                    required
                    maxLength={48}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Linux development"
                  />
                </Field>
                <Field label="Virtualization engine">
                  <select
                    required
                    value={targetEngine || ''}
                    onChange={(e) => setEngine(e.target.value as Engine)}
                  >
                    {!available.length && (
                      <option value="">No engine available</option>
                    )}
                    {available.map((e) => (
                      <option key={e.id} value={e.id}>
                        {engineLabel(e.id)}
                      </option>
                    ))}
                  </select>
                </Field>
                <div className="wv-rule" />
                <div className="wv-section-title">
                  <h3>Resource allocation</h3>
                  <button
                    type="button"
                    className="wv-link"
                    onClick={() => setAllocation(machine.recommendation)}
                  >
                    Use recommended
                  </button>
                </div>
                <div className="wv-input-grid">
                  {(
                    [
                      {
                        id: 'cpu',
                        label: 'CPU cores',
                        max: machine.limits.max_cpu,
                      },
                      {
                        id: 'memory_mb',
                        label: 'RAM (MiB)',
                        max: machine.limits.max_memory_mb,
                      },
                      {
                        id: 'disk_gb',
                        label: 'Disk (GiB)',
                        max: machine.limits.max_disk_gb,
                      },
                    ] as const
                  ).map(({ id, label, max }) => (
                    <Field
                      key={id}
                      label={label}
                      hint={'Host limit ' + max.toLocaleString()}
                    >
                      <input
                        type="number"
                        required
                        min={id === 'memory_mb' ? 256 : 1}
                        max={max}
                        value={resources[id] || ''}
                        onChange={(e) =>
                          setAllocation({
                            ...resources,
                            [id]: Number(e.target.value),
                          })
                        }
                      />
                    </Field>
                  ))}
                </div>
              </form>
            </Panel>
          )}
          {step === 2 && resources && (
            <Panel title="Review environment" icon={Layers3}>
              <dl className="wv-kv">
                <dt>Name</dt>
                <dd>{name}</dd>
                <dt>Installation image</dt>
                <dd>{image?.name}</dd>
                <dt>Engine</dt>
                <dd>{engineLabel(targetEngine || '')}</dd>
                <dt>CPU</dt>
                <dd>{resources.cpu} vCPU</dd>
                <dt>Memory</dt>
                <dd>{gib(resources.memory_mb / 1024)}</dd>
                <dt>Virtual disk</dt>
                <dd>{gib(resources.disk_gb)}</dd>
              </dl>
            </Panel>
          )}
          <div className="wv-footer">
            {step > 0 && (
              <Button
                icon={ArrowLeft}
                disabled={action.busy}
                onClick={() => setStep(step - 1)}
              >
                Back
              </Button>
            )}
            {step === 0 && (
              <Button
                variant="primary"
                icon={ArrowRight}
                disabled={
                  !image || !machine || !available.length || action.busy
                }
                onClick={() => setStep(1)}
              >
                Configure resources
              </Button>
            )}
            {step === 1 && (
              <Button
                variant="primary"
                icon={ArrowRight}
                type="submit"
                form="wv-allocation"
                disabled={!targetEngine || !name.trim()}
              >
                Review settings
              </Button>
            )}
            {step === 2 && (
              <Button
                variant="primary"
                icon={Plus}
                disabled={action.busy}
                onClick={provision}
              >
                {action.busy ? 'Creating…' : 'Create environment'}
              </Button>
            )}
          </div>
        </div>
        <Panel title="Host compatibility" icon={Monitor} className="wv-fit">
          {!machine && !host.error && <Loading />}
          {machine && (
            <div className="wv-body wv-stack">
              <strong>{machine.hostname}</strong>
              <small>
                {machine.platform} · {machine.architecture}
              </small>
              <div className="wv-host-line">
                <Cpu size={16} />
                <span>{machine.cpu_count} logical processors</span>
              </div>
              <div className="wv-host-line">
                <MemoryStick size={16} />
                <span>{gib(machine.memory_available_gb)} available RAM</span>
              </div>
              <div className="wv-host-line">
                <HardDrive size={16} />
                <span>{gib(machine.disk_free_gb)} free storage</span>
              </div>
              <div className="wv-rule" />
              {machine.engines.map((e) => (
                <div className="wv-host-line" key={e.id}>
                  {e.available ? (
                    <CheckCircle2 size={15} className="wv-green" />
                  ) : (
                    <Box size={15} />
                  )}
                  <span>
                    {engineLabel(e.id)}{' '}
                    <small>{e.available ? 'available' : 'unavailable'}</small>
                  </span>
                </div>
              ))}
              {!available.length && (
                <Button onClick={() => navigate('settings')}>
                  View engine setup
                </Button>
              )}
            </div>
          )}
        </Panel>
      </div>
    </>
  )
}
