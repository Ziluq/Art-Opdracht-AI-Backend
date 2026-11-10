import { useEffect, useRef, useState } from 'react'
import { PageHeading, WorkCard, isActive } from '../components.jsx'
import { discussWork } from '../services/atelier.js'
import { deleteGeneration, generate, listGenerations, listLoras } from '../services/ai.js'
import { addWork } from '../services/portfolio.js'

function GenerationMeta({ generation }) {
  return (
    <dl className="generation-meta">
      <dt>Prompt</dt><dd>{generation.prompt}</dd>
      <dt>LoRA</dt><dd>{generation.lora_name} · versie {generation.lora_sha256.slice(0, 8)}</dd>
      <dt>Seed</dt><dd>{generation.seed}</dd>
      <dt>Basismodel</dt><dd>{generation.base_model}</dd>
    </dl>
  )
}

function Studio({ loraId, trainings, onSaveWork }) {
  const [loras, setLoras] = useState(null)
  const [chosen, setChosen] = useState(loraId ? String(loraId) : '')
  const [prompt, setPrompt] = useState('')
  const [seed, setSeed] = useState('')
  const [history, setHistory] = useState([])
  const [current, setCurrent] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState({})
  const lock = useRef(false)
  const training = trainings.some(isActive)

  useEffect(() => {
    listLoras().then((list) => {
      setLoras(list)
      setChosen((value) => list.some((lora) => String(lora.id) === value) ? value : String(list.at(-1)?.id ?? ''))
    }).catch(() => setError('Je LoRA’s konden niet worden geladen. Ververs de pagina om het opnieuw te proberen.'))
    listGenerations().then((list) => {
      setHistory(list)
      setCurrent((value) => value ?? list[0] ?? null)
    }).catch(() => {})
  }, [])

  async function submit(event) {
    event.preventDefault()
    const text = prompt.trim()
    if (!chosen || !text || lock.current) return
    lock.current = true
    setBusy(true)
    setError('')
    try {
      const result = await generate({ loraId: Number(chosen), prompt: text, seed: seed === '' ? null : Number(seed) })
      setHistory((list) => [result, ...list])
      setCurrent(result)
    } catch (problem) {
      setError(problem.message)
    } finally {
      lock.current = false
      setBusy(false)
    }
  }

  async function save(generation) {
    setSaved((value) => ({ ...value, [generation.id]: 'saving' }))
    try {
      const version = generation.lora_sha256.slice(0, 8)
      const work = await addWork({
        image: generation.image,
        title: generation.prompt.slice(0, 80),
        medium: ('AI · ' + generation.lora_name).slice(0, 48),
        description: [
          'Prompt: ' + generation.prompt,
          'LoRA: ' + generation.lora_name + ' (versie ' + version + ')',
          'Seed: ' + generation.seed,
          'Basismodel: ' + generation.base_model,
        ].join('\n'),
        tags: ['AI'],
      })
      onSaveWork(work)
      setSaved((value) => ({ ...value, [generation.id]: work.id }))
    } catch (problem) {
      setSaved((value) => ({ ...value, [generation.id]: undefined }))
      setError(problem.message)
    }
  }

  async function remove(generation) {
    setError('')
    try {
      await deleteGeneration(generation.id)
      const rest = history.filter((item) => item.id !== generation.id)
      setHistory(rest)
      setCurrent(rest[0] ?? null)
    } catch (problem) {
      setError(problem.message)
    }
  }

  if (loras && !loras.length) {
    return (
      <div className="generation-placeholder mt-5">
        <span aria-hidden="true">✦</span>
        <h3>Train eerst een LoRA</h3>
        <p className="subtitle">Kies werk uit je portfolio. Daarna maak je er hier nieuw werk mee.</p>
        <a className="pill primary" href="#/loras">Naar Mijn LoRA’s</a>
      </div>
    )
  }

  const state = saved[current?.id]
  return (
    <>
      <form className="form-fields studio-form" onSubmit={submit}>
        <label>LoRA
          <select value={chosen} onChange={(event) => setChosen(event.target.value)} disabled={!loras}>
            {!loras && <option>LoRA’s laden…</option>}
            {loras?.map((lora) => <option key={lora.id} value={lora.id}>{lora.name}</option>)}
          </select>
        </label>
        <label>Wat wil je maken?
          <textarea rows="3" maxLength="500" value={prompt} placeholder="Bijvoorbeeld: een vuurtoren bij storm"
            onChange={(event) => setPrompt(event.target.value)} />
        </label>
        <label>Seed
          <input type="number" min="0" max="2147483647" step="1" value={seed} onChange={(event) => setSeed(event.target.value)} />
          <small>Optioneel. Met dezelfde seed en prompt krijg je hetzelfde beeld.</small>
        </label>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span className="subtitle">
            {busy ? 'De eerste keer kan dit enkele minuten duren.' : training ? 'Er loopt een training. Daarna kun je weer beelden maken.' : ''}
          </span>
          <button className="pill primary" disabled={busy || !chosen || !prompt.trim()}>{busy ? 'Bezig…' : '✦ Genereer'}</button>
        </div>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {current ? (
        <figure className="generation-result" aria-live="polite">
          <img src={current.image} alt={current.prompt} />
          <figcaption>
            <GenerationMeta generation={current} />
            <div className="flex flex-wrap items-center gap-3 mt-3">
              {state && state !== 'saving'
                ? <a className="pill" href={'#/werk/' + state}>✓ Staat in je portfolio</a>
                : <button type="button" className="pill primary" disabled={state === 'saving'} onClick={() => save(current)}>
                  {state === 'saving' ? 'Opslaan…' : 'Zet in portfolio'}
                </button>}
              <a className="text-link" href={current.image} download={'artlab-' + current.seed + '.png'}>↓ Download PNG</a>
              <button type="button" className="text-link" onClick={() => remove(current)}>Verwijder</button>
            </div>
          </figcaption>
        </figure>
      ) : (
        <div className="generation-placeholder">
          <span aria-hidden="true">✦</span>
          <h3>Jouw volgende experiment begint hier</h3>
          <p className="subtitle">Kies een LoRA en beschrijf wat je wilt maken.</p>
        </div>
      )}
      {history.length > 1 && (
        <section className="mt-5" aria-labelledby="history">
          <h3 id="history">Eerder gemaakt</h3>
          <ul className="history-grid">
            {history.map((item) => (
              <li key={item.id}>
                <button type="button" aria-pressed={item.id === current?.id} onClick={() => setCurrent(item)}>
                  <img src={item.image} alt={item.prompt} />
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}

const exampleConversation = [
  { role: 'assistant', text: 'Hoi! Ik zie dat je veel werkt met organische vormen en zachte kleuren. Wat wil je vandaag onderzoeken?' },
  { role: 'user', text: 'Hoe kan ik meer contrast toevoegen zonder mijn stijl te verliezen?' },
  { role: 'assistant', text: 'Probeer één opvallende kleur als accent te gebruiken. Combineer die met de rustige vormen uit je eerdere werken.' },
]

export default function Atelier({ works, selected, challenge, loraId, trainings, onSaveWork }) {
  const [referenceIds, setReferenceIds] = useState(() => selected ? [selected.id] : [])
  const [messages, setMessages] = useState(() => selected || challenge ? [{
    role: 'assistant',
    text: selected
      ? '“' + selected.title + '” ligt op je inspiratiebord. Welke creatieve keuze wil je samen onderzoeken?'
      : 'Kies twee materialen die je zelden samen gebruikt. Welke combinatie wil je als eerste uitproberen?',
  }] : exampleConversation)
  const [message, setMessage] = useState('')
  const [chatBusy, setChatBusy] = useState(false)
  const [chatError, setChatError] = useState('')
  const log = useRef(null)
  const chatLock = useRef(false)
  const references = referenceIds.map((id) => works.find((work) => work.id === id)).filter(Boolean)

  useEffect(() => {
    log.current.scrollTop = log.current.scrollHeight
  }, [messages, chatBusy])

  async function send(event) {
    event.preventDefault()
    const question = message.trim()
    if (!question || chatLock.current) return
    chatLock.current = true
    setChatBusy(true)
    setChatError('')
    try {
      const reply = await discussWork({ message: question, references })
      setMessages((previous) => [...previous, { role: 'user', text: question }, { role: 'assistant', text: reply }])
      setMessage('')
    } catch {
      setChatError('Het antwoord kon niet worden opgehaald. Probeer het opnieuw.')
    } finally {
      chatLock.current = false
      setChatBusy(false)
    }
  }

  return (
    <section>
      <PageHeading title="Maak ruimte voor ideeën ✦" subtitle="Maak nieuw werk met je eigen LoRA en bespreek je keuzes met lokale AI." />
      <div className="atelier-grid">
        <section className="panel studio" aria-labelledby="board">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 id="board">Jouw inspiratiebord</h2>
              <p className="subtitle">Geselecteerd uit je portfolio</p>
            </div>
            <details className="reference-picker">
              <summary className="text-link">Kies referentiewerk</summary>
              <fieldset>
                <legend>Maximaal twee werken</legend>
                {works.map((work) => {
                  const checked = referenceIds.includes(work.id)
                  return <label key={work.id}>
                    <input type="checkbox" checked={checked} disabled={!checked && referenceIds.length >= 2}
                      onChange={(event) => {
                        const include = event.target.checked
                        setReferenceIds((ids) => include ? [...ids, work.id] : ids.filter((id) => id !== work.id))
                      }} />
                    {work.title}
                  </label>
                })}
              </fieldset>
            </details>
          </div>
          {challenge && <p className="challenge-note">Uitdaging · Denk buiten de vorm. Combineer twee onverwachte materialen.</p>}
          {references.length ? <div className="reference-grid">
            {references.map((work) => <WorkCard key={work.id} work={work} reference />)}
          </div> : <p className="empty-state">Kies een werk uit je portfolio om te beginnen.</p>}
          <Studio loraId={loraId} trainings={trainings} onSaveWork={onSaveWork} />
        </section>
        <section className="panel chat" aria-labelledby="chat-title">
          <header>
            <h2 id="chat-title">✦ Creatieve sparringpartner</h2>
            <p className="subtitle">Demomodus · Voorbeeldreacties</p>
          </header>
          <div className="chat-log" role="log" aria-label="Gesprek" tabIndex="0" ref={log}>
            {messages.map((entry, index) => (
              <div className={'bubble ' + entry.role} key={index}>
                <span className="sr-only">{entry.role === 'user' ? 'Jij' : 'Demo-assistent'} zegt </span>
                {entry.text}
              </div>
            ))}
            {chatBusy && <p className="subtitle">Demo-assistent denkt na…</p>}
          </div>
          {chatError && <p className="error" role="alert">{chatError}</p>}
          <form className="chat-form" onSubmit={send}>
            <label className="sr-only" htmlFor="chat-message">Stel een vraag over je werk</label>
            <input id="chat-message" maxLength="500" placeholder="Stel een vraag over je werk…" value={message} readOnly={chatBusy}
              onChange={(event) => setMessage(event.target.value)} />
            <button className="pill primary" aria-label="Verstuur vraag" disabled={chatBusy || !message.trim()}>↗</button>
          </form>
        </section>
      </div>
    </section>
  )
}
