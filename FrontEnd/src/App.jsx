import { useCallback, useEffect, useRef, useState } from 'react'
import { PageHeading, TaskProgress, TaskStatus, isActive } from './components.jsx'
import { listWorks } from './services/portfolio.js'
import { addChatModel, addImageModel, cancelTask, getSettings, listTasks, saveSettings } from './services/ai.js'
import Home from './pages/Home.jsx'
import Portfolio from './pages/Portfolio.jsx'
import Sparring from './pages/Sparring.jsx'
import Login from './pages/Login.jsx'
import { getToken, logout, me } from './services/auth.js'

const navigation = [
  ['home', 'Home'],
  ['portfolio', 'Mijn portfolio'],
  ['sparring', 'Sparringpartner'],
  ['instellingen', 'Instellingen'],
]
const pageNames = Object.fromEntries(navigation)

function getRoute() {
  return window.location.hash.slice(1) || '/home'
}

// Een model toevoegen aan de lijst erboven. De taak staat eronder tot hij klaar is; een fout blijft staan tot je hem wegklikt.
function AddModel({ label, placeholder, title, add, kind, tasks, onTasksChange }) {
  const [name, setName] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const mine = tasks.filter((task) => task.kind === kind)

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      await add(name.trim())
      setName('')
      onTasksChange()
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="add-model" onSubmit={submit}>
      <label>{label}
        <span className="add-model-row">
          <input value={name} onChange={(event) => setName(event.target.value)} placeholder={placeholder} required spellCheck="false" autoCapitalize="off" />
          <button className="pill" title={title} disabled={busy}>{busy ? 'Toevoegen…' : 'Toevoegen'}</button>
        </span>
      </label>
      {error && <p className="error" role="alert">{error}</p>}
      {mine.map((task) => task.status === 'error' ? (
        <div key={task.id} className="error" role="alert">
          <span>{task.error}</span>
          <button type="button" className="pill" onClick={() => cancelTask(task.id).then(onTasksChange)}>Sluiten</button>
        </div>
      ) : (
        <p key={task.id} className="add-model-task"><strong>{task.payload.name}</strong><TaskProgress task={task} /></p>
      ))}
    </form>
  )
}

function Models({ tasks, onTasksChange }) {
  const [settings, setSettings] = useState(null)
  const [status, setStatus] = useState('')
  const [error, setError] = useState('')
  // Klaar met toevoegen: de lijsten opnieuw ophalen, dan staat het nieuwe model erin.
  const added = tasks.filter((task) => task.kind.endsWith('_model') && task.status === 'done').length

  useEffect(() => {
    getSettings().then(setSettings).catch((problem) => setError(problem.message))
  }, [added])

  async function choose(changes) {
    setStatus('Opslaan…')
    setError('')
    try {
      setSettings(await saveSettings(changes))
      setStatus('Opgeslagen')
    } catch (problem) {
      setError(problem.message)
      setStatus('')
    }
  }

  if (!settings) return error ? <p className="error" role="alert">{error}</p> : <p className="subtitle">Instellingen laden…</p>
  const fallback = settings.default_chat_model
  const imageFallback = settings.default_image_model
  const trains = (model) => settings.trainable_image_models.includes(model) ? '' : ' · geen LoRA trainen'
  // Het gekozen model kan van de GPU-server verdwenen zijn: toon het dan toch, de sparringpartner valt terug op de standaard.
  const missing = settings.chat_model && !settings.chat_models.includes(settings.chat_model)
  const imageMissing = settings.image_model && !settings.image_models.includes(settings.image_model)
  const shared = { tasks, onTasksChange }
  return (
    <>
      <label className="form-fields">Taalmodel van je sparringpartner
        <select value={settings.chat_model ?? ''} onChange={(event) => choose({ chat_model: event.target.value || null })} disabled={status === 'Opslaan…'}>
          <option value="">Standaard ({fallback})</option>
          {settings.chat_models.filter((name) => name !== fallback).map((name) => <option key={name} value={name}>{name}</option>)}
          {missing && <option value={settings.chat_model}>{settings.chat_model} (niet meer beschikbaar)</option>}
        </select>
      </label>
      {missing && <p className="error" role="alert">Dit model staat niet meer op de GPU-server. Je sparringpartner gebruikt nu {fallback}.</p>}
      {!settings.chat_models.length && <p className="subtitle">De GPU-server is niet bereikbaar, dus je kunt nu alleen de standaard kiezen.</p>}
      <AddModel {...shared} kind="chat_model" add={addChatModel} label="Taalmodel toevoegen" placeholder="Naam uit Ollama, bv. qwen3-vl:8b-instruct"
        title="Downloadt het model met Ollama naar de GPU-server. Het moet beelden kunnen zien en tools kunnen aanroepen. Daarna kan iedereen het kiezen." />

      <label className="form-fields mt-4">Beeldmodel
        <select value={settings.image_model ?? ''} onChange={(event) => choose({ image_model: event.target.value || null })} disabled={status === 'Opslaan…'}
          title="Voor beelden zonder LoRA en voor nieuwe LoRA's. Een LoRA maakt altijd beelden met het model waarop hij getraind is.">
          <option value="">Standaard ({imageFallback.split('/').pop()}{trains(imageFallback)})</option>
          {settings.image_models.filter((name) => name !== imageFallback).map((name) => <option key={name} value={name}>{name}{trains(name)}</option>)}
          {imageMissing && <option value={settings.image_model}>{settings.image_model} (niet op de GPU-server gevonden)</option>}
        </select>
      </label>
      {imageMissing && <p className="error" role="alert">Dit beeldmodel staat nu niet op de GPU-server. Bij je volgende beeld downloadt de server het opnieuw, dat kan lang duren.</p>}
      <AddModel {...shared} kind="image_model" add={addImageModel} label="Beeldmodel toevoegen" placeholder="Naam van Hugging Face, bv. stabilityai/sdxl-turbo"
        title="Downloadt het model naar de GPU-server en maakt één testbeeld. Dat kan een half uur duren. Daarna kan iedereen het kiezen." />
      {error && <p className="error" role="alert">{error}</p>}
      <p className="subtitle" aria-live="polite">{status}</p>
    </>
  )
}

function Settings({ tasks, onTasksChange }) {
  return (
    <section>
      <PageHeading title="Instellingen">
        <button className="pill" onClick={logout}>Uitloggen</button>
      </PageHeading>
      <article className="panel overview-card">
        <h2>Sparringpartner</h2>
        <Models tasks={tasks} onTasksChange={onTasksChange} />
      </article>
    </section>
  )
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
    case 'instellingen': content = <Settings tasks={tasks} onTasksChange={refreshTasks} />; break
    default: content = <PageHeading title="Pagina niet gevonden" subtitle="Ga verder in je werkruimte."><a className="pill primary" href="#/home">Naar home</a></PageHeading>
  }

  return (
    <div className="app-shell">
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
      <main id="main" className={page === 'home' ? 'main-home' : 'main-content'} tabIndex="-1" ref={main}>
        {page !== 'home' && <p className="eyebrow breadcrumb">ArtLab&nbsp; / &nbsp;{pageNames[page] ?? 'Werkruimte'}</p>}
        {storageError && <p className="error" role="alert">Je portfolio kon niet worden geladen. Ververs de pagina om het opnieuw te proberen.</p>}
        {content}
      </main>
    </div>
  )
}
