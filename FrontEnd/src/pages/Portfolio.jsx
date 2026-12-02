import { useEffect, useRef, useState } from 'react'
import { Search, WorkCard } from '../components.jsx'
import { imageUrl } from '../services/auth.js'
import { deleteWork, imageTypes, maxImageSize, uploadWork } from '../services/portfolio.js'
import Loras from './Loras.jsx'

const fileRules = 'JPG, PNG, WebP, GIF of AVIF, tot ' + maxImageSize / 1024 / 1024 + ' MB per bestand.'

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

const deleteLabel = (count) => count === 1 ? 'Verwijder dit werk' : count ? 'Verwijder deze ' + count + ' werken' : 'Verwijder werk'

// Laatste stap voor verwijderen. Native <dialog>: Esc of klikken naast het venster = houden.
function ConfirmDelete({ count, onConfirm, onClose }) {
  const dialog = useRef(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!dialog.current.open) dialog.current.showModal()
  }, [])

  async function remove() {
    setBusy(true)
    await onConfirm()
    onClose()
  }

  return (
    <dialog className="confirm" ref={dialog} aria-labelledby="confirm-title"
      onCancel={(event) => { if (busy) event.preventDefault() }} onClose={() => { if (!busy) onClose() }}
      onClick={(event) => { if (event.target === dialog.current && !busy) onClose() }}>
      <h2 id="confirm-title">{count === 1 ? 'Dit werk verwijderen?' : 'Deze ' + count + ' werken verwijderen?'}</h2>
      <p>{count === 1 ? 'Het werk verdwijnt' : 'De werken verdwijnen'} definitief, met de afbeelding. LoRA’s die al getraind zijn blijven bestaan.</p>
      <div className="confirm-actions">
        <button type="button" className="pill" autoFocus disabled={busy} onClick={onClose}>{count === 1 ? 'Werk houden' : 'Werken houden'}</button>
        <button type="button" className="pill danger" disabled={busy} onClick={remove}>{busy ? 'Verwijderen…' : deleteLabel(count)}</button>
      </div>
    </dialog>
  )
}

export default function Portfolio({ works, loading, onAdd, onDelete, tasks, onTasksChange }) {
  const [query, setQuery] = useState('')
  const [queue, setQueue] = useState([])
  const [dragging, setDragging] = useState(false)
  const [selecting, setSelecting] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [selected, setSelected] = useState(() => new Set())
  const [viewing, setViewing] = useState(null)
  const [error, setError] = useState('')
  const picker = useRef(null)
  const nextKey = useRef(0)  // hoort bij deze lijst: een module-teller liep na herladen (HMR) dubbel
  // Alleen op titel, zoals het zoekveld zegt. De volgorde komt al nieuwste eerst uit App.
  const results = works.filter(({ title }) => title.toLocaleLowerCase('nl').includes(query.trim().toLocaleLowerCase('nl')))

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

  const empty = !works.length && !loading

  return (
    <section>
      <div className={'portfolio-list' + (dragging ? ' dropping' : '')}
        onDragOver={(event) => { if (event.dataTransfer.types.includes('Files')) { event.preventDefault(); setDragging(true) } }}
        onDragLeave={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false) }}
        onDrop={(event) => { event.preventDefault(); setDragging(false); addFiles(event.dataTransfer.files) }}>
        {dragging && <p className="drop-hint" aria-hidden="true">Laat los om te uploaden · {fileRules}</p>}
        <input ref={picker} type="file" multiple accept={imageTypes.join(',')} hidden
          onChange={(event) => { addFiles(event.target.files); event.target.value = '' }} />
        <div className="gallery-heading flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1>Mijn portfolio</h1>
            {!empty && <p className="subtitle tabular" role="status">
              {!selecting ? results.length + (results.length === 1 ? ' kunstwerk' : ' kunstwerken')
                : selected.size ? selected.size + ' van ' + works.length + ' gekozen'
                : 'Klik op de werken die je wilt verwijderen'}
            </p>}
          </div>
          {!empty && (
            <div className="portfolio-tools flex flex-wrap items-center gap-3">
              <Search label="Zoek op titel…" value={query} onChange={setQuery} />
              {selecting ? <>
                <button type="button" className="pill" onClick={stopSelecting}>Annuleer</button>
                <button type="button" className="pill danger" disabled={!selected.size} onClick={() => setConfirming(true)}>
                  {deleteLabel(selected.size)}
                </button>
              </> : <>
                <button type="button" className="pill" onClick={() => setSelecting(true)}>Verwijderen</button>
                <button type="button" className="pill primary" title={'Of sleep afbeeldingen naar deze pagina. ' + fileRules}
                  onClick={() => picker.current.click()}>Werk toevoegen</button>
              </>}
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
        ) : works.length || loading ? (
          <p className="empty-state" role="status">{works.length ? 'Geen kunstwerken gevonden. Probeer een andere zoekterm.' : 'Portfolio laden…'}</p>
        ) : (
          // Nog niets: uploaden is de enige stap die nu telt, dus groot en als eerste.
          <div className="first-upload">
            <svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true">
              <rect x="5" y="9" width="38" height="30" rx="4" fill="none" stroke="currentColor" strokeWidth="2.5" />
              <circle cx="17" cy="19" r="3.5" fill="currentColor" />
              <path d="M8 35l11-11 8 8 5-5 11 11" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinejoin="round" />
            </svg>
            <h2>Voeg je eerste werk toe</h2>
            <p>Sleep afbeeldingen hierheen of kies ze op je computer. Je kunt er veel tegelijk kiezen.</p>
            <button type="button" className="pill primary" onClick={() => picker.current.click()}>Werk toevoegen</button>
            <small>{fileRules}</small>
          </div>
        )}
        <Loras works={works} loading={loading} tasks={tasks} onTasksChange={onTasksChange} />
      </div>
      {viewing && <Viewer work={viewing} onClose={() => setViewing(null)} />}
      {confirming && <ConfirmDelete count={selected.size} onConfirm={removeSelected} onClose={() => setConfirming(false)} />}
    </section>
  )
}
