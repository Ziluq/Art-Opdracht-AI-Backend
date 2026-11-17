import { imageUrl } from './services/auth.js'
import { palettes } from './data.js'

export function PageHeading({ title, subtitle, children }) {
  return (
    <header className="page-heading flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1>{title}</h1>
        <p className="subtitle">{subtitle}</p>
      </div>
      {children}
    </header>
  )
}

export function Search({ label, value, onChange }) {
  return (
    <label className="search-field flex min-w-0 items-center gap-2">
      <span aria-hidden="true">⌕</span>
      <span className="sr-only">{label}</span>
      <input type="search" placeholder={label} value={value} onChange={(event) => onChange(event.target.value)} />
    </label>
  )
}

export function Art({ work, detail = false }) {
  const [background, first, second] = palettes[work.palette] ?? palettes.pink
  return (
    <div className={'art-visual' + (detail ? ' art-detail' : '')}
      style={{ '--art-bg': background, '--art-first': first, '--art-second': second }}>
      {work.image ? <img src={imageUrl(work.image)} alt={detail ? work.title : ''} /> : (
        <div className="art-shapes" role={detail ? 'img' : undefined}
          aria-label={detail ? 'Abstracte compositie van twee overlappende vormen' : undefined}
          aria-hidden={detail ? undefined : true}>
          <span /><span />
        </div>
      )}
    </div>
  )
}

export function WorkCard({ work, reference = false }) {
  return (
    <a className="work-card" href={'#/werk/' + work.id}>
      <Art work={work} />
      <div className="work-caption">
        <h3>{work.title}</h3>
        <p>{reference ? 'Referentiewerk' : work.medium}</p>
      </div>
    </a>
  )
}

export const isActive = (task) => task.status === 'queued' || task.status === 'running'

const place = (task) => 'In de wachtrij · plek ' + (task.queue_position + 1)

export function taskState(task) {
  if (task.status === 'done') return 'Klaar'
  if (task.status === 'error') return 'Mislukt'
  if (task.status === 'queued') return place(task)
  if (task.kind !== 'train') return 'Bezig…'
  if (task.progress > 0) return Math.round(task.progress * 100) + '%'
  // Vóór de eerste stap: model downloaden (alleen de eerste keer), laden en quantizen. ai-toolkit zegt wat hij doet.
  return 'Voorbereiden' + (task.info ? ' · ' + task.info : '…')
}

export function TaskProgress({ task }) {
  return (
    <span className="training-progress">
      {/* zonder value toont <progress> een bezig-balk: er is nog geen percentage */}
      {task.status === 'running' && <progress max="1" value={task.progress > 0 ? task.progress : undefined} aria-hidden="true" />}
      <span>{taskState(task)}</span>
    </span>
  )
}

function ImageQueue({ tasks }) {
  if (!tasks.length) return null
  const running = tasks.find((task) => task.status === 'running')
  const waiting = tasks.filter((task) => task.status === 'queued')
  const text = [
    running && 'Beeld wordt gemaakt',
    waiting.length && (waiting.length === 1 ? '1 beeld' : waiting.length + ' beelden') + ' in de wachtrij, eerste op plek ' + (waiting[0].queue_position + 1),
  ].filter(Boolean).join(' · ')
  return (
    <a className="training-pill" href="#/atelier">
      <span aria-hidden="true">✦</span><TaskProgress task={running ?? waiting[0]} /><span className="sr-only">:</span>{text}
    </a>
  )
}

// Blijft in de header staan op elke pagina. De stand komt van de backend, dus hij overleeft herladen.
export function TaskStatus({ tasks, finished, onDismiss }) {
  const trainings = tasks.filter((task) => task.kind === 'train' && isActive(task))
  const images = tasks.filter((task) => task.kind === 'generate' && isActive(task))
  const done = tasks.filter((task) => task.kind !== 'chat' && finished.has(task.id) && !isActive(task))
  const doneImages = done.filter((task) => task.kind === 'generate' && task.status === 'done')
  const failedImages = done.filter((task) => task.kind === 'generate' && task.status === 'error')
  if (!trainings.length && !images.length && !done.length) return null
  const dismiss = (list) => () => list.forEach((task) => onDismiss(task.id))
  return (
    <div className="training-bar" role="status" aria-live="polite">
      <div className="training-bar-inner">
        {trainings.map((task) => (
          <a key={task.id} className="training-pill" href="#/loras">
            <span aria-hidden="true">✦</span><strong>{task.payload.name}</strong><TaskProgress task={task} />
          </a>
        ))}
        <ImageQueue tasks={images} />
        {done.filter((task) => task.kind === 'train').map((task) => task.status === 'done' ? (
          <a key={task.id} className="training-pill done" href={'#/atelier/lora/' + task.result.lora_id} onClick={dismiss([task])}>
            <span aria-hidden="true">✓</span><strong>{task.payload.name}</strong> is klaar · Maak een beeld
          </a>
        ) : (
          <a key={task.id} className="training-pill failed" href="#/loras" onClick={dismiss([task])}>
            <span aria-hidden="true">!</span><strong>{task.payload.name}</strong> is mislukt · Bekijk
          </a>
        ))}
        {doneImages.length > 0 && (
          <a className="training-pill done" href="#/atelier" onClick={dismiss(doneImages)}>
            <span aria-hidden="true">✓</span>{doneImages.length === 1 ? 'Je beeld is klaar' : doneImages.length + ' beelden zijn klaar'} · Bekijk
          </a>
        )}
        {failedImages.length > 0 && (
          <a className="training-pill failed" href="#/atelier" onClick={dismiss(failedImages)}>
            <span aria-hidden="true">!</span>{failedImages.length === 1 ? 'Een beeld is mislukt' : failedImages.length + ' beelden zijn mislukt'} · Bekijk
          </a>
        )}
      </div>
    </div>
  )
}
