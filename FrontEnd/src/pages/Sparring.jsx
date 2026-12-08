import { useEffect, useRef, useState } from 'react'
import { Disclosure, ImageViewer, isActive } from '../components.jsx'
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
  return <p>Gekozen uit je eigen portfolio, als bewijs bij wat je sparringpartner ziet.</p>
}

// Een tool-bericht: beelden naast elkaar, met uitleg hoe ze tot stand kwamen.
function ToolResult({ message }) {
  const [comparing, setComparing] = useState(false)
  const meta = message.meta ?? {}
  if (meta.tool === 'analyseer_portfolio') {
    return (
      <Disclosure className="tool-note" summary={'Bekeek ' + meta.werken.length + (meta.werken.length === 1 ? ' werk' : ' werken')}>
        <p>Op kleur, textuur, onderwerp en compositie. {meta.lora ? 'De werken waarop je LoRA “' + meta.lora + '” getraind is: ' : 'Je portfolio: '}{meta.werken.join(', ')}.</p>
      </Disclosure>
    )
  }
  return (
    <figure className="bubble rich evidence">
      <ul className="evidence-grid">
        {message.attachments.map((item) => (
          <li key={item.id}>
            <button type="button" title="Groot naast elkaar bekijken" onClick={() => setComparing(true)}>
              <img src={imageUrl(item.image)} alt={item.label} />
            </button>
            <span>{item.label}</span>
          </li>
        ))}
      </ul>
      <figcaption>
        <Disclosure summary="Hoe kwam dit tot stand?"><Explanation meta={meta} /></Disclosure>
      </figcaption>
      {comparing && <ImageViewer items={message.attachments} onClose={() => setComparing(false)} />}
    </figure>
  )
}

// Wat de student ziet: tekst zonder tool-aanroep, de analyse, en tool-berichten met beelden (een foute aanroep niet).
const shown = (message) => message.role === 'tool'
  ? message.meta?.tool === 'analyseer_portfolio' || message.attachments?.length > 0
  : Boolean(message.content) && !message.tool_calls

const side = (message) => message.role === 'user' ? 'user' : 'assistant'

// Eén rij in het gesprek. cont: zelfde afzender als de rij erboven, dus geen tweede avatar.
function Row({ from = 'assistant', cont, wide, children }) {
  return (
    <div className={'chat-row ' + from + (cont ? ' cont' : '') + (wide ? ' wide' : '')}>
      {from === 'assistant' && <span className="chat-avatar" aria-hidden="true">✳</span>}
      <div className="chat-row-body">{children}</div>
    </div>
  )
}

// Een paar thumbnails; past het niet, dan is het laatste vakje "+N".
function Thumbs({ works, max = 4 }) {
  if (!works.length) return null
  const more = works.length > max ? works.length - max + 1 : 0
  return (
    <span className="partner-thumbs">
      {works.slice(0, more ? max - 1 : max).map((work) => <img key={work.id} src={imageUrl(work.image)} alt="" />)}
      {more > 0 && <span className="thumbs-more">+{more}</span>}
    </span>
  )
}

function Partner({ name, detail, works, chosen, disabled, onChoose }) {
  return (
    <button type="button" className="partner" aria-pressed={chosen} disabled={disabled} onClick={onChoose}>
      <Thumbs works={works} />
      <strong>{name}</strong>
      <small>{detail}</small>
    </button>
  )
}

const lockIcon = (
  <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
    <path d="M4.75 7V5a3.25 3.25 0 0 1 6.5 0v2" fill="none" stroke="currentColor" strokeWidth="1.5" />
    <rect x="3" y="7" width="10" height="7.5" rx="1.5" fill="currentColor" />
  </svg>
)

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

export default function Sparring({ works, loading, tasks, onTasksChange, convId, presetLoraId }) {
  const [conversations, setConversations] = useState(null)
  const [loras, setLoras] = useState(null)
  const [conv, setConv] = useState(null)
  const [loraChoice, setLoraChoice] = useState(presetLoraId ? String(presetLoraId) : null)
  const [text, setText] = useState('')
  const [sending, setSending] = useState(false)
  const [pending, setPending] = useState('')  // je vraag staat er meteen, ook voordat de server hem terugstuurt
  const [error, setError] = useState('')
  const lock = useRef(false)
  const input = useRef(null)
  const log = useRef(null)
  const waitingFor = useRef(null)
  const following = useRef(true)  // alleen meescrollen als je al onderaan stond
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
  const ready = !loading && loras !== null  // anders ziet iemand met werk heel even "upload eerst je werk"
  const visible = messages.map((message, index) => ({ message, index })).filter(({ message }) => shown(message))
  const choices = starters.filter((starter) => (lora || !starter.needsLora) && (works.length || starter.fill))
  const trainedOn = (item) => {
    const ids = new Set(item?.dataset_id?.split(',') ?? [])
    return works.filter((work) => ids.has(work.id))
  }

  const refreshList = () => listConversations().then(setConversations).catch(() => setConversations([]))
  useEffect(() => {
    refreshList()
    listLoras().then(setLoras).catch(() => setLoras([]))
  }, [])

  useEffect(() => {
    setError('')
    following.current = true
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

  // De echte vraag staat in het gesprek: de tijdelijke bubbel mag weg.
  useEffect(() => { setPending('') }, [messages.length])
  useEffect(() => {
    if (log.current && following.current) log.current.scrollTop = log.current.scrollHeight
  }, [messages.length, busy, pending, ready])

  async function send(content) {
    const question = content.trim()
    if (!question || busy || lock.current) return
    lock.current = true
    following.current = true  // je eigen vraag wil je zien
    setSending(true)
    setPending(question)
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
      setPending('')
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
    <section className="sparring">
      <h1 className="sr-only">Sparringpartner</h1>
      <div className="sparring-grid">
        <nav className="conversation-list" aria-label="Gesprekken">
          <a className="pill" href="#/sparring" aria-current={!convId ? 'page' : undefined}><span aria-hidden="true">+</span> Nieuw gesprek</a>
          {conversations === null ? <p className="subtitle mt-3">Gesprekken laden…</p>
            : !conversations.length ? <p className="subtitle mt-3">Nog geen gesprekken.</p> : (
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

        <section className="chat" aria-labelledby="chat-title">
          <header className="chat-header">
            <span className="chat-avatar" aria-hidden="true">✳</span>
            <div className="min-w-0 flex-1">
              <h2 id="chat-title">{current?.title || 'Nieuw gesprek'}</h2>
              <p className="subtitle">{lora ? 'Met je LoRA “' + lora.name + '”' : loras ? 'Zonder LoRA' : ''}</p>
            </div>
            {current && <DeleteConversation key={current.id} id={current.id} onDeleted={() => { window.location.hash = '/sparring'; refreshList() }} />}
          </header>

          <div className="chat-log" role="log" aria-label="Gesprek" tabIndex="0" ref={log}
            onScroll={(event) => { const el = event.currentTarget; following.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40 }}>
            <p className="chat-notice">{lockIcon}<span>Ik draai op een eigen GPU-server. Je werk en je gesprekken gaan niet naar OpenAI, Google of een ander techbedrijf, en alleen jij kunt ze zien.</span></p>

            {/* Het welkomstbericht bestaat alleen in de browser: het gaat nooit naar de server of het taalmodel. */}
            {!convId && !ready && <Row><div className="bubble typing" role="status"><span className="dots" aria-hidden="true"><i /><i /><i /></span>Laden…</div></Row>}
            {!convId && ready && <>
              <Row>
                <div className="bubble">
                  Hoi! Ik ben je sparringpartner. Ik kijk naar kleur, textuur, onderwerp en compositie in je werk, en laat steeds zien waar ik iets op baseer. Ik geef geen oordeel: jij bepaalt wat klopt.
                </div>
              </Row>
              {!works.length && !loras.length ? (
                <Row cont>
                  <div className="bubble rich">
                    <p>Ik heb nog geen werk van je gezien. Upload eerst een paar werken, dan kan ik meekijken.</p>
                    <a className="pill mt-3" href="#/portfolio">Werk uploaden</a>
                  </div>
                </Row>
              ) : !loras.length ? (
                <Row cont>
                  <div className="bubble rich">
                    <p>Je hebt nog geen LoRA. Met een LoRA kan ik je stijl uitvergroten en beelden in jouw stijl maken. Train er een, of we praten meteen over je hele portfolio.</p>
                    <a className="pill mt-3" href="#/portfolio/loras">Train een LoRA</a>
                  </div>
                </Row>
              ) : (
                <Row cont wide>
                  <div className="bubble rich">
                    <p>Met welke sparringpartner wil je praten? Elke LoRA kent alleen de werken waarop hij getraind is.</p>
                    <div className="partner-grid" role="group" aria-label="Kies je sparringpartner">
                      {loras.map((item) => (
                        <Partner key={item.id} name={item.name} detail={item.work_count + ' werken'} works={trainedOn(item)}
                          chosen={chosenId === item.id} disabled={busy} onChoose={() => setLoraChoice(String(item.id))} />
                      ))}
                      <Partner name="Zonder LoRA" detail="Je hele portfolio" works={works}
                        chosen={chosenId === null} disabled={busy} onChoose={() => setLoraChoice('')} />
                    </div>
                  </div>
                </Row>
              )}
              {choices.length > 0 && (
                <Row cont>
                  <div className="bubble rich">
                    <p>{works.length ? 'Waar beginnen we mee?' : 'Of vertel me alvast over een idee.'}</p>
                    <div className="starter-chips">
                      {/* Zonder LoRA valt er niets uit te vergroten: die starters dan weglaten in plaats van een grijze knop met tooltip */}
                      {choices.map((starter) => (
                        <button key={starter.label} type="button" className="pill" disabled={busy} onClick={() => start(starter)}>
                          {starter.label}
                        </button>
                      ))}
                    </div>
                  </div>
                </Row>
              )}
            </>}
            {current && (
              <Row>
                <div className="bubble rich">
                  {lora ? <>
                    {/* Werken kunnen na de training uit het portfolio verwijderd zijn; de LoRA blijft dan bestaan. */}
                    <p>Je praat met je LoRA “{lora.name}”, getraind op {lora.work_count} werken{trainedOn(lora).length ? ':' : '. Die staan niet meer in je portfolio.'}</p>
                    <Thumbs works={trainedOn(lora)} max={8} />
                  </> : <p>Je praat zonder LoRA. Ik kijk naar je hele portfolio.</p>}
                </div>
              </Row>
            )}

            {visible.map(({ message, index }, n) => {
              const from = side(message)
              const above = n ? side(visible[n - 1].message) : 'assistant'
              return (
                <Row key={index} from={from} cont={above === from} wide={message.role === 'tool'}>
                  {message.role === 'tool' ? <ToolResult message={message} /> : (
                    <div className="bubble">
                      <span className="sr-only">{from === 'user' ? 'Jij' : 'Sparringpartner'} zegt </span>
                      {message.content}
                    </div>
                  )}
                  {index === lastAnswer && index === messages.length - 1 && !busy && (
                    <button type="button" className="text-link reject" onClick={() => send('Dat herken ik niet in mijn werk.')}>
                      Dat herken ik niet
                    </button>
                  )}
                </Row>
              )
            })}
            {pending && !(messages.at(-1)?.role === 'user' && messages.at(-1).content === pending) && <Row from="user" cont={visible.at(-1)?.message.role === 'user'}><div className="bubble">{pending}</div></Row>}
            {busy && (
              <Row>
                <div className="bubble typing" aria-live="polite">
                  <span className="dots" aria-hidden="true"><i /><i /><i /></span>
                  {busyTask?.status === 'queued' ? 'In de wachtrij · plek ' + (busyTask.queue_position + 1) : 'Ik kijk naar je werk…'}
                </div>
              </Row>
            )}
          </div>

          <div className="chat-compose">
            {unanswered && (
              <div className="error flex flex-wrap items-center justify-between gap-2" role="alert">
                <span>{failed?.error ?? 'Er kwam geen antwoord op je laatste vraag.'}</span>
                <button type="button" className="pill" onClick={retry}>Probeer opnieuw</button>
              </div>
            )}
            {error && <p className="error" role="alert">{error}</p>}
            <form className="chat-form" onSubmit={(event) => { event.preventDefault(); send(text) }}>
              <label className="sr-only" htmlFor="chat-message">Stel een vraag over je werk of breng een idee in</label>
              <textarea id="chat-message" ref={input} rows="1" maxLength="2000" placeholder="Stel een vraag over je werk of breng een idee in…"
                value={text} readOnly={busy} onChange={(event) => setText(event.target.value)}
                onKeyDown={(event) => {
                  // Enter verstuurt, Shift+Enter is een nieuwe regel. isComposing: niet versturen midden in een IME-teken.
                  if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); send(text) }
                }} />
              <button className="pill primary" aria-label="Verstuur" disabled={busy || !text.trim()}>↗</button>
            </form>
          </div>
        </section>
      </div>
    </section>
  )
}
