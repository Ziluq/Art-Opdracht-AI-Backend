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
      {work.image ? <img src={work.image} alt={detail ? work.title : ''} /> : (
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

export const isActive = (training) => training.queue_position !== null

export function trainingState(training) {
  if (training.status === 'completed') return 'Klaar'
  if (training.status === 'error' || training.status === 'stopped') return 'Mislukt'
  if (training.queue_position > 0) return 'In de wachtrij · ' + training.queue_position + (training.queue_position === 1 ? ' training' : ' trainingen') + ' voor je'
  if (training.status === 'running' && training.progress > 0) return Math.round(training.progress * 100) + '%'
  return 'Wordt gestart…'
}

export function TrainingProgress({ training }) {
  const running = training.status === 'running' && training.queue_position === 0
  return (
    <span className="training-progress">
      {running && <progress max="1" value={training.progress} aria-hidden="true" />}
      <span>{trainingState(training)}</span>
    </span>
  )
}

// Blijft in de header staan op elke pagina. De stand komt van de backend, dus hij overleeft herladen.
export function TrainingStatus({ trainings, finished, onDismiss }) {
  const active = trainings.filter(isActive)
  const done = trainings.filter((training) => finished.has(training.id) && !isActive(training))
  if (!active.length && !done.length) return null
  return (
    <div className="training-bar" role="status" aria-live="polite">
      <div className="training-bar-inner">
        {active.map((training) => (
          <a key={training.id} className="training-pill" href="#/loras">
            <span aria-hidden="true">✦</span><strong>{training.name}</strong><TrainingProgress training={training} />
          </a>
        ))}
        {done.map((training) => training.status === 'completed' ? (
          <a key={training.id} className="training-pill done" href={'#/atelier/lora/' + training.lora_id} onClick={() => onDismiss(training.id)}>
            <span aria-hidden="true">✓</span><strong>{training.name}</strong> is klaar · Maak een beeld
          </a>
        ) : (
          <a key={training.id} className="training-pill failed" href="#/loras" onClick={() => onDismiss(training.id)}>
            <span aria-hidden="true">!</span><strong>{training.name}</strong> is mislukt · Bekijk
          </a>
        ))}
      </div>
    </div>
  )
}
