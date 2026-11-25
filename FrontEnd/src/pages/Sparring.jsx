import { useEffect, useRef, useState } from 'react'
import { PageHeading, isActive } from '../components.jsx'
import { imageUrl } from '../services/auth.js'
import {
  cancelTask, createConversation, deleteConversation, getConversation, listConversations, listLoras, retryMessage,
  sendMessage,
} from '../services/ai.js'

const dateFormat = new Intl.DateTimeFormat('nl-NL', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
const decimal = (value) => String(value).replace('.', ',')

// De werkvormen uit het plan van aanpak, als eerste vraag. needsLora: zonder LoRA valt er niets uit te vergroten.
const starters = [
  { text: 'Wat komt er steeds terug in mijn werk?', label: 'Patronen benoemen' },
  { text: 'Vergroot mijn stijl uit. Welke gewoontes zie je dan?', label: 'Stijl uitvergroten', needsLora: true },
  { text: 'Laat hetzelfde beeld zien met en zonder mijn LoRA.', label: 'Met en zonder LoRA', needsLora: true },
  { text: 'Wat ligt er buiten mijn portfolio? Laat een richting zien die ik nog niet op ga.', label: 'Ruimte laten zien' },
  { text: 'Ik heb een idee: ', label: 'Een idee onderzoeken', fill: true },
]

function Explanation({ meta }) {
  if (meta.tool === 'genereer_beelden') {
    return (
      <dl className="generation-meta">
        <dt>Prompt</dt><dd>{meta.prompt}</dd>
        <dt>Seed</dt><dd>{meta.seed}</dd>
        <dt>Sterktes</dt><dd>{meta.sterktes.map(decimal).join(' · ')} (0 = zonder LoRA)</dd>
        <dt>LoRA</dt><dd>{meta.lora ?? 'Geen'}</dd>
        <dt>Basismodel</dt><dd>{meta.basismodel}</dd>
      </dl>
    )
  }
  return <p className="subtitle">Gekozen uit je eigen portfolio, als bewijs bij wat je sparringpartner ziet.</p>
}

// Een tool-bericht: beelden naast elkaar, met uitleg hoe ze tot stand kwamen.
function ToolResult({ message }) {
  const meta = message.meta ?? {}
  if (meta.tool === 'analyseer_portfolio') {
    return (
      <details className="tool-note">
        <summary>✦ Bekeek {meta.werken.length} {meta.werken.length === 1 ? 'werk' : 'werken'}: kleur, textuur, onderwerp en compositie</summary>
        <p className="subtitle">{meta.lora ? 'De werken waarop je LoRA “' + meta.lora + '” getraind is: ' : 'Je portfolio: '}{meta.werken.join(', ')}.</p>
      </details>
    )
  }
  if (!message.attachments?.length) return null  // een foute aanroep van het model: niet voor de student
  return (
    <figure className="evidence">
      <ul className="evidence-grid">
        {message.attachments.map((item) => (
          <li key={item.id}>
            <a href={imageUrl(item.image)} target="_blank" rel="noreferrer">
              <img src={imageUrl(item.image)} alt={item.label} />
            </a>
            <span>{item.label}</span>
          </li>
        ))}
      </ul>
      <figcaption>
        <details>
          <summary className="text-link">Hoe kwam dit tot stand?</summary>
          <Explanation meta={meta} />
        </details>
      </figcaption>
    </figure>
  )
}

function Mirror({ lora, works }) {
  const ids = new Set(lora?.dataset_id?.split(',') ?? [])
  const trained = works.filter((work) => ids.has(work.id))
  return (
    <aside className="panel mirror" aria-labelledby="mirror-title">
      <h2 id="mirror-title">Waar kijkt je sparringpartner naar?</h2>
      <p className="subtitle">
        {lora
          ? 'Je LoRA “' + lora.name + '” heeft geleerd wat er steeds terugkomt in deze werken. Daarmee houdt je sparringpartner je een spiegel voor.'
          : 'Zonder LoRA kijkt je sparringpartner naar je hele portfolio en maakt hij beelden zonder jouw stijl.'}
      </p>
      {trained.length > 0 && (
        <ul className="mirror-grid">
          {trained.map((work) => <li key={work.id}><img src={imageUrl(work.image)} alt={work.title} title={work.title} /></li>)}
        </ul>
      )}
      <details className="mt-3">
        <summary className="text-link">Hoe komt hij tot een observatie?</summary>
        <p className="subtitle mt-2">
          Een taalmodel dat lokaal op de GPU-server draait bekijkt je werk: kleur, textuur, onderwerp en compositie.
          Elke observatie laat het zien met je eigen werk of met beelden die het maakt met dezelfde prompt en seed.
          Het geeft geen oordeel: jij bepaalt wat klopt. Alleen jij ziet je gesprekken.
        </p>
      </details>
    </aside>
  )
}

function DeleteConversation({ id, onDeleted }) {
  const [confirming, setConfirming] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function remove() {
    setBusy(true)
    setError('')
    try {
      await deleteConversation(id)
      onDeleted()
    } catch (problem) {
      setError(problem.message)
      setBusy(false)
    }
  }

  if (!confirming) return <button type="button" className="text-link" onClick={() => setConfirming(true)}>Verwijder gesprek</button>
  return (
    <div className="conversation-delete">
      <p className="subtitle">Het gesprek en de beelden die erin gemaakt zijn verdwijnen definitief.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="flex flex-wrap gap-2">
        <button type="button" className="pill danger" disabled={busy} onClick={remove}>{busy ? 'Verwijderen…' : 'Verwijder gesprek'}</button>
        <button type="button" className="pill" disabled={busy} autoFocus onClick={() => setConfirming(false)}>Gesprek houden</button>
      </div>
    </div>
  )
}

export default function Sparring({ works, tasks, onTasksChange, convId, presetLoraId }) {
  const [conversations, setConversations] = useState(null)
  const [loras, setLoras] = useState(null)
  const [conv, setConv] = useState(null)
  const [loraChoice, setLoraChoice] = useState(presetLoraId ? String(presetLoraId) : null)
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const lock = useRef(false)
  const input = useRef(null)
  const log = useRef(null)
  const waitingFor = useRef(null)
  const current = conv?.id === convId ? conv : null
  const chatTasks = current ? tasks.filter((task) => task.kind === 'chat' && task.payload.conversation_id === current.id) : []
  const busyTask = chatTasks.find(isActive)
  const busy = sending || Boolean(busyTask)
  const failed = chatTasks.findLast((task) => task.status === 'error')
  const chosenId = current ? current.lora_id : loraChoice === null ? loras?.at(-1)?.id ?? null : loraChoice === '' ? null : Number(loraChoice)
  const lora = loras?.find((item) => item.id === chosenId) ?? null
  const messages = current?.messages ?? []
  const lastAnswer = messages.findLastIndex((m) => m.role === 'assistant' && m.content && !m.tool_calls)
  // Laatste vraag zonder antwoord en niets in de wachtrij: mislukt (ook als dat gebeurde terwijl je weg was).
  const unanswered = !busy && messages.at(-1)?.role === 'user'

  const refreshList = () => listConversations().then(setConversations).catch(() => setConversations([]))
  useEffect(() => {
    refreshList()
    listLoras().then(setLoras).catch(() => setLoras([]))
  }, [])

  useEffect(() => {
    setError('')
    if (!convId) { setConv(null); return }
    getConversation(convId).then(setConv).catch((problem) => setError(problem.message))
  }, [convId])

  // Het antwoord komt via de wachtrij: is de taak van dít gesprek klaar, dan het gesprek opnieuw laden.
  useEffect(() => {
    if (busyTask) { waitingFor.current = busyTask.id; return }
    const done = tasks.find((task) => task.id === waitingFor.current)
    waitingFor.current = null
    if (!done || done.payload.conversation_id !== convId) return
    if (done.status === 'done') cancelTask(done.id).catch(() => {})  // opruimen; een fout blijft staan voor "Probeer opnieuw"
    getConversation(convId).then(setConv).catch(() => {})
    refreshList()
  }, [busyTask?.id, convId, tasks])

  async function retry() {
    if (busy || lock.current) return
    lock.current = true
    setSending(true)
    setError('')
    try {
      if (failed) await cancelTask(failed.id).catch(() => {})
      await retryMessage(current.id)
      onTasksChange()
    } catch (problem) {
      setError(problem.message)
    } finally {
      lock.current = false
      setSending(false)
    }
  }

  useEffect(() => {
    if (log.current) log.current.scrollTop = log.current.scrollHeight
  }, [messages.length, busy])

  async function send(content) {
    const question = content.trim()
    if (!question || busy || lock.current) return
    lock.current = true
    setSending(true)
    setError('')
    try {
      const id = current?.id ?? (await createConversation(chosenId)).id
      await sendMessage(id, question)
      setText('')
      onTasksChange()
      if (id !== convId) window.location.hash = '/sparring/' + id
      else getConversation(id).then(setConv).catch(() => {})
      refreshList()
    } catch (problem) {
      setError(problem.message)
    } finally {
      lock.current = false
      setSending(false)
    }
  }

  function start(starter) {
    if (!starter.fill) return send(starter.text)
    setText(starter.text)
    input.current.focus()
  }

  return (
    <section>
      <PageHeading title="Sparringpartner" subtitle="Een spiegel voor je werk. Hij laat zien wat er steeds terugkomt en stelt er vragen over." />
      <div className="sparring-grid">
        <nav className="panel conversation-list" aria-label="Gesprekken">
          <a className="pill primary" href="#/sparring" aria-current={!convId ? 'page' : undefined}>✦ Nieuw gesprek</a>
          {conversations === null ? <p className="subtitle mt-3">Gesprekken laden…</p>
            : !conversations.length ? <p className="subtitle mt-3">Nog geen gesprekken. Je gesprekken blijven hier staan.</p> : (
            <ul>
              {conversations.map((item) => (
                <li key={item.id}>
                  <a href={'#/sparring/' + item.id} aria-current={item.id === convId ? 'page' : undefined}>
                    <strong>{item.title || 'Nieuw gesprek'}</strong>
                    <small>{dateFormat.format(new Date(item.updated_at))}</small>
                  </a>
                </li>
              ))}
            </ul>
          )}
        </nav>

        <section className="panel chat" aria-labelledby="chat-title">
          <header className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 id="chat-title">{current?.title || 'Nieuw gesprek'}</h2>
              <p className="subtitle">{lora ? 'Met je LoRA “' + lora.name + '”' : 'Zonder LoRA'} · alleen jij ziet dit gesprek</p>
            </div>
            {current && <DeleteConversation key={current.id} id={current.id} onDeleted={() => { window.location.hash = '/sparring'; refreshList() }} />}
          </header>

          {!current && !convId && (
            <div className="chat-start">
              <label className="form-fields">LoRA voor dit gesprek
                <select value={chosenId === null ? '' : String(chosenId)} onChange={(event) => setLoraChoice(event.target.value)} disabled={!loras}>
                  {loras?.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                  <option value="">Zonder LoRA (alleen je portfolio)</option>
                </select>
              </label>
              {loras && !loras.length && <p className="subtitle">Nog geen LoRA. <a className="text-link" href="#/portfolio">Train er een in je portfolio</a> om je stijl te kunnen uitvergroten.</p>}
              <p className="eyebrow mt-4">Begin met</p>
              <div className="flex flex-wrap gap-2 mt-2">
                {starters.map((starter) => (
                  <button key={starter.label} type="button" className="pill" disabled={busy || (starter.needsLora && !lora)}
                    title={starter.needsLora && !lora ? 'Kies eerst een LoRA' : undefined} onClick={() => start(starter)}>
                    {starter.label}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="chat-log" role="log" aria-label="Gesprek" tabIndex="0" ref={log}>
            {messages.map((message, index) => message.role === 'tool'
              ? <ToolResult key={index} message={message} />
              // Tekst naast een tool-aanroep is denken hardop; het echte antwoord komt erna.
              : message.content && !message.tool_calls && (
                <div className={'bubble ' + message.role} key={index}>
                  <span className="sr-only">{message.role === 'user' ? 'Jij' : 'Sparringpartner'} zegt </span>
                  {message.content}
                  {index === lastAnswer && index === messages.length - 1 && !busy && (
                    <button type="button" className="text-link reject" onClick={() => send('Dat herken ik niet in mijn werk.')}>
                      Dat herken ik niet
                    </button>
                  )}
                </div>
              ))}
            {busy && <p className="subtitle" aria-live="polite">{busyTask?.status === 'queued' ? 'In de wachtrij · plek ' + (busyTask.queue_position + 1) : 'Je sparringpartner kijkt naar je werk…'}</p>}
          </div>
          {unanswered && (
            <div className="error flex flex-wrap items-center justify-between gap-2" role="alert">
              <span>{failed?.error ?? 'Er kwam geen antwoord op je laatste vraag.'}</span>
              <button type="button" className="pill" onClick={retry}>Probeer opnieuw</button>
            </div>
          )}
          {error && <p className="error" role="alert">{error}</p>}
          <form className="chat-form" onSubmit={(event) => { event.preventDefault(); send(text) }}>
            <label className="sr-only" htmlFor="chat-message">Stel een vraag over je werk of breng een idee in</label>
            <input id="chat-message" ref={input} maxLength="2000" placeholder="Stel een vraag over je werk of breng een idee in…"
              value={text} readOnly={busy} onChange={(event) => setText(event.target.value)} />
            <button className="pill primary" aria-label="Verstuur" disabled={busy || !text.trim()}>↗</button>
          </form>
        </section>

        <Mirror lora={lora} works={works} />
      </div>
    </section>
  )
}
