import { imageUrl } from '../services/auth.js'
import { useEffect, useRef, useState } from 'react'
import { Disclosure, TaskProgress } from '../components.jsx'
import {
  cancelTask, deleteLora, listLoras, maxWorks, minWorks, renameLora, startTraining, trainableImage,
} from '../services/ai.js'

const dateFormat = new Intl.DateTimeFormat('nl-NL', { day: 'numeric', month: 'short', year: 'numeric' })

function NewLora({ works, loading, defaultName, onStarted }) {
  const trainable = works.filter(trainableImage)
  const [excluded, setExcluded] = useState(() => new Set())
  const [name, setName] = useState(null)
  const [starting, setStarting] = useState(false)
  const [error, setError] = useState('')
  const lock = useRef(false)
  const chosen = trainable.filter((work) => !excluded.has(work.id))
  const enough = chosen.length >= minWorks && chosen.length <= maxWorks
  const finalName = (name ?? defaultName).trim()

  function toggle(id) {
    setExcluded((current) => {
      const next = new Set(current)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })
  }

  async function start(event) {
    event.preventDefault()
    if (!enough || !finalName || lock.current) return
    lock.current = true
    setStarting(true)
    setError('')
    try {
      await startTraining(finalName, chosen.map((work) => work.id))
      setName(null)
      onStarted()
    } catch (problem) {
      setError(problem.message)
    } finally {
      lock.current = false
      setStarting(false)
    }
  }

  if (loading) return <section className="panel style-panel"><h2>Nieuwe LoRA trainen</h2><p className="subtitle">Portfolio laden…</p></section>
  return (
    <form className="panel style-panel" aria-labelledby="new-lora" onSubmit={start}>
      <h2 id="new-lora">Nieuwe LoRA trainen</h2>
      {works.length ? (
        <ul className="pick-grid">
          {works.map((work) => {
            const usable = trainableImage(work)
            const on = usable && !excluded.has(work.id)
            return (
              <li key={work.id}>
                <button type="button" className="pick" aria-pressed={on} disabled={!usable} onClick={() => toggle(work.id)}
                  title={usable ? undefined : 'GIF en AVIF kunnen niet mee in een training'}>
                  <img src={imageUrl(work.image)} alt="" />
                  <span className="pick-mark" aria-hidden="true">{on ? '✓' : ''}</span>
                  <span className="pick-title">{work.title}</span>
                </button>
              </li>
            )
          })}
        </ul>
      ) : <p className="empty-state">Je portfolio is nog leeg. Voeg eerst werk toe.</p>}
      <div className="form-fields style-fields">
        <label>Naam van de LoRA
          <input value={name ?? defaultName} maxLength="60" onChange={(event) => setName(event.target.value)} />
        </label>
      </div>
      <p className={'subtitle tabular mt-3' + (enough ? '' : ' warn')} aria-live="polite">
        {chosen.length} van {works.length} werken gaan mee. Kies er {minWorks} tot {maxWorks}.
        {trainable.length < works.length && ' GIF en AVIF kunnen niet mee.'}
      </p>
      {error && <p className="error" role="alert">{error}</p>}
      <button className="pill mt-4" disabled={starting || !enough || !finalName}
        title="Duurt ongeveer 20 tot 30 minuten. Vragen aan je sparringpartner wachten zolang.">
        {starting ? 'Training starten…' : 'Start training'}
      </button>
    </form>
  )
}

function LoraRow({ lora, onChange }) {
  const [editing, setEditing] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function act(action) {
    setBusy(true)
    setError('')
    try {
      await action()
      setEditing(false)
      onChange()
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  function rename(event) {
    event.preventDefault()
    const name = new FormData(event.currentTarget).get('name').trim()
    if (name) act(() => renameLora(lora.id, name))
  }

  return (
    <li className="style-row">
      <div className="style-info">
        {editing ? (
          <form className="flex flex-wrap gap-2" onSubmit={rename}>
            <label className="sr-only" htmlFor={'name-' + lora.id}>Nieuwe naam</label>
            <input id={'name-' + lora.id} name="name" className="text-input" defaultValue={lora.name} maxLength="60" autoFocus required />
            <button className="pill primary" disabled={busy}>Bewaar</button>
            <button type="button" className="pill" disabled={busy} onClick={() => setEditing(false)}>Annuleer</button>
          </form>
        ) : <h3>{lora.name}</h3>}
        <p className="subtitle">{lora.work_count} werken · {dateFormat.format(new Date(lora.created_at))} · versie {lora.sha256.slice(0, 8)}</p>
        {confirming && <p className="subtitle mt-2">De LoRA verdwijnt. Je gesprekken blijven bewaard, maar zonder deze LoRA.</p>}
        {error && <p className="error" role="alert">{error}</p>}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {confirming ? <>
          <button type="button" className="pill danger" disabled={busy} onClick={() => act(() => deleteLora(lora.id))}>
            {busy ? 'Verwijderen…' : 'Verwijder LoRA'}
          </button>
          <button type="button" className="pill" disabled={busy} autoFocus onClick={() => setConfirming(false)}>LoRA houden</button>
        </> : <>
          <a className="pill" href={'#/sparring/lora/' + lora.id}>Spar hierover</a>
          {!editing && <button type="button" className="pill" onClick={() => setEditing(true)}>Hernoem</button>}
          <button type="button" className="text-link" onClick={() => setConfirming(true)}>Verwijder</button>
        </>}
      </div>
    </li>
  )
}

function TrainingRow({ task, onChange }) {
  const [error, setError] = useState('')
  async function remove() {
    try {
      await cancelTask(task.id)
      onChange()
    } catch (problem) {
      setError(problem.message)
    }
  }
  return (
    <li className="style-row">
      <div className="style-info">
        <h3>{task.payload.name}</h3>
        <p className="subtitle"><TaskProgress task={task} /> · {task.payload.work_ids.length} werken</p>
        {task.error && <p className="error">{task.error}</p>}
        {error && <p className="error" role="alert">{error}</p>}
      </div>
      {task.status === 'queued' && <button type="button" className="text-link" onClick={remove}>Annuleer</button>}
      {task.status === 'error' && <button type="button" className="text-link" onClick={remove}>Verwijder uit lijst</button>}
    </li>
  )
}

export default function Loras({ works, loading, tasks, onTasksChange }) {
  const [loras, setLoras] = useState(null)
  const [loadError, setLoadError] = useState(false)
  const trainings = tasks.filter((task) => task.kind === 'train')
  const open = trainings.filter((task) => task.status !== 'done')
  const completed = trainings.length - open.length

  function refresh() {
    listLoras().then(setLoras).catch(() => setLoadError(true))
  }

  useEffect(refresh, [completed])  // een training klaar = een nieuwe LoRA

  // Zonder werk valt er niets te trainen: dan alleen tonen als er nog LoRA's of trainingen van vroeger zijn.
  if (!works.length && !loading && !loras?.length && !open.length) return null

  return (
    <section className="lora-section" id="loras" aria-labelledby="loras-heading">
      <div className="gallery-heading">
        <h2 id="loras-heading">Mijn LoRA’s</h2>
        <Disclosure summary="Wat is een LoRA?" className="mt-2">
          <p>Een LoRA leert wat er steeds terugkomt in de werken die je kiest. Je sparringpartner gebruikt hem als spiegel.</p>
        </Disclosure>
      </div>
      <div className="styles-grid">
        {(works.length > 0 || loading) && <NewLora works={works} loading={loading} defaultName={'LoRA ' + ((loras?.length ?? 0) + open.length + 1)} onStarted={onTasksChange} />}
        <div className="grid content-start gap-5">
          {open.length > 0 && (
            <section className="panel style-panel" aria-labelledby="trainings">
              <h2 id="trainings">Trainingen</h2>
              <ul>{open.map((task) => <TrainingRow key={task.id} task={task} onChange={onTasksChange} />)}</ul>
            </section>
          )}
          <section className="panel style-panel" aria-labelledby="lora-list">
            <h2 id="lora-list">Jouw LoRA’s</h2>
            {loadError ? <p className="error" role="alert">Je LoRA’s konden niet worden geladen. Ververs de pagina om het opnieuw te proberen.</p>
              : loras === null ? <p className="subtitle">LoRA’s laden…</p>
              : loras.length ? <ul>{loras.map((lora) => <LoraRow key={lora.id} lora={lora} onChange={refresh} />)}</ul>
              : <p className="empty-state">Nog geen LoRA’s. Kies werken en start een training.</p>}
          </section>
        </div>
      </div>
    </section>
  )
}
