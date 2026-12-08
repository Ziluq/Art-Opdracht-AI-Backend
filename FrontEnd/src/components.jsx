import { useEffect, useRef } from 'react'
import { imageUrl } from './services/auth.js'
import { palettes } from './data.js'

export function PageHeading({ title, subtitle, children }) {
  return (
    <header className="page-heading flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1>{title}</h1>
        {subtitle && <p className="subtitle">{subtitle}</p>}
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

export function Art({ work }) {
  const [background, first, second] = palettes[work.palette] ?? palettes.pink
  return (
    <span className="art-visual" style={{ '--art-bg': background, '--art-first': first, '--art-second': second }}>
      {work.image ? <img src={imageUrl(work.image)} alt="" loading="lazy" /> : <span className="art-shapes" aria-hidden="true"><span /><span /></span>}
    </span>
  )
}

// selected: undefined = gewone kaart (klik = groot bekijken), true/false = selecteer-modus.
export function WorkCard({ work, selected, onClick }) {
  return (
    <button type="button" className="work-card" aria-pressed={selected} onClick={onClick}>
      <Art work={work} />
      {selected !== undefined && <span className="pick-mark" aria-hidden="true">{selected ? '✓' : ''}</span>}
      <span className="work-caption">
        <span className="work-title">{work.title}</span>
        {work.medium && <span className="work-medium">{work.medium}</span>}
      </span>
    </button>
  )
}

// Beelden groot bekijken, naast elkaar met hun label: één werk (portfolio) of met/zonder LoRA en sterktes (chat).
// Native <dialog>: Esc sluit, focus gaat terug. Padding in .viewer-body: alleen een klik naast het venster sluit het.
// Geen close() bij opruimen: dat vuurt onClose, en StrictMode ruimt in dev één keer extra op (venster ging meteen dicht).
export function ImageViewer({ items, onClose }) {
  const dialog = useRef(null)
  useEffect(() => {
    if (!dialog.current.open) dialog.current.showModal()
  }, [])
  return (
    <dialog className="viewer" ref={dialog} aria-label={items.map((item) => item.label).join(', ')} onClose={onClose}
      onClick={(event) => { if (event.target === dialog.current) onClose() }}>
      <div className="viewer-body">
        <ul className="viewer-grid" style={{ '--count': items.length }}>
          {items.map((item) => (
            <li key={item.id}>
              <img src={imageUrl(item.image)} alt={item.label} />
              <span>{item.label}</span>
            </li>
          ))}
        </ul>
        <div className="flex justify-end">
          <button type="button" className="pill" autoFocus onClick={onClose}>Sluiten</button>
        </div>
      </div>
    </dialog>
  )
}

// Extra uitleg om open te klappen. Eén stijl voor de hele app (.disclosure in styles.css).
export function Disclosure({ summary, className = '', children }) {
  return (
    <details className={'disclosure ' + className}>
      <summary>{summary}</summary>
      <div className="disclosure-body">{children}</div>
    </details>
  )
}

export const isActive = (task) => task.status === 'queued' || task.status === 'running'

const place = (task) => 'In de wachtrij · plek ' + (task.queue_position + 1)

export function taskState(task) {
  if (task.status === 'done') return 'Klaar'
  if (task.status === 'error') return 'Mislukt'
  if (task.status === 'queued') return place(task)
  if (task.progress > 0) return Math.round(task.progress * 100) + '%'
  if (task.kind !== 'train') return 'Bezig…'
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

// Blijft in de header staan op elke pagina. De stand komt van de backend, dus hij overleeft herladen.
export function TaskStatus({ tasks, finished, onDismiss }) {
  // Alleen trainingen: een vraag aan de sparringpartner zie je in het gesprek zelf.
  const trainings = tasks.filter((task) => task.kind === 'train' && isActive(task))
  const done = tasks.filter((task) => task.kind === 'train' && finished.has(task.id) && !isActive(task))
  if (!trainings.length && !done.length) return null
  return (
    <div className="training-bar" role="status" aria-live="polite">
      <div className="training-bar-inner">
        {trainings.map((task) => (
          <a key={task.id} className="training-pill" href="#/portfolio/loras">
            <strong>{task.payload.name}</strong><TaskProgress task={task} />
          </a>
        ))}
        {done.map((task) => task.status === 'done' ? (
          <a key={task.id} className="training-pill done" href={'#/sparring/lora/' + task.result.lora_id} onClick={() => onDismiss(task.id)}>
            <span aria-hidden="true">✓</span><strong>{task.payload.name}</strong> is klaar · Spar erover
          </a>
        ) : (
          <a key={task.id} className="training-pill failed" href="#/portfolio/loras" onClick={() => onDismiss(task.id)}>
            <span aria-hidden="true">!</span><strong>{task.payload.name}</strong> is mislukt · Bekijk
          </a>
        ))}
      </div>
    </div>
  )
}
