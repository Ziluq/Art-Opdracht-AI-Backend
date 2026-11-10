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
