import { useEffect, useRef, useState } from 'react'
import { PageHeading, WorkCard } from '../components.jsx'
import { discussWork, generateArtwork } from '../services/atelier.js'

const exampleConversation = [
  { role: 'assistant', text: 'Hoi! Ik zie dat je veel werkt met organische vormen en zachte kleuren. Wat wil je vandaag onderzoeken?' },
  { role: 'user', text: 'Hoe kan ik meer contrast toevoegen zonder mijn stijl te verliezen?' },
  { role: 'assistant', text: 'Probeer één opvallende kleur als accent te gebruiken. Combineer die met de rustige vormen uit je eerdere werken.' },
]

export default function Atelier({ works, selected, challenge }) {
  const [referenceIds, setReferenceIds] = useState(() => selected ? [selected.id] : ['vormstudie', 'tussenruimte'])
  const [messages, setMessages] = useState(() => selected || challenge ? [{
    role: 'assistant',
    text: selected
      ? '“' + selected.title + '” ligt op je inspiratiebord. Welke creatieve keuze wil je samen onderzoeken?'
      : 'Kies twee materialen die je zelden samen gebruikt. Welke combinatie wil je als eerste uitproberen?',
  }] : exampleConversation)
  const [message, setMessage] = useState('')
  const [chatBusy, setChatBusy] = useState(false)
  const [chatError, setChatError] = useState('')
  const [result, setResult] = useState(null)
  const [variation, setVariation] = useState(0)
  const [generating, setGenerating] = useState(false)
  const [generationError, setGenerationError] = useState('')
  const log = useRef(null)
  const chatLock = useRef(false)
  const generationLock = useRef(false)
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

  async function generate() {
    if (!references.length || generationLock.current) return
    generationLock.current = true
    setGenerating(true)
    setGenerationError('')
    try {
      const next = await generateArtwork({ references, variation })
      setResult({ ...next, sources: references.map((work) => work.title) })
      setVariation((previous) => previous + 1)
    } catch {
      setGenerationError('Het resultaat kon niet worden gemaakt. Probeer een ander referentiewerk.')
    } finally {
      generationLock.current = false
      setGenerating(false)
    }
  }

  return (
    <section>
      <PageHeading title="Maak ruimte voor ideeën ✦" subtitle="Bespreek je werk met lokale AI en ontdek nieuwe creatieve richtingen." />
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
          {result ? (
            <figure className="generation-result" aria-live="polite">
              <img src={result.image} alt={'Abstracte compositie in kleuren uit ' + result.sources.join(' en ')} />
              <figcaption className="flex flex-wrap items-center justify-between gap-3">
                <div><h3>{result.title} · demoresultaat</h3><p className="subtitle">Gebaseerd op {result.sources.join(' en ')}</p></div>
                <a className="text-link" href={result.image} download={result.title.toLowerCase().replace(' ', '-') + '.png'}>↓ Download PNG</a>
              </figcaption>
            </figure>
          ) : (
            <div className="generation-placeholder">
              <span aria-hidden="true">✦</span>
              <h3>Jouw volgende experiment begint hier</h3>
              <p className="subtitle">Genereer een nieuw concept geïnspireerd op je portfolio.</p>
            </div>
          )}
          {generationError && <p className="error" role="alert">{generationError}</p>}
          <div className="generation-actions flex flex-wrap items-center justify-between gap-3">
            <span className="eyebrow">Lokale demo</span>
            <button className="pill primary" onClick={generate} disabled={generating || !references.length}>
              {generating ? 'Bezig…' : result ? '✦ Genereer een variant' : '✦ Genereer kunstwerk'}
            </button>
          </div>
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
