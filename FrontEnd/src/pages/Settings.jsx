import { useEffect, useRef, useState } from 'react'
import { PageHeading, isActive, taskState } from '../components.jsx'
import { addChatModel, cancelTask, checkChatModel, getSettings, listServers, saveSettings } from '../services/ai.js'
import { confirmTwoFactor, deleteAccount, disableTwoFactor, logout, setupTwoFactor } from '../services/auth.js'

// Instellingen: één paneel met secties (titel links, velden rechts; op een telefoon eronder). Geen kaarten in kaarten.

const paths = { ok: 'M5 12.5l4.5 4.5L19 7.5', bad: 'M6 6l12 12M18 6L6 18', checking: 'M21 12a9 9 0 1 1-9-9', down: 'M6 9l6 6 6-6' }

function Icon({ name, size = 18 }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={size < 16 ? 3 : 2.5}
      strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]} /></svg>
  )
}

function Section({ id, title, children }) {
  return (
    <section className="settings-section" aria-labelledby={id}>
      <h2 id={id}>{title}</h2>
      <div className="settings-body">{children}</div>
    </section>
  )
}

// Native <select> met een eigen pijltje, zodat hij er in elke browser hetzelfde uitziet.
function Select({ children, ...props }) {
  return <span className="select"><select className="control" {...props}>{children}</select><Icon name="down" size={16} /></span>
}

// Alleen extra uitleg: op een telefoon is er geen hover, dus niets wat je nodig hebt.
function InfoDot({ label, text }) {
  return <button type="button" className="info-dot" aria-label={label} title={text}><span aria-hidden="true">i</span></button>
}

// Native <dialog>: Esc of klikken naast het venster sluit, behalve terwijl er iets bezig is.
function Dialog({ title, busy, onClose, children }) {
  const dialog = useRef(null)
  useEffect(() => {
    if (!dialog.current.open) dialog.current.showModal()
  }, [])
  return (
    <dialog ref={dialog} className="confirm dialog" aria-labelledby="dialog-title"
      onCancel={(event) => { event.preventDefault(); if (!busy) onClose() }}
      onClick={(event) => { if (event.target === dialog.current && !busy) onClose() }}>
      <div className="dialog-body">
        <h2 id="dialog-title">{title}</h2>
        {children}
      </div>
    </dialog>
  )
}

const withTag = (model) => model.includes(':') ? model : model + ':latest'
const gigabytes = (bytes) => (bytes / 1e9).toLocaleString('nl-NL', { maximumFractionDigits: bytes < 1e10 ? 1 : 0 }) + ' GB'
const sources = { ollama: 'Ollama', huggingface: 'Hugging Face' }
const isHuggingFace = (name) => /^(https?:\/\/)?(www\.)?(hf\.co|huggingface\.co)\//.test(name)

function Capability({ ok, yes, no }) {
  return <span className={'capability ' + (ok ? 'ok' : 'bad')}><Icon name={ok ? 'ok' : 'bad'} size={12} />{ok ? yes : no}</span>
}

// Taalmodel toevoegen. Na 400 ms zonder typen zoekt de backend de naam op bij Ollama of Hugging Face (zonder te
// downloaden); Toevoegen kan pas als het model bestaat en geschikt lijkt. Lukt controleren niet, dan mag het toch.
// Downloads staan eronder tot ze klaar zijn; een fout blijft staan tot je hem wegklikt. installed: wat er al op de GPU-server staat.
function AddModel({ tasks, onTasksChange, installed, onChoose }) {
  const [name, setName] = useState('')
  const [check, setCheck] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const mine = tasks.filter((task) => task.kind === 'chat_model' && (isActive(task) || task.status === 'error'))
  const typed = name.trim()
  const present = installed.find((model) => withTag(model) === withTag(typed))
  // Alleen het antwoord voor wat er nu staat telt: een ouder antwoord hoort bij een andere naam.
  const result = check?.typed === typed ? check : null

  useEffect(() => {
    if (!typed || present) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      setCheck({ typed, checking: true })
      checkChatModel(typed, controller.signal)
        .then((found) => setCheck({ typed, ...found }))
        .catch((problem) => problem.name !== 'AbortError' && setCheck({ typed, failed: problem.message }))
    }, 400)
    return () => { clearTimeout(timer); controller.abort() }
  }, [typed, present])

  const found = result?.found && !result.versions
  const unsuitable = found && (result.vision === false || result.tools === false)
  const canAdd = !busy && !present && (result?.failed || (found && !unsuitable))

  async function submit(event) {
    event.preventDefault()
    if (!canAdd) return
    setBusy(true)
    setError('')
    try {
      await addChatModel(result.name ?? typed)
      setName('')
      onTasksChange()
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }

  const invalid = result && (result.found === false || unsuitable)
  const icon = result?.checking ? 'checking' : invalid ? 'bad' : found && !unsuitable ? 'ok' : null
  return (
    <form className="add-model" onSubmit={submit}>
      <label htmlFor="add-model-name" className="field-label">Modelnaam</label>
      <span className="add-model-row">
        <span className={'add-model-field ' + (icon ?? '')}>
          <input id="add-model-name" className={'control ' + (icon === 'ok' ? 'ok' : icon === 'bad' ? 'bad' : '')} value={name}
            onChange={(event) => setName(event.target.value)} placeholder="qwen3-vl:8b of hf.co/gebruiker/model" required spellCheck="false"
            autoCapitalize="off" autoComplete="off" aria-invalid={invalid ? 'true' : undefined} aria-describedby="add-model-result" />
          {icon && <Icon name={icon} />}
        </span>
        <button className="pill primary" disabled={!canAdd}
          title={result?.source === 'huggingface'
            ? 'Downloadt het model naar de GPU-server. Ziet het geen beelden of gebruikt het geen tools, dan wordt het weer verwijderd.'
            : 'Downloadt het model naar de GPU-server. Daarna kan iedereen het kiezen.'}>
          {busy ? 'Toevoegen…' : 'Toevoegen'}
        </button>
      </span>

      <div id="add-model-result" aria-live="polite" className="add-model-result">
        {!typed && (
          <p className="field-note">Een naam van <a href="https://ollama.com/search?c=vision&c=tools" target="_blank" rel="noreferrer">ollama.com</a> of
            een GGUF-model van <a href="https://huggingface.co/models?library=gguf&pipeline_tag=image-text-to-text" target="_blank" rel="noreferrer">Hugging Face</a>.</p>
        )}
        {present && (
          <div className="notice info">
            <span>Dit model staat er al.</span>
            <button type="button" className="pill primary" onClick={() => onChoose(present)}>Gebruik als taalmodel</button>
          </div>
        )}
        {result?.checking && <p className="field-note">Zoeken op {isHuggingFace(typed) ? 'Hugging Face' : 'Ollama'}…</p>}
        {result?.failed && <p className="field-note">{result.failed}</p>}
        {result?.versions && (
          <>
            <p className="field-label">Kies een versie</p>
            <span className="model-versions">
              {result.versions.map((version) => (
                <button key={version.name} type="button" className="pill" onClick={() => setName(version.name)}>
                  {version.name.split(':')[1]}{version.size && <small>{gigabytes(version.size)}</small>}
                </button>
              ))}
            </span>
          </>
        )}
        {result?.found === false && (
          <div className="notice error">
            <span>{result.reason}</span>
            {result.suggestion && <button type="button" className="pill" onClick={() => setName(result.suggestion)}>Bedoel je {result.suggestion}?</button>}
          </div>
        )}
        {found && (
          <div className={'model-facts' + (unsuitable ? ' plain' : '')}>
            <span className={'tag ' + result.source}>{sources[result.source]}</span>
            {result.size && <span className="model-size">{gigabytes(result.size)}</span>}
            {result.vision === null ? (
              <span className="capability unknown">Beelden en tools: na downloaden
                <InfoDot label="Waarom pas na downloaden?"
                  text="Hugging Face zegt niet of een GGUF-model beelden ziet en tools gebruikt. Dat test de GPU-server na het downloaden." />
              </span>
            ) : (
              <>
                <Capability ok={result.vision} yes="Ziet beelden" no="Ziet geen beelden" />
                <Capability ok={result.tools} yes="Gebruikt tools" no="Gebruikt geen tools" />
              </>
            )}
            <a href={result.url} target="_blank" rel="noreferrer">Bekijk op {result.source === 'huggingface' ? 'Hugging Face' : 'ollama.com'}</a>
          </div>
        )}
        {unsuitable && (
          <p className="notice error" role="alert">
            {result.vision === false ? 'Dit model kan je werk niet bekijken.' : 'Dit model kan geen beelden maken of je portfolio openen.'} De
            sparringpartner heeft een model nodig dat beelden ziet en tools gebruikt.
          </p>
        )}
        {error && <p className="notice error" role="alert">{error}</p>}
      </div>

      {mine.length > 0 && (
        <div className="downloads">
          {mine.map((task) => task.status === 'error' ? (
            <div key={task.id} className="notice error" role="alert">
              <span>{task.error}</span>
              <button type="button" className="pill" onClick={() => cancelTask(task.id).then(onTasksChange)}>Sluiten</button>
            </div>
          ) : (
            <div key={task.id} className="download">
              <p className="download-head">
                <strong>{task.payload.name}</strong>
                <span>{task.status === 'running' ? 'Downloaden' + (task.progress > 0 ? ' · ' + taskState(task) : '…') : taskState(task)}</span>
              </p>
              {/* zonder value toont <progress> een bezig-balk: er is nog geen percentage */}
              {task.status === 'running' && <progress max="1" value={task.progress > 0 ? task.progress : undefined} aria-label={task.payload.name + ' downloaden'} />}
            </div>
          ))}
        </div>
      )}
    </form>
  )
}

// De systeemprompt van de sparringpartner, voor het hele platform. Terugzetten wist de eigen tekst: eerst bevestigen.
function SystemPrompt({ settings, onSaved }) {
  const current = settings.system_prompt ?? settings.default_system_prompt
  const custom = settings.system_prompt !== null
  const [text, setText] = useState(current)
  const [saved, setSaved] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const { busy, error, run } = useAction()
  const changed = text.trim() !== current.trim()

  const save = (value) => run(async () => {
    const next = await saveSettings({ system_prompt: value })
    onSaved(next)
    setText(next.system_prompt ?? next.default_system_prompt)
    setSaved(true)
    setConfirming(false)
  })

  return (
    <form className="field" onSubmit={(event) => { event.preventDefault(); if (changed && text.trim()) save(text) }}>
      <div className="field-head">
        <span className="field-label-group">
          <label htmlFor="system-prompt">Instructies voor de sparringpartner</label>
          <span className="tag">{custom ? 'Aangepast' : 'Standaard'}</span>
        </span>
        {custom && <button type="button" className="text-link" disabled={busy} onClick={() => setConfirming(true)}
          title="Zet de instructies terug naar de standaardtekst uit de code.">Standaard terugzetten</button>}
      </div>
      <textarea id="system-prompt" className="control prompt-editor" rows={14} maxLength={20000} required spellCheck="false"
        value={text} onChange={(event) => { setText(event.target.value); setSaved(false) }} aria-describedby="system-prompt-scope" />
      <p id="system-prompt-scope" className="field-note">Geldt voor alle studenten, in elk nieuw antwoord.</p>
      {error && <p className="notice error" role="alert">{error}</p>}
      <div className="prompt-actions">
        <p className={'field-status' + (saved ? ' saved' : '')} role="status">{busy ? 'Opslaan…' : saved ? 'Opgeslagen' : ''}</p>
        {changed && <button type="button" className="pill" disabled={busy} onClick={() => setText(current)}>Wijzigingen weggooien</button>}
        <button className="pill primary" disabled={busy || !changed || !text.trim()}>Opslaan</button>
      </div>
      {confirming && (
        <Dialog title="Standaard terugzetten?" busy={busy} onClose={() => setConfirming(false)}>
          <p>De sparringpartner gebruikt dan weer de standaardinstructies, voor alle studenten. De aangepaste tekst gaat verloren.</p>
          {error && <p className="notice error" role="alert">{error}</p>}
          <div className="confirm-actions">
            <button type="button" className="pill" disabled={busy} onClick={() => setConfirming(false)}>Annuleren</button>
            <button type="button" className="pill primary" disabled={busy} onClick={() => save(null)}>{busy ? 'Terugzetten…' : 'Terugzetten'}</button>
          </div>
        </Dialog>
      )}
    </form>
  )
}

function Models({ tasks, onTasksChange }) {
  const [settings, setSettings] = useState(null)
  const [saving, setSaving] = useState(null)  // { field, text }: "Opslaan…" of "Opgeslagen" onder het veld dat je koos
  const [error, setError] = useState('')
  // Klaar met toevoegen: de lijsten opnieuw ophalen, dan staat het nieuwe model erin.
  const added = tasks.filter((task) => task.kind === 'chat_model' && task.status === 'done').length

  useEffect(() => {
    getSettings().then(setSettings).catch((problem) => setError(problem.message))
  }, [added])

  async function choose(field, value) {
    setSaving({ field, text: 'Opslaan…' })
    setError('')
    try {
      setSettings(await saveSettings({ [field]: value }))
      setSaving({ field, text: 'Opgeslagen' })
    } catch (problem) {
      setError(problem.message)
      setSaving(null)
    }
  }

  if (!settings) {
    return (
      <Section id="settings-partner" title="Sparringpartner">
        {error ? <p className="notice error" role="alert">{error}</p> : <p className="field-note">Instellingen laden…</p>}
      </Section>
    )
  }
  const busy = saving?.text === 'Opslaan…'
  // Altijd ruimte voor de status, zodat "Opgeslagen" niets laat verspringen.
  const status = (field) => (
    <p className={'field-status' + (saving?.field === field && !busy ? ' saved' : '')} role="status">{saving?.field === field ? saving.text : ''}</p>
  )
  const fallback = settings.default_chat_model
  const imageFallback = settings.image_models.find((model) => model.id === settings.default_image_model)
  // Een oude keuze buiten de vaste lijst telt als de standaard (zo doet de backend het ook).
  const imageChoice = settings.image_models.some((model) => model.id === settings.image_model) ? settings.image_model : ''
  // Het gekozen model kan van de GPU-server verdwenen zijn: toon het dan toch, de sparringpartner valt terug op de standaard.
  const missing = settings.chat_model && !settings.chat_models.includes(settings.chat_model)
  return (
    <>
      <Section id="settings-partner" title="Sparringpartner">
        <div className="field">
          <div className="field-head">
            <label htmlFor="chat-model">Taalmodel</label>
            {settings.chat_model && <button type="button" className="text-link" disabled={busy} onClick={() => choose('chat_model', null)}>Standaard gebruiken</button>}
          </div>
          <Select id="chat-model" value={settings.chat_model ?? ''} onChange={(event) => choose('chat_model', event.target.value || null)} disabled={busy}>
            <option value="">{fallback} (standaard)</option>
            {settings.chat_models.filter((name) => name !== fallback).map((name) => <option key={name} value={name}>{name}</option>)}
            {missing && <option value={settings.chat_model}>{settings.chat_model} (niet meer beschikbaar)</option>}
          </Select>
          {status('chat_model')}
        </div>
        {missing && <p className="notice error" role="alert">Dit model staat niet meer op de GPU-server. Je sparringpartner gebruikt nu {fallback}.</p>}
        {!settings.chat_models.length && <p className="field-note">De GPU-server is niet bereikbaar, dus je kunt nu alleen de standaard kiezen.</p>}

        <div className="field">
          <div className="field-head">
            <span className="field-label-group">
              <label htmlFor="image-model">Beeldmodel</label>
              <InfoDot label="Wanneer telt het beeldmodel?"
                text="Voor beelden zonder LoRA en voor nieuwe LoRA's. Een LoRA maakt altijd beelden met het model waarop hij getraind is." />
            </span>
            {imageChoice && <button type="button" className="text-link" disabled={busy} onClick={() => choose('image_model', null)}>Standaard gebruiken</button>}
          </div>
          <Select id="image-model" value={imageChoice} onChange={(event) => choose('image_model', event.target.value || null)} disabled={busy}>
            <option value="">{imageFallback.label} (standaard)</option>
            {settings.image_models.filter((model) => model !== imageFallback).map((model) => <option key={model.id} value={model.id}>{model.label}</option>)}
          </Select>
          {status('image_model')}
        </div>
        {error && <p className="notice error" role="alert">{error}</p>}
      </Section>

      <Section id="settings-prompt" title="Systeemprompt">
        <SystemPrompt settings={settings} onSaved={setSettings} />
      </Section>

      <Section id="settings-add-model" title="Taalmodel toevoegen">
        <AddModel tasks={tasks} onTasksChange={onTasksChange} installed={settings.chat_models} onChoose={(name) => choose('chat_model', name)} />
      </Section>
    </>
  )
}

const taskNames = { chat: 'Bezig: chat', train: 'Bezig: training', chat_model: 'Bezig: taalmodel downloaden' }
const serviceNames = [['imagegen', 'Beeldserver'], ['ollama', 'Ollama'], ['toolkit', 'ai-toolkit']]
const outages = {
  imagegen: 'de sparringpartner kan geen beelden maken',
  ollama: 'de sparringpartner kan niet antwoorden',
  toolkit: "LoRA's trainen kan niet",
}

// Per GPU-server: welke services de scheduler bij zijn laatste check bereikte, wat er loopt en wat erop staat.
function Servers({ tasks }) {
  const [servers, setServers] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const busy = tasks.filter(isActive).length  // een taak begint of stopt: opnieuw ophalen

  function load() {
    setLoading(true)
    setError('')
    return listServers().then(setServers).catch((problem) => setError(problem.message)).finally(() => setLoading(false))
  }
  useEffect(() => { load() }, [busy])

  if (!servers) return error ? <p className="notice error" role="alert">{error}</p> : <p className="field-note">Servers laden…</p>
  if (!servers.length) return <p className="empty-state">Geen GPU-servers ingesteld. Zet ze in <code>INFERENCE_HOSTS</code> in <code>.env</code>.</p>
  return (
    <ul className="server-list">
      {servers.map((server) => {
        const off = serviceNames.filter(([key]) => !server[key])
        return (
          <li key={server.host} className="server">
            <div className="server-head">
              <span className="server-name">
                <h3>{server.host.replace(/^https?:\/\//, '')}</h3>
                <span className={'tag' + (server.task ? ' ollama' : '')}>{server.task ? taskNames[server.task] ?? 'Bezig' : 'Vrij'}</span>
              </span>
              {server.checked_at && (
                <time className="field-note" dateTime={server.checked_at} title={new Date(server.checked_at).toLocaleString('nl-NL')}>
                  Gecontroleerd om {new Date(server.checked_at).toLocaleTimeString('nl-NL', { hour: '2-digit', minute: '2-digit' })}
                </time>
              )}
            </div>
            <ul className="services" aria-label="Services">
              {serviceNames.map(([key, label]) => (
                <li key={key} className={server[key] ? 'on' : 'off'}>
                  <span className="dot" aria-hidden="true" />{label} <span>{server[key] ? 'aan' : 'uit'}</span>
                </li>
              ))}
            </ul>
            {off.length > 0 && (
              <div className="notice error" role="alert">
                <span>{off.map(([key, label]) => `${label} staat uit: ${outages[key]}.`).join(' ')}</span>
                <button type="button" className="pill" disabled={loading} onClick={load} title="Haalt de laatste controle van de GPU-server opnieuw op.">
                  {loading ? 'Vernieuwen…' : 'Vernieuwen'}
                </button>
              </div>
            )}
            <div className="server-models">
              <ModelList title="Taalmodellen" models={server.chat_models} />
              <ModelList title="Beeldmodellen" models={server.image_models} />
            </div>
          </li>
        )
      })}
    </ul>
  )
}

function ModelList({ title, models }) {
  return (
    <div>
      <h4>{title} <span className="tabular-nums">({models.length})</span></h4>
      {models.length ? <ul>{models.map((name) => <li key={name}>{name}</li>)}</ul> : <p>Geen</p>}
    </div>
  )
}

// Wachtwoord en code voor 2FA. Fout wachtwoord of foute code = foutmelding, geen uitlog (keepSession in auth.js).
function useAction() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function run(action) {
    setBusy(true)
    setError('')
    try {
      await action()
    } catch (problem) {
      setError(problem.message)
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, run }
}

function PasswordField({ id, value, onChange }) {
  return (
    <div className="field">
      <label htmlFor={id}>Je wachtwoord</label>
      <input id={id} className="control" type="password" autoComplete="current-password" required minLength={8} value={value}
        onChange={(event) => onChange(event.target.value)} />
    </div>
  )
}

// Aanzetten in drie stappen: wachtwoord, QR-code scannen + code, herstelcodes. Daarna zijn alle sessies verlopen.
function TwoFactorOn({ onClose }) {
  const [step, setStep] = useState('password')
  const [password, setPassword] = useState('')
  const [setup, setSetup] = useState(null)
  const [code, setCode] = useState('')
  const [codes, setCodes] = useState([])
  const [copied, setCopied] = useState(false)
  const { busy, error, run } = useAction()
  const done = step === 'codes'

  return (
    <Dialog title={done ? 'Tweestapsverificatie staat aan' : 'Tweestapsverificatie aanzetten'} busy={busy} onClose={done ? logout : onClose}>
      {step === 'password' && (
        <form className="dialog-form" onSubmit={(event) => {
          event.preventDefault()
          run(async () => { setSetup(await setupTwoFactor(password)); setStep('scan') })
        }}>
          <PasswordField id="mfa-password" value={password} onChange={setPassword} />
          {error && <p className="notice error" role="alert">{error}</p>}
          <div className="confirm-actions">
            <button type="button" className="pill" disabled={busy} onClick={onClose}>Annuleren</button>
            <button className="pill primary" disabled={busy}>{busy ? 'Controleren…' : 'Verder'}</button>
          </div>
        </form>
      )}
      {step === 'scan' && (
        <form className="dialog-form" onSubmit={(event) => {
          event.preventDefault()
          run(async () => { setCodes((await confirmTwoFactor(password, code.replace(/\s/g, ''))).recovery_codes); setStep('codes') })
        }}>
          <p>Scan de QR-code met een authenticator-app, zoals Google Authenticator of Microsoft Authenticator.</p>
          <img className="qr" src={setup.qr} width="200" height="200" alt="QR-code voor je authenticator-app" />
          <p className="field-note">
            Op je telefoon? <a href={setup.provisioning_uri}>Open in je authenticator-app</a>. Of typ deze sleutel: <code translate="no">{setup.secret}</code>
          </p>
          <div className="field">
            <label htmlFor="mfa-code">Code uit de app</label>
            <input id="mfa-code" className="control" inputMode="numeric" autoComplete="one-time-code" required minLength={6} maxLength={7}
              value={code} onChange={(event) => setCode(event.target.value)} />
          </div>
          {error && <p className="notice error" role="alert">{error}</p>}
          <div className="confirm-actions">
            <button type="button" className="pill" disabled={busy} onClick={onClose}>Annuleren</button>
            <button className="pill primary" disabled={busy}>{busy ? 'Aanzetten…' : 'Aanzetten'}</button>
          </div>
        </form>
      )}
      {done && (
        <>
          <p>Bewaar deze herstelcodes op een veilige plek. Ben je je telefoon kwijt, dan log je met één code in. Elke code werkt één keer.</p>
          <ul className="recovery-codes">{codes.map((item) => <li key={item}><code translate="no">{item}</code></li>)}</ul>
          <p className="field-note">Je bent nu overal uitgelogd. Log opnieuw in met je wachtwoord en een code uit de app.</p>
          <div className="confirm-actions">
            <button type="button" className="pill" onClick={() => navigator.clipboard.writeText(codes.join('\n')).then(() => setCopied(true))}>
              {copied ? 'Gekopieerd' : 'Codes kopiëren'}
            </button>
            <button type="button" className="pill primary" onClick={logout}>Opnieuw inloggen</button>
          </div>
        </>
      )}
    </Dialog>
  )
}

// Uitzetten trekt ook alle sessies in (Database.disable_mfa): daarna opnieuw inloggen, met uitleg in plaats van een kale herlaad.
function TwoFactorOff({ onClose }) {
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [done, setDone] = useState(false)
  const { busy, error, run } = useAction()
  if (done) {
    return (
      <Dialog title="Tweestapsverificatie staat uit" onClose={logout}>
        <p className="field-note">Je bent nu overal uitgelogd. Log opnieuw in met alleen je wachtwoord.</p>
        <div className="confirm-actions">
          <button type="button" className="pill primary" autoFocus onClick={logout}>Opnieuw inloggen</button>
        </div>
      </Dialog>
    )
  }
  return (
    <Dialog title="Tweestapsverificatie uitzetten" busy={busy} onClose={onClose}>
      <form className="dialog-form" onSubmit={(event) => {
        event.preventDefault()
        run(async () => { await disableTwoFactor(password, code.replace(/\s/g, '')); setDone(true) })
      }}>
        <p>Je wordt daarna overal uitgelogd. Inloggen gaat dan met alleen je wachtwoord.</p>
        <PasswordField id="mfa-off-password" value={password} onChange={setPassword} />
        <div className="field">
          <label htmlFor="mfa-off-code">Code uit de app of een herstelcode</label>
          <input id="mfa-off-code" className="control" autoComplete="one-time-code" spellCheck="false" required minLength={6} maxLength={20}
            value={code} onChange={(event) => setCode(event.target.value)} />
        </div>
        {error && <p className="notice error" role="alert">{error}</p>}
        <div className="confirm-actions">
          <button type="button" className="pill" disabled={busy} onClick={onClose}>Aan laten</button>
          <button className="pill primary" disabled={busy}>{busy ? 'Uitzetten…' : 'Uitzetten'}</button>
        </div>
      </form>
    </Dialog>
  )
}

// Onomkeerbaar en voor het hele account: de knop werkt pas als je je gebruikersnaam typt.
function DeleteAccount({ username, onClose }) {
  const [typed, setTyped] = useState('')
  const { busy, error, run } = useAction()
  return (
    <Dialog title="Account verwijderen?" busy={busy} onClose={onClose}>
      <form className="dialog-form" onSubmit={(event) => {
        event.preventDefault()
        if (typed.trim() !== username) return  // ook met Enter niet verwijderen zolang de naam niet klopt
        run(async () => { await deleteAccount(); logout() })
      }}>
        <p>Je account, je werken, je LoRA's en je gesprekken worden definitief verwijderd. Dit kun je niet terugdraaien.</p>
        <div className="field">
          <label htmlFor="delete-name">Typ <strong translate="no">{username}</strong> om te bevestigen</label>
          <input id="delete-name" className="control" autoComplete="off" spellCheck="false" autoCapitalize="off" value={typed}
            onChange={(event) => setTyped(event.target.value)} />
        </div>
        {error && <p className="notice error" role="alert">{error}</p>}
        <div className="confirm-actions">
          <button type="button" className="pill" disabled={busy} onClick={onClose}>Account houden</button>
          <button className="pill danger" disabled={busy || typed.trim() !== username}>{busy ? 'Verwijderen…' : 'Account verwijderen'}</button>
        </div>
      </form>
    </Dialog>
  )
}

function AccountSettings({ account }) {
  const [open, setOpen] = useState(null)  // 'mfa-on' | 'mfa-off' | 'delete'
  const close = () => setOpen(null)
  return (
    <div className="account">
      <div className="account-row">
        <div>
          <p className="field-note">Ingelogd als</p>
          <p className="account-value" translate="no">{account.username}</p>
        </div>
        <button type="button" className="pill" onClick={logout}>Uitloggen</button>
      </div>
      <div className="account-row">
        <div>
          <p className="account-value">Tweestapsverificatie</p>
          <p className="field-note">{account.mfa_enabled ? 'Aan' : 'Uit'}</p>
        </div>
        <button type="button" className="pill" onClick={() => setOpen(account.mfa_enabled ? 'mfa-off' : 'mfa-on')}
          title={account.mfa_enabled ? undefined : 'Daarna vraagt inloggen ook om een code uit een app op je telefoon.'}>
          {account.mfa_enabled ? 'Uitzetten' : 'Aanzetten'}
        </button>
      </div>
      <div className="danger-zone">
        <p className="account-value">Account verwijderen</p>
        <button type="button" className="pill danger-quiet" onClick={() => setOpen('delete')}>Verwijderen…</button>
      </div>
      {open === 'mfa-on' && <TwoFactorOn onClose={close} />}
      {open === 'mfa-off' && <TwoFactorOff onClose={close} />}
      {open === 'delete' && <DeleteAccount username={account.username} onClose={close} />}
    </div>
  )
}

export default function Settings({ account, tasks, onTasksChange }) {
  return (
    <section>
      <PageHeading title="Instellingen" />
      <div className="panel settings">
        <Models tasks={tasks} onTasksChange={onTasksChange} />
        <Section id="settings-servers" title="GPU-servers"><Servers tasks={tasks} /></Section>
        <Section id="settings-account" title="Account"><AccountSettings account={account} /></Section>
      </div>
    </section>
  )
}
