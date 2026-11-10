import { useEffect, useRef, useState } from 'react'
import { Search, WorkCard } from '../components.jsx'
import { addWork, imageTypes, readLocalImage } from '../services/portfolio.js'

function AddWorkDialog({ onAdd, onClose }) {
  const dialog = useRef(null)
  const [image, setImage] = useState('')
  const [reading, setReading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const readingId = useRef(0)
  const savingNow = useRef(false)

  useEffect(() => {
    const element = dialog.current
    element.showModal()
    return () => element.close()
  }, [])

  async function pickImage(event) {
    const file = event.target.files[0]
    const id = ++readingId.current
    setImage('')
    setError('')
    setReading(Boolean(file))
    if (!file) return
    try {
      const source = await readLocalImage(file)
      if (readingId.current === id) setImage(source)
    } catch (problem) {
      if (readingId.current === id) setError(problem.message)
    } finally {
      if (readingId.current === id) setReading(false)
    }
  }

  async function save(event) {
    event.preventDefault()
    if (savingNow.current || reading) return
    const form = new FormData(event.currentTarget)
    const title = form.get('title').trim()
    const medium = form.get('medium').trim()
    if (!title || !medium || !image) {
      setError('Vul een titel en medium in en kies een geldige afbeelding.')
      return
    }
    savingNow.current = true
    setSaving(true)
    setError('')
    const work = {
      id: crypto.randomUUID(),
      title, medium, image,
      date: new Date().toISOString(),
      description: form.get('description').trim(),
      tags: [...new Set(form.get('tags').split(',').map((tag) => tag.trim()).filter(Boolean))].slice(0, 6),
    }
    try {
      await addWork(work)
      onAdd(work)
    } catch {
      setError('Opslaan is mislukt. Controleer of je browser lokale opslag toestaat en probeer opnieuw.')
      savingNow.current = false
      setSaving(false)
    }
  }

  return (
    <dialog className="work-dialog" ref={dialog} aria-labelledby="add-heading" onCancel={(event) => {
      event.preventDefault()
      if (!savingNow.current) onClose()
    }}>
      <form onSubmit={save}>
        <div className="flex items-center justify-between gap-4">
          <h2 id="add-heading">Werk toevoegen</h2>
          <button type="button" className="icon-button" aria-label="Sluiten" disabled={saving} onClick={onClose}>×</button>
        </div>
        <p className="subtitle">Je afbeelding wordt in deze browser bewaard.</p>
        <fieldset className="form-fields" disabled={saving}>
          <label>Titel <input name="title" required maxLength="80" placeholder="Bijv. Studie in blauw" /></label>
          <label>Medium <input name="medium" required maxLength="48" placeholder="Bijv. Collage" /></label>
          <label>Afbeelding <input type="file" required accept={imageTypes.join(',')} onChange={pickImage} /></label>
          <small>JPG, PNG, WebP, GIF of AVIF · maximaal 12 MB</small>
          {image && <img className="upload-preview" src={image} alt="Voorbeeld van gekozen afbeelding" />}
          <label>Beschrijving <textarea name="description" rows="2" maxLength="800" /></label>
          <label>Thema’s <input name="tags" maxLength="140" placeholder="Bijv. Kleur, Vorm" /></label>
        </fieldset>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" className="pill" disabled={saving} onClick={onClose}>Annuleren</button>
          <button className="pill primary" disabled={reading || saving}>{saving ? 'Opslaan…' : 'Bewaar werk'}</button>
        </div>
      </form>
    </dialog>
  )
}

export default function Portfolio({ works, onAdd }) {
  const [query, setQuery] = useState('')
  const [latest, setLatest] = useState(false)
  const [adding, setAdding] = useState(false)
  const results = works.filter(({ title, medium, tags }) =>
    [title, medium, ...tags].join(' ').toLocaleLowerCase('nl').includes(query.trim().toLocaleLowerCase('nl')),
  )
  if (latest) results.sort((a, b) => new Date(b.date) - new Date(a.date))

  return (
    <section>
      <header className="portfolio-hero">
        <div className="hero-inner">
          <div className="hero-copy">
            <p className="eyebrow">Fontys · Kunst &amp; Design</p>
            <h1>Jouw werk.<br />Jouw wereld.</h1>
            <p className="subtitle">Verzamel je creaties, ontdek verbanden en ontwikkel je eigen stijl.</p>
            <button className="hero-button" onClick={() => setAdding(true)}>
              Werk toevoegen <span aria-hidden="true">↗</span>
            </button>
          </div>
          <img className="hero-art" src={import.meta.env.BASE_URL + 'studio.svg'} alt="" />
        </div>
      </header>
      <div className="portfolio-list">
        <div className="gallery-heading flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2>Mijn portfolio</h2>
            <p className="subtitle" role="status">{results.length} {results.length === 1 ? 'kunstwerk' : 'kunstwerken'}</p>
          </div>
          <div className="portfolio-tools flex flex-wrap items-center gap-3">
            <Search label="Zoek op titel, medium of thema…" value={query} onChange={setQuery} />
            <div className="flex gap-3" role="group" aria-label="Volgorde">
              <button className="pill" aria-pressed={!latest} onClick={() => setLatest(false)}>Alles</button>
              <button className="pill" aria-pressed={latest} onClick={() => setLatest(true)}>Nieuwste</button>
            </div>
          </div>
        </div>
        {results.length ? (
          <div className="portfolio-grid" aria-label="Kunstwerken">
            {results.map((work) => <WorkCard key={work.id} work={work} />)}
          </div>
        ) : <p className="empty-state" role="status">Geen kunstwerken gevonden. Probeer een andere zoekterm.</p>}
      </div>
      {adding && <AddWorkDialog onClose={() => setAdding(false)} onAdd={(work) => {
        setAdding(false)
        onAdd(work)
      }} />}
    </section>
  )
}
