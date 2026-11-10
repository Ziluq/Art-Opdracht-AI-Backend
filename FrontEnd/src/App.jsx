import { useEffect, useRef, useState } from 'react'
import { PageHeading } from './components.jsx'
import { listWorks } from './services/portfolio.js'
import Portfolio from './pages/Portfolio.jsx'
import WorkDetail from './pages/WorkDetail.jsx'
import Inspiration from './pages/Inspiration.jsx'
import Atelier from './pages/Atelier.jsx'

const navigation = [
  ['overzicht', 'Overzicht'],
  ['portfolio', 'Mijn portfolio'],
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
        <a className="panel overview-card" href="#/atelier"><span aria-hidden="true">✦</span><h2>AI Atelier</h2><p className="subtitle">Bespreek je werk en probeer een nieuwe richting.</p></a>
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
        <p className="subtitle">Je kunstwerken staan in je portfolio. Bewaarde inspiratie blijft in dit browserprofiel. Het AI Atelier geeft voorbeeldreacties en maakt een beeld met kleuren uit je gekozen werk.</p>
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
    case 'atelier':
      content = loading && id && id !== 'uitdaging' && !work
        ? <h1>Referentiewerk laden…</h1>
        : <Atelier key={route} works={works} selected={work} challenge={id === 'uitdaging'} />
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
      </header>
      <main id="main" className={page === 'portfolio' ? 'main-portfolio' : 'main-content'} tabIndex="-1" ref={main}>
        {page !== 'portfolio' && <p className="eyebrow breadcrumb">ArtLab&nbsp; / &nbsp;{pageNames[page] ?? 'Werkruimte'}</p>}
        {storageError && <p className="error" role="alert">Je portfolio kon niet worden geladen. Ververs de pagina om het opnieuw te proberen.</p>}
        {content}
      </main>
    </div>
  )
}
