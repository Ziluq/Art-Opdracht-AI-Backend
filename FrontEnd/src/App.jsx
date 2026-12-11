import { useCallback, useEffect, useRef, useState } from 'react'
import { PageHeading, TaskStatus, isActive } from './components.jsx'
import { listWorks } from './services/portfolio.js'
import { listTasks } from './services/ai.js'
import Home from './pages/Home.jsx'
import Portfolio from './pages/Portfolio.jsx'
import Sparring from './pages/Sparring.jsx'
import Uitleg from './pages/Uitleg.jsx'
import Login from './pages/Login.jsx'
import Settings from './pages/Settings.jsx'
import { getToken, me } from './services/auth.js'

const navigation = [
  ['home', 'Home'],
  ['portfolio', 'Mijn portfolio'],
  ['sparring', 'Sparringpartner'],
  ['uitleg', 'Hoe het werkt'],
  ['instellingen', 'Instellingen'],
]
const pageNames = Object.fromEntries(navigation)

function getRoute() {
  return window.location.hash.slice(1) || '/home'
}

export default function App() {
  const [token, setToken] = useState(getToken)
  const [account, setAccount] = useState(null)

  useEffect(() => {
    // Bij een verlopen token logt request() zelf uit (401).
    if (token) me().then(setAccount).catch(() => {})
  }, [token])

  if (!token) return <Login onLogin={() => setToken(getToken())} />
  if (!account) return <main className="login" aria-busy="true"><p className="subtitle">Werkruimte laden…</p></main>
  return <Workspace account={account} />
}

function Workspace({ account }) {
  const [route, setRoute] = useState(getRoute)
  const [customWorks, setCustomWorks] = useState([])
  const [loading, setLoading] = useState(true)
  const [storageError, setStorageError] = useState(false)
  const main = useRef(null)
  const previousRoute = useRef(route)
  const [, page] = route.split('/')
  const works = customWorks
  const active = page
  // De wachtrij voor de GPU: trainingen en vragen aan de sparringpartner. Eén bron voor de statusbalk en alle pagina's.
  const [tasks, setTasks] = useState([])
  const [finished, setFinished] = useState(() => new Set())
  const seenActive = useRef(new Set())
  const anyActive = tasks.some(isActive)

  const refreshTasks = useCallback(() => listTasks().then((list) => {
    // Alleen taken die je in deze sessie hebt zien lopen, melden we als klaar of mislukt.
    const done = list.filter((task) => !isActive(task) && seenActive.current.has(task.id))
    list.filter(isActive).forEach((task) => seenActive.current.add(task.id))
    done.forEach((task) => seenActive.current.delete(task.id))
    if (done.length) setFinished((current) => new Set([...current, ...done.map((task) => task.id)]))
    setTasks(list)
  }).catch(() => {}), [])

  useEffect(() => { refreshTasks() }, [refreshTasks])
  useEffect(() => {
    if (!anyActive) return
    const timer = setInterval(refreshTasks, 3000)
    return () => clearInterval(timer)
  }, [anyActive, refreshTasks])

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
      // #/portfolio/loras springt naar de LoRA's onder het portfolio
      const target = route === '/portfolio/loras' && document.getElementById('loras')
      if (target) target.scrollIntoView()
      else window.scrollTo(0, 0)
      previousRoute.current = route
    }
  }, [page, route])

  function onAdd(work) {
    setCustomWorks((current) => [work, ...current.filter((item) => item.id !== work.id)])
    setStorageError(false)
  }

  function onDelete(id) {
    setCustomWorks((current) => current.filter((item) => item.id !== id))
  }

  let content
  switch (page) {
    case 'home': content = <Home works={works} loading={loading} tasks={tasks} />; break
    case 'portfolio': content = <Portfolio works={works} loading={loading} onAdd={onAdd} onDelete={onDelete} tasks={tasks} onTasksChange={refreshTasks} />; break
    case 'sparring': {
      // #/sparring/<gesprek>, of een nieuw gesprek met een LoRA (#/sparring/lora/<id>)
      const [, , kind, value] = route.split('/')
      content = <Sparring key={kind === 'lora' ? route : 'sparring'} works={works} loading={loading} tasks={tasks} onTasksChange={refreshTasks}
        convId={kind === 'lora' ? undefined : kind}
        presetLoraId={kind === 'lora' ? Number(value) : undefined} />
      break
    }
    case 'uitleg': content = <Uitleg />; break
    case 'instellingen': content = <Settings account={account} tasks={tasks} onTasksChange={refreshTasks} section={route.split('/')[2]} />; break
    default: content = <PageHeading title="Pagina niet gevonden" subtitle="Ga verder in je werkruimte."><a className="pill primary" href="#/home">Naar home</a></PageHeading>
  }

  return (
    <div className={'app-shell' + (page === 'sparring' ? ' fill' : '')}>
      <button className="skip-link" onClick={() => main.current.focus()}>Ga naar de inhoud</button>
      <header className="site-header">
        <div className="header-inner">
          <a className="brand" href="#/home"><span aria-hidden="true">✳</span> ArtLab</a>
          <nav aria-label="Hoofdnavigatie">
            {navigation.map(([key, label]) => (
              <a key={key} href={'#/' + key} aria-current={active === key ? 'page' : undefined}>
                {label}
              </a>
            ))}
          </nav>
          <div className="profile">
            <span className="profile-dot" aria-hidden="true">{account.username[0].toUpperCase()}</span>
            <div><strong>{account.username}</strong><small>Kunst &amp; Design</small></div>
          </div>
        </div>
        <TaskStatus tasks={tasks} finished={finished} onDismiss={dismiss} />
      </header>
      <main id="main" className={page === 'home' ? 'main-home' : page === 'sparring' ? 'main-sparring' : 'main-content'} tabIndex="-1" ref={main}>
        {page !== 'home' && page !== 'sparring' && <p className="eyebrow breadcrumb">ArtLab&nbsp; / &nbsp;{pageNames[page] ?? 'Werkruimte'}</p>}
        {storageError && <p className="error" role="alert">Je portfolio kon niet worden geladen. Ververs de pagina om het opnieuw te proberen.</p>}
        {content}
      </main>
    </div>
  )
}
