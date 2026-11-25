import { useEffect, useRef, useState } from 'react'
import { Search, WorkCard } from '../components.jsx'
import { imageUrl } from '../services/auth.js'
import { deleteWork, imageTypes, maxImageSize, uploadWork } from '../services/portfolio.js'
import Loras from './Loras.jsx'

// Eén werk groot bekijken. Native <dialog>: Esc sluit, focus gaat terug naar de kaart.
function Viewer({ work, onClose }) {
  const dialog = useRef(null)
  // Geen close() bij opruimen: dat vuurt onClose, en StrictMode ruimt in dev één keer extra op (venster ging meteen dicht).
  useEffect(() => {
    if (!dialog.current.open) dialog.current.showModal()
  }, [])
  return (
    <dialog className="viewer" ref={dialog} aria-label={work.title} onClose={onClose}
      onClick={(event) => { if (event.target === dialog.current) onClose() }}>
      <img src={imageUrl(work.image)} alt={work.title} />
      <div className="flex items-center justify-between gap-3">
        <p className="viewer-title">{work.title}</p>
        <button type="button" className="pill" autoFocus onClick={onClose}>Sluiten</button>
      </div>
    </dialog>
  )
}

// Elk bestand heeft een eigen status: één fout houdt de rest niet tegen, en een mislukt bestand kan opnieuw.
function UploadStatus({ queue, onRetry, onClear }) {
  const done = queue.filter((item) => item.status === 'klaar').length
  const busy = queue.some((item) => item.status === 'wacht' || item.status === 'bezig')
  const failed = queue.filter((item) => item.status === 'fout')
  if (!queue.length) return null
  return (
    <section className="upload-status" aria-live="polite">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p><strong>{busy ? 'Uploaden' : 'Klaar'}:</strong> <span className="tabular">{done} van {queue.length}</span> {queue.length === 1 ? 'werk' : 'werken'} toegevoegd</p>
        {!busy && <button type="button" className="text-link" onClick={onClear}>Sluiten</button>}
      </div>
      {busy && <progress max={queue.length} value={done} aria-hidden="true" />}
      {failed.length > 0 && (
        <ul className="upload-failed">
          {failed.map((item) => (
            <li key={item.key}>
              {item.preview ? <img src={item.preview} alt="" /> : <span className="upload-icon" aria-hidden="true">!</span>}
              <span className="min-w-0 flex-1"><strong>{item.file.name}</strong> {item.error}</span>
              {/* Verkeerd type of te groot lukt nooit: dan geen Opnieuw */}
              {item.preview && item.file.size <= maxImageSize && <button type="button" className="pill" onClick={() => onRetry(item)}>Opnieuw</button>}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function DeleteSelected({ count, onDelete, onCancel }) {
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const label = 'Verwijder ' + count + (count === 1 ? ' werk' : ' werken')

  async function remove() {
    setBusy(true)
    await onDelete()
    setBusy(false)
    setConfirming(false)
  }

  if (!confirming) {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="pill danger" disabled={!count} onClick={() => setConfirming(true)}>{label}</button>
        <button type="button" className="pill" onClick={onCancel}>Klaar</button>
      </div>
    )
  }
  return (
    <div className="selection-confirm" role="alert">
      <p className="subtitle">{count === 1 ? 'Dit werk verdwijnt' : 'Deze ' + count + ' werken verdwijnen'} definitief, met de afbeelding. LoRA’s die al getraind zijn blijven bestaan.</p>
      <div className="flex flex-wrap gap-2">
        <button type="button" className="pill danger" disabled={busy} onClick={remove}>{busy ? 'Verwijderen…' : label}</button>
        <button type="button" className="pill" disabled={busy} autoFocus onClick={() => setConfirming(false)}>Werken houden</button>
      </div>
    </div>
  )
}

export default function Portfolio({ works, loading, onAdd, onDelete, tasks, onTasksChange }) {
  const [query, setQuery] = useState('')
  const [latest, setLatest] = useState(false)
  const [queue, setQueue] = useState([])
  const [dragging, setDragging] = useState(false)
  const [selecting, setSelecting] = useState(false)
  const [selected, setSelected] = useState(() => new Set())
  const [viewing, setViewing] = useState(null)
  const [error, setError] = useState('')
  const picker = useRef(null)
  const nextKey = useRef(0)  // hoort bij deze lijst: een module-teller liep na herladen (HMR) dubbel
  const results = works.filter(({ title, medium, tags }) =>
    [title, medium, ...tags].join(' ').toLocaleLowerCase('nl').includes(query.trim().toLocaleLowerCase('nl')),
  )
  if (latest) results.sort((a, b) => new Date(b.date) - new Date(a.date))

  const update = (key, fields) => setQueue((list) => list.map((item) => item.key === key ? { ...item, ...fields } : item))

  async function upload(item) {
    update(item.key, { status: 'bezig', error: '' })
    try {
      onAdd(await uploadWork(item.file))
      update(item.key, { status: 'klaar' })
    } catch (problem) {
      update(item.key, { status: 'fout', error: problem.message })
    }
  }

  async function addFiles(files) {
    const items = [...files].map((file) => ({
      key: nextKey.current++, file, status: 'wacht', error: '',
      preview: imageTypes.includes(file.type) ? URL.createObjectURL(file) : null,
    }))
    if (!items.length) return
    setQueue((list) => [...list.filter((item) => item.status !== 'klaar'), ...items])
    for (const item of items) await upload(item)  // na elkaar: de backend leest elk bestand helemaal in
  }

  function clearQueue() {
    queue.forEach((item) => item.preview && URL.revokeObjectURL(item.preview))
    setQueue([])
  }

  function toggle(id) {
    setSelected((current) => {
      const next = new Set(current)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })
  }

  function stopSelecting() {
    setSelecting(false)
    setSelected(new Set())
  }

  async function removeSelected() {
    setError('')
    let failed = 0
    for (const id of selected) {
      try {
        await deleteWork(id)
        onDelete(id)
      } catch {
        failed += 1
      }
    }
    if (failed) setError(failed + (failed === 1 ? ' werk kon' : ' werken konden') + ' niet worden verwijderd. Probeer het opnieuw.')
    setSelected(new Set())
    if (!failed) setSelecting(false)
  }

  const allShown = results.length > 0 && results.every((work) => selected.has(work.id))

  return (
    <section>
      <header className="portfolio-hero">
        <div className="hero-inner">
          <div className="hero-copy">
            <p className="eyebrow">Fontys · Kunst &amp; Design</p>
            <h1>Jouw werk.<br />Jouw wereld.</h1>
            <p className="subtitle">Upload je werk, train er een LoRA op en ontdek met je sparringpartner wat er steeds terugkomt.</p>
            <button className="hero-button" onClick={() => picker.current.click()}>
              Werk toevoegen <span aria-hidden="true">↗</span>
            </button>
            <input ref={picker} type="file" multiple accept={imageTypes.join(',')} hidden
              onChange={(event) => { addFiles(event.target.files); event.target.value = '' }} />
          </div>
          <img className="hero-art" src={import.meta.env.BASE_URL + 'studio.svg'} alt="" />
        </div>
      </header>
      <div className={'portfolio-list' + (dragging ? ' dropping' : '')}
        onDragOver={(event) => { if (event.dataTransfer.types.includes('Files')) { event.preventDefault(); setDragging(true) } }}
        onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false) }}
        onDrop={(event) => { event.preventDefault(); setDragging(false); addFiles(event.dataTransfer.files) }}>
        {dragging && <p className="drop-hint" aria-hidden="true">Laat los om te uploaden</p>}
        <div className="gallery-heading flex flex-wrap items-end justify-between gap-4">
          <div>
            <h2>Mijn portfolio</h2>
            <p className="subtitle" role="status">
              {selecting
                ? selected.size + ' van ' + results.length + ' geselecteerd'
                : results.length + (results.length === 1 ? ' kunstwerk' : ' kunstwerken') + ' · sleep afbeeldingen hierheen om ze toe te voegen'}
            </p>
          </div>
          {selecting ? (
            <div className="portfolio-tools flex flex-wrap items-center gap-3">
              <button type="button" className="pill" disabled={!results.length}
                onClick={() => setSelected(allShown ? new Set() : new Set(results.map((work) => work.id)))}>
                {allShown ? 'Niets selecteren' : 'Alles selecteren'}
              </button>
              <DeleteSelected count={selected.size} onDelete={removeSelected} onCancel={stopSelecting} />
            </div>
          ) : (
            <div className="portfolio-tools flex flex-wrap items-center gap-3">
              <Search label="Zoek op titel…" value={query} onChange={setQuery} />
              <div className="flex gap-3" role="group" aria-label="Volgorde">
                <button className="pill" aria-pressed={!latest} onClick={() => setLatest(false)}>Alles</button>
                <button className="pill" aria-pressed={latest} onClick={() => setLatest(true)}>Nieuwste</button>
              </div>
              <button type="button" className="pill" disabled={!works.length} onClick={() => setSelecting(true)}>Selecteer</button>
            </div>
          )}
        </div>
        <UploadStatus queue={queue} onRetry={upload} onClear={clearQueue} />
        {error && <p className="error" role="alert">{error}</p>}
        {results.length ? (
          <div className="portfolio-grid" aria-label="Kunstwerken">
            {results.map((work) => (
              <WorkCard key={work.id} work={work} selected={selecting ? selected.has(work.id) : undefined}
                onClick={() => selecting ? toggle(work.id) : setViewing(work)} />
            ))}
          </div>
        ) : <p className="empty-state" role="status">{works.length
          ? 'Geen kunstwerken gevonden. Probeer een andere zoekterm.'
          : loading ? 'Portfolio laden…' : 'Je portfolio is nog leeg. Kies Werk toevoegen of sleep afbeeldingen hierheen. Je kunt er veel tegelijk kiezen.'}</p>}
        <Loras works={works} loading={loading} tasks={tasks} onTasksChange={onTasksChange} />
      </div>
      {viewing && <Viewer work={viewing} onClose={() => setViewing(null)} />}
    </section>
  )
}
