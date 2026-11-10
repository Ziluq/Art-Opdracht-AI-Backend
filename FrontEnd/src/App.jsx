import { useCallback, useEffect, useRef, useState } from 'react'
import { PageHeading, TrainingStatus, isActive } from './components.jsx'
import { listWorks } from './services/portfolio.js'
import { listTrainings } from './services/ai.js'
import Portfolio from './pages/Portfolio.jsx'
import WorkDetail from './pages/WorkDetail.jsx'
import Inspiration from './pages/Inspiration.jsx'
import Atelier from './pages/Atelier.jsx'
import Loras from './pages/Loras.jsx'

const navigation = [
  ['overzicht', 'Overzicht'],
  ['portfolio', 'Mijn portfolio'],
  ['loras', 'Mijn LoRA’s'],
  ['atelier', 'AI Atelier'],
  ['inspiratie', 'Inspiratie'],
  ['instellingen', 'Instellingen'],
]
const pageNames = Object.fromEntries(navigation)
pageNames.werk = 'Werkdetail'

function getRoute() {
  return window.location.hash.slice(1) || '/portfolio'
}

function Overview({ count }) {
  return (
    <section>
      <PageHeading title="Welkom in ArtLab." subtitle="Jouw creatieve werkruimte bij Fontys Kunst & Design." />
      <div className="overview-grid">
        <a className="panel overview-card" href="#/portfolio"><span aria-hidden="true">▦</span><h2>Mijn portfolio</h2><p className="subtitle">{count} kunstwerken in jouw werkruimte</p></a>
        <a className="panel overview-card" href="#/atelier"><span aria-hidden="true">✦</span><h2>AI Atelier</h2><p className="subtitle">Maak nieuw werk met een LoRA die je hebt getraind.</p></a>
        <a className="panel overview-card" href="#/inspiratie"><span aria-hidden="true">◇</span><h2>Inspiratie</h2><p className="subtitle">Ontdek ideeën voor je volgende experiment.</p></a>
      </div>
    </section>
  )
}

function Settings() {
  return (
    <section>
      <PageHeading title="Instellingen" subtitle="De werkruimte van Student Fontys." />
      <article className="panel overview-card">
        <h2>Demomodus</h2>
        <p className="subtitle">Je kunstwerken, LoRA’s en gemaakte beelden worden bewaard. Bewaarde inspiratie blijft in dit browserprofiel. De sparringpartner in het AI Atelier geeft nog voorbeeldreacties.</p>
      </article>
    </section>
  )
}

export default function App() {
  const [route, setRoute] = useState(getRoute)
  const [customWorks, setCustomWorks] = useState([])
  const [loading, setLoading] = useState(true)
  const [storageError, setStorageError] = useState(false)
  const main = useRef(null)
  const previousRoute = useRef(route)
  const [, page, id] = route.split('/')
  const works = customWorks
  const work = works.find((item) => item.id === id)
  const active = page === 'werk' ? 'portfolio' : page
  const [trainings, setTrainings] = useState([])
  const [finished, setFinished] = useState(() => new Set())
  const seenActive = useRef(new Set())
  const anyActive = trainings.some(isActive)

  const refreshTrainings = useCallback(() => listTrainings().then((list) => {
    // Alleen trainingen die je in deze sessie hebt zien lopen, melden we als klaar of mislukt.
    const done = list.filter((training) => !isActive(training) && seenActive.current.has(training.id))
    list.filter(isActive).forEach((training) => seenActive.current.add(training.id))
    done.forEach((training) => seenActive.current.delete(training.id))
    if (done.length) setFinished((current) => new Set([...current, ...done.map((training) => training.id)]))
    setTrainings(list)
  }).catch(() => {}), [])

  useEffect(() => { refreshTrainings() }, [refreshTrainings])
  useEffect(() => {
    if (!anyActive) return
    const timer = setInterval(refreshTrainings, 5000)
    return () => clearInterval(timer)
  }, [anyActive, refreshTrainings])

  function dismiss(id) {
    setFinished((current) => new Set([...current].filter((item) => item !== id)))
  }

  useEffect(() => {
    const update = () => setRoute(getRoute())
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])

  useEffect(() => {
    let mounted = true
    listWorks().then((stored) => {
      if (!mounted) return
      stored.sort((a, b) => new Date(b.date) - new Date(a.date))
      setCustomWorks((current) => {
        const knownIds = new Set(current.map((work) => work.id))
        return [...current, ...stored.filter((work) => !knownIds.has(work.id))]
      })
    }).catch(() => {
      if (mounted) setStorageError(true)
    }).finally(() => {
      if (mounted) setLoading(false)
    })
    return () => { mounted = false }
  }, [])

  useEffect(() => {
    document.title = 'ArtLab · ' + (pageNames[page] ?? 'Fontys Kunst & Design')
    if (previousRoute.current !== route) {
      main.current.focus({ preventScroll: true })
      window.scrollTo(0, 0)
      previousRoute.current = route
    }
  }, [page, route])

  function onAdd(work) {
    setCustomWorks((current) => [work, ...current.filter((item) => item.id !== work.id)])
    setStorageError(false)
    window.location.hash = '/werk/' + work.id
  }

  function onSaveWork(work) {
    setCustomWorks((current) => [work, ...current.filter((item) => item.id !== work.id)])
  }

  function onDelete(id) {
    setCustomWorks((current) => current.filter((item) => item.id !== id))
    window.location.hash = '/portfolio'
  }

  let content
  switch (page) {
    case 'overzicht': content = <Overview count={works.length} />; break
    case 'portfolio': content = <Portfolio works={works} onAdd={onAdd} />; break
    case 'werk': content = <WorkDetail work={work} loading={loading} onDelete={onDelete} />; break
    case 'inspiratie': content = <Inspiration />; break
    case 'loras': content = <Loras works={works} loading={loading} trainings={trainings} onTrainingsChange={refreshTrainings} />; break
    case 'atelier':
      content = loading && id && id !== 'uitdaging' && id !== 'lora' && !work
        ? <h1>Referentiewerk laden…</h1>
        : <Atelier key={route} works={works} selected={work} challenge={id === 'uitdaging'}
            loraId={id === 'lora' ? Number(route.split('/')[3]) : undefined} trainings={trainings} onSaveWork={onSaveWork} />
      break
    case 'instellingen': content = <Settings />; break
    default: content = <PageHeading title="Pagina niet gevonden" subtitle="Ga verder in je werkruimte."><a className="pill primary" href="#/portfolio">Terug naar portfolio</a></PageHeading>
  }

  return (
    <div className="app-shell">
      <button className="skip-link" onClick={() => main.current.focus()}>Ga naar de inhoud</button>
      <header className="site-header">
        <div className="header-inner">
          <a className="brand" href="#/portfolio"><span aria-hidden="true">✳</span> ArtLab</a>
          <nav aria-label="Hoofdnavigatie">
            {navigation.map(([key, label]) => (
              <a key={key} href={'#/' + key} aria-current={active === key ? (page === 'werk' ? 'location' : 'page') : undefined}>
                {label}
              </a>
            ))}
          </nav>
          <div className="profile">
            <span className="profile-dot" aria-hidden="true" />
            <div><strong>Student Fontys</strong><small>Kunst &amp; Design</small></div>
          </div>
        </div>
        <TrainingStatus trainings={trainings} finished={finished} onDismiss={dismiss} />
      </header>
      <main id="main" className={page === 'portfolio' ? 'main-portfolio' : 'main-content'} tabIndex="-1" ref={main}>
        {page !== 'portfolio' && <p className="eyebrow breadcrumb">ArtLab&nbsp; / &nbsp;{pageNames[page] ?? 'Werkruimte'}</p>}
        {storageError && <p className="error" role="alert">Je portfolio kon niet worden geladen. Ververs de pagina om het opnieuw te proberen.</p>}
        {content}
      </main>
    </div>
  )
}
