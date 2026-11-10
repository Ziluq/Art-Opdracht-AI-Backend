import { useState } from 'react'
import { PageHeading, Search } from '../components.jsx'
import { inspiration } from '../data.js'

const categories = ['Alles', 'Kleur', 'Vorm', 'Fotografie', 'Mixed media', 'Typografie']
const storageKey = 'artlab.saved-inspiration'

function readSaved() {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey))
    return Array.isArray(saved) ? saved : []
  } catch {
    return []
  }
}

export default function Inspiration() {
  const [category, setCategory] = useState('Alles')
  const [query, setQuery] = useState('')
  const [saved, setSaved] = useState(readSaved)
  const [error, setError] = useState('')
  const matches = inspiration.filter((idea) =>
    (category === 'Alles' || idea.categories.includes(category))
    && [idea.title, idea.label, idea.subtitle].join(' ').toLocaleLowerCase('nl').includes(query.trim().toLocaleLowerCase('nl')),
  )

  function toggleSaved(id) {
    const next = saved.includes(id) ? saved.filter((item) => item !== id) : [...saved, id]
    try {
      localStorage.setItem(storageKey, JSON.stringify(next))
      setSaved(next)
      setError('')
    } catch {
      setError('Je favorieten konden niet worden bewaard in deze browser.')
    }
  }

  return (
    <section>
      <PageHeading title="Laat je inspireren ✦" subtitle="Ontdek creatieve richtingen, verzamel ideeën en vertaal ze naar jouw eigen werk." />
      <article className="challenge">
        <div className="challenge-shapes" aria-hidden="true"><span /><span /><span /></div>
        <div className="challenge-copy">
          <p className="eyebrow">Creatieve uitdaging van de week</p>
          <h2>Denk buiten de vorm.</h2>
          <p>Combineer twee materialen die je normaal nooit samen zou gebruiken.<br className="hidden lg:block" /> Wat ontstaat er wanneer je het onverwachte omarmt?</p>
          <a className="pill primary" href="#/atelier/uitdaging">✦ Start uitdaging</a>
        </div>
      </article>
      <section className="inspiration-list" aria-labelledby="discover">
        <h2 id="discover">Ontdek inspiratie</h2>
        <p className="subtitle">Een startpunt voor je volgende experiment</p>
        <div className="inspiration-tools">
          <div className="filter-list flex flex-wrap gap-2" role="group" aria-label="Categorie">
            {categories.map((filter) => (
              <button className="pill" aria-pressed={filter === category} key={filter} onClick={() => setCategory(filter)}>{filter}</button>
            ))}
          </div>
          <Search label="Zoek inspiratie…" value={query} onChange={setQuery} />
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        {matches.length ? <div className="inspiration-grid">
          {matches.map((idea) => (
            <article className="idea panel" key={idea.id}>
              <div className={'idea-art ' + idea.shape} aria-hidden="true"
                style={{ '--art-bg': idea.colors[0], '--art-first': idea.colors[1], '--art-second': idea.colors[2] }}>
                <span>{idea.shape === 'type' ? 'A' : ''}</span><span />
              </div>
              <div className="idea-copy">
                <p className="eyebrow">{idea.label}</p>
                <h3>{idea.title}</h3>
                <p className="subtitle">{idea.subtitle}</p>
                <button className="text-link" aria-label={(saved.includes(idea.id) ? 'Bewaard' : 'Bewaar') + ' · ' + idea.title}
                  aria-pressed={saved.includes(idea.id)} onClick={() => toggleSaved(idea.id)}>
                  {saved.includes(idea.id) ? '♥ Bewaard' : '♡ Bewaar'}
                </button>
              </div>
            </article>
          ))}
        </div> : <p className="empty-state" role="status">Geen inspiratiekaarten gevonden. Pas je filter of zoekterm aan.</p>}
      </section>
    </section>
  )
}
