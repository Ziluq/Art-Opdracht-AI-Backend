import { useState } from 'react'
import { Art, PageHeading } from '../components.jsx'
import { deleteWork } from '../services/portfolio.js'

function DeleteWork({ work, onDelete }) {
  const [confirming, setConfirming] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState('')

  async function remove() {
    setDeleting(true)
    setError('')
    try {
      await deleteWork(work.id)
      onDelete(work.id)
    } catch (e) {
      setError(e.message)
      setDeleting(false)
    }
  }

  if (!confirming) {
    return (
      <div className="detail-delete">
        <button type="button" className="text-link" onClick={() => setConfirming(true)}>Werk verwijderen</button>
      </div>
    )
  }
  return (
    <div className="detail-delete">
      <p className="subtitle">Het werk en de afbeelding verdwijnen definitief uit je portfolio.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <button type="button" className="pill danger" disabled={deleting} onClick={remove}>
          {deleting ? 'Verwijderen…' : 'Verwijder werk'}
        </button>
        <button type="button" className="pill" disabled={deleting} autoFocus onClick={() => setConfirming(false)}>Werk houden</button>
      </div>
    </div>
  )
}

export default function WorkDetail({ work, loading, onDelete }) {
  return (
    <section>
      <a className="text-link back-link" href="#/portfolio">← Terug naar portfolio</a>
      {work ? (
        <>
          <PageHeading title={work.title} subtitle={[work.medium, work.date.slice(0, 4), 'Persoonlijk project'].filter(Boolean).join('  •  ')} />
          <div className="detail-grid">
            <Art work={work} detail />
            <article className="panel work-info">
              <h2>Over dit werk</h2>
              <p className="subtitle description">{work.description || 'Bij dit werk is nog geen beschrijving toegevoegd.'}</p>
              <div className="work-themes">
                <p className="eyebrow">Thema’s</p>
                {work.tags.length ? <ul className="flex flex-wrap gap-2">
                  {work.tags.map((tag, index) => <li className={'tag tag-' + index % 3} key={tag}>{tag}</li>)}
                </ul> : <p className="subtitle">Geen thema’s toegevoegd.</p>}
              </div>
              <div className="detail-cta">
                <p className="eyebrow">Verder met AI</p>
                <h3>Ontdek wat dit werk zegt over je stijl en creatieve keuzes.</h3>
                <a className="pill primary" href={'#/atelier/' + work.id}>✦ Bespreek met AI</a>
              </div>
              <DeleteWork key={work.id} work={work} onDelete={onDelete} />
            </article>
          </div>
        </>
      ) : <h1 className="mt-6">{loading ? 'Kunstwerk laden…' : 'Kunstwerk niet gevonden'}</h1>}
    </section>
  )
}
