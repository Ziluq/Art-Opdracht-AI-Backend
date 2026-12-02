import { useEffect, useState } from 'react'
import { isActive } from '../components.jsx'
import { imageUrl } from '../services/auth.js'
import { listConversations, listLoras } from '../services/ai.js'

const dateFormat = new Intl.DateTimeFormat('nl-NL', { day: 'numeric', month: 'short' })
const count = (n, one, many) => n + ' ' + (n === 1 ? one : many)

// Eén kaart per onderdeel: wat je hebt, en één knop om verder te gaan.
function Card({ title, value, href, action, children }) {
  return (
    <article className="panel overview-card home-card">
      <h2>{title}</h2>
      <p className="home-count tabular">{value}</p>
      {children}
      <a className="pill" href={href}>{action}</a>
    </article>
  )
}

export default function Home({ works, loading, tasks }) {
  const [loras, setLoras] = useState(null)
  const [conversations, setConversations] = useState(null)
  const trainings = tasks.filter((task) => task.kind === 'train')
  const running = trainings.filter(isActive).length
  const trained = trainings.length - running

  useEffect(() => { listLoras().then(setLoras).catch(() => setLoras(false)) }, [trained])  // training klaar = nieuwe LoRA
  useEffect(() => { listConversations().then(setConversations).catch(() => setConversations(false)) }, [])
  const latest = conversations?.[0]  // de backend sorteert op laatst gewijzigd

  return (
    <section>
      <header className="portfolio-hero">
        <div className="hero-inner">
          <div className="hero-copy">
            <p className="eyebrow">Fontys · Kunst &amp; Design</p>
            <h1>Jouw werk.<br />Jouw wereld.</h1>
            <p className="subtitle">Upload je werk, train er een LoRA op en ontdek met je sparringpartner wat er steeds terugkomt.</p>
            <a className="hero-button" href="#/portfolio">
              {works.length ? 'Naar je portfolio' : 'Werk toevoegen'} <span aria-hidden="true">↗</span>
            </a>
          </div>
          <img className="hero-art" src={import.meta.env.BASE_URL + 'studio.svg'} alt="" />
        </div>
      </header>
      <div className="home-grid">
        <Card title="Portfolio" value={loading ? 'Laden…' : count(works.length, 'werk', 'werken')}
          href="#/portfolio" action={works.length ? 'Bekijk portfolio' : 'Werk toevoegen'}>
          {works.length > 0 && (
            <ul className="home-thumbs">
              {works.slice(0, 4).map((work) => <li key={work.id}><img src={imageUrl(work.image)} alt={work.title} /></li>)}
            </ul>
          )}
        </Card>
        <Card title="LoRA’s" value={loras === null ? 'Laden…' : loras === false ? 'Niet geladen' : count(loras.length, 'LoRA', 'LoRA’s')}
          href="#/portfolio/loras" action={loras?.length ? 'Bekijk LoRA’s' : 'Train een LoRA'}>
          {running > 0 && <p className="subtitle tabular">{count(running, 'training', 'trainingen')} bezig</p>}
          {loras?.length > 0 && <ul className="home-list">{loras.slice(0, 3).map((lora) => <li key={lora.id}>{lora.name}</li>)}</ul>}
        </Card>
        <Card title="Sparringpartner"
          value={conversations === null ? 'Laden…' : conversations === false ? 'Niet geladen' : count(conversations.length, 'gesprek', 'gesprekken')}
          href={latest ? '#/sparring/' + latest.id : '#/sparring'} action={latest ? 'Verder praten' : 'Start een gesprek'}>
          {latest && (
            <p className="home-list">
              <strong>{latest.title || 'Nieuw gesprek'}</strong> <span className="tabular">{dateFormat.format(new Date(latest.updated_at))}</span>
            </p>
          )}
        </Card>
      </div>
    </section>
  )
}
