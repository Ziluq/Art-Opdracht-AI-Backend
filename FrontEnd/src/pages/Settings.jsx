import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { PageHeading, isActive, taskState } from '../components.jsx'
import {
  addChatModel, addImageModel, cancelTask, checkChatModel, deleteChatModel, deleteImageModel, getSettings, listServers,
  resetImageModel, saveChatOptions, saveImageModel, saveSettings,
} from '../services/ai.js'
import { confirmTwoFactor, deleteAccount, disableTwoFactor, logout, setupTwoFactor } from '../services/auth.js'

// Instellingen: links een menu (Sparringpartner, Account, Geavanceerd), rechts één paneel met dat onderdeel.
// Elk onderdeel heeft een eigen adres (#/instellingen/<onderdeel>). Geen kaarten in kaarten.

const paths = { ok: 'M5 12.5l4.5 4.5L19 7.5', bad: 'M6 6l12 12M18 6L6 18', checking: 'M21 12a9 9 0 1 1-9-9', down: 'M6 9l6 6 6-6' }

function Icon({ name, size = 18 }) {
  return (
    <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={size < 16 ? 3 : 2.5}
      strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]} /></svg>
  )
}

// Een onderdeel blijft bestaan als je een ander bekijkt (hidden), zodat een half getypte systeemprompt niet weg is.
// Of het zichtbaar is gaat via context naar Dialog: een open pop-up in een verborgen onderdeel moet dicht.
const GroupVisible = createContext(true)

function Group({ id, title, hidden, children }) {
  return (
    <section className="settings-group" aria-labelledby={id} hidden={hidden}>
      <h2 id={id}>{title}</h2>
      <GroupVisible.Provider value={!hidden}>{children}</GroupVisible.Provider>
    </section>
  )
}

// Eén instelling: naam links, waarde in het midden, knop rechts. Op een telefoon staat de naam erboven.
function SettingRow({ label, children, actions }) {
  return (
    <div className="setting-row">
      <div className="setting-label">{label}</div>
      <div className="setting-value">{children}</div>
      {actions && <div className="setting-actions">{actions}</div>}
    </div>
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
// footer: knoppen die onderin blijven staan terwijl de rest scrolt (alleen in de brede pop-up).
function Dialog({ title, busy, onClose, wide, footer, children }) {
  const dialog = useRef(null)
  const visible = useContext(GroupVisible)
  useEffect(() => {
    if (!dialog.current.open) dialog.current.showModal()
  }, [])
  // Terug (of een ander menu-item) terwijl de pop-up open is: zijn onderdeel wordt verborgen, maar een modale
  // <dialog> houdt de rest van de pagina onklikbaar. Dus sluiten.
  useEffect(() => {
    if (!visible) onClose()
  }, [visible])
  return (
    <dialog ref={dialog} className={'confirm dialog' + (wide ? ' wide' : '')} aria-labelledby="dialog-title"
      onCancel={(event) => { event.preventDefault(); if (!busy) onClose() }}
      onClick={(event) => { if (event.target === dialog.current && !busy) onClose() }}>
      <div className="dialog-body">
        <h2 id="dialog-title">{title}</h2>
        {children}
      </div>
      {footer && <div className="dialog-footer">{footer}</div>}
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
// installed: wat er al op de GPU-server staat.
function AddModel({ onTasksChange, installed, onChoose }) {
  const [name, setName] = useState('')
  const [check, setCheck] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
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
    </form>
  )
}

// Taalmodellen die gedownload worden, tot ze klaar zijn; een fout blijft staan tot je hem wegklikt.
function Downloads({ tasks, onTasksChange }) {
  const mine = tasks.filter((task) => task.kind === 'chat_model' && (isActive(task) || task.status === 'error'))
  if (!mine.length) return null
  return (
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
          <h3 className="settings-subhead"><label htmlFor="system-prompt">Systeemprompt</label></h3>
          {custom && <span className="tag">Aangepast</span>}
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

// --- Modellen kiezen, toevoegen en instellen: één pop-up per soort (taal of beeld)

const NEW = '\u0000nieuw'  // de "toevoegen"-keuze in de lijst; geen echte modelnaam

// Een rij in de pop-up: label boven het veld, optioneel een korte regel eronder.
function Setting({ id, label, note, children }) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {children}
      {note && <p className="field-note">{note}</p>}
    </div>
  )
}

function NumberInput({ id, value, onChange, ...limits }) {
  return <input id={id} className="control tabular-nums" type="number" inputMode="decimal" value={value}
    onChange={(event) => onChange(event.target.value)} {...limits} />
}

function Check({ id, label, checked, onChange, disabled }) {
  return (
    <label className="check" htmlFor={id}>
      <input id={id} type="checkbox" checked={checked} disabled={disabled} onChange={(event) => onChange(event.target.checked)} />
      {label}
    </label>
  )
}

// Verwijderen vraagt eerst in de pop-up zelf (geen tweede dialoog erbovenop) en zegt wat er gebeurt.
function DeleteModel({ consequence, onDelete }) {
  const [asking, setAsking] = useState(false)
  const { busy, error, run } = useAction()
  if (!asking) return <button type="button" className="text-link danger-link" onClick={() => setAsking(true)}>Model verwijderen</button>
  return (
    <div className="notice error" role="alert">
      <span>{consequence}</span>
      <span className="notice-actions">
        <button type="button" className="pill" disabled={busy} onClick={() => setAsking(false)}>Model houden</button>
        <button type="button" className="pill danger" disabled={busy} onClick={() => run(onDelete)}>{busy ? 'Verwijderen…' : 'Verwijderen'}</button>
      </span>
      {error && <span className="notice-error">{error}</span>}
    </div>
  )
}

const NEW_IMAGE = {
  size: '1024x1024', steps: 25, guidance_scale: null, negative_prompt: null,
  train: { model: { arch: 'sdxl', quantize: false, quantize_te: false }, scheduler: 'ddpm', resolution: [1024],
    guidance_scale: 6, steps: 1000, lr: 0.0001, rank: 32 },
}

// Instellingen als tekst in het formulier, zodat een veld leeg mag zijn tijdens het typen.
function imageForm(model) {
  const s = model?.settings ?? NEW_IMAGE
  const [width, height] = s.size.split('x')
  const { model: m, ...t } = s.train
  return {
    id: '', label: model?.label ?? '', width, height, steps: s.steps, guidance_scale: s.guidance_scale ?? '',
    negative_prompt: s.negative_prompt ?? '', arch: m.arch, quantize: !!m.quantize, quantize_te: !!m.quantize_te,
    low_vram: !!m.low_vram, qtype: m.qtype ?? '', assistant_lora_path: m.assistant_lora_path ?? '', scheduler: t.scheduler,
    resolution: t.resolution.join(', '), sample_guidance: t.guidance_scale, train_steps: t.steps, lr: t.lr, rank: t.rank,
  }
}

function imageBody(f) {
  return {
    label: f.label.trim(), size: `${f.width}x${f.height}`, steps: Number(f.steps),
    guidance_scale: f.guidance_scale === '' ? null : Number(f.guidance_scale), negative_prompt: f.negative_prompt.trim() || null,
    train: {
      model: { arch: f.arch, quantize: f.quantize, quantize_te: f.quantize_te, low_vram: f.low_vram, qtype: f.qtype.trim() || null,
        assistant_lora_path: f.assistant_lora_path.trim() || null },
      scheduler: f.scheduler, resolution: f.resolution.split(/[\s,]+/).filter(Boolean).map(Number),
      guidance_scale: Number(f.sample_guidance), steps: Number(f.train_steps), lr: Number(f.lr), rank: Number(f.rank),
    },
  }
}

// Een beeldmodel aanpassen of toevoegen (model = null). Een vast model kan niet weg, wel terug naar de standaard.
function ImageModelForm({ model, archs, onSaved, onDeleted }) {
  const adding = !model
  const [form, setForm] = useState(() => imageForm(model))
  const [saved, setSaved] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const train = useRef(null)
  const { busy, error, run } = useAction()

  const reset = () => run(async () => {
    const next = await resetImageModel(model.id)
    onSaved(next, model.id)
    setForm(imageForm(next.image_models.find((m) => m.id === model.id)))
    setConfirming(false)
    setSaved(false)
  })
  const set = (key) => (value) => { setForm((old) => ({ ...old, [key]: value })); setSaved(false) }
  const field = (key) => ({ id: 'image-' + key, value: form[key], onChange: set(key), disabled: busy })

  function submit(event) {
    event.preventDefault()
    run(async () => {
      if (adding) {
        const id = form.id.trim()
        onSaved(await addImageModel(id, imageBody(form)), id)
      } else {
        onSaved(await saveImageModel(model.id, imageBody(form)), model.id)
        setSaved(true)
      }
    })
  }

  return (
    // Een fout veld in de dichte LoRA-training: eerst openklappen, anders kan de browser het niet aanwijzen.
    <form className="model-form" onSubmit={submit} onInvalidCapture={() => { train.current.open = true }}>
      {model?.changed && (
        <div className="field-head">
          <span className="tag">Aangepast</span>
          <button type="button" className="text-link" disabled={busy} onClick={() => setConfirming(true)}
            title="Zet alle instellingen van dit model terug naar die uit de code.">Standaard terugzetten</button>
        </div>
      )}
      {confirming && (
        <div className="notice info" role="alert">
          <span>{model.label} krijgt weer de standaardinstellingen, voor alle studenten. Je aanpassingen gaan verloren.</span>
          <span className="notice-actions">
            <button type="button" className="pill" disabled={busy} onClick={() => setConfirming(false)}>Annuleren</button>
            <button type="button" className="pill primary" disabled={busy} onClick={reset}>{busy ? 'Terugzetten…' : 'Terugzetten'}</button>
          </span>
        </div>
      )}
      {adding && (
        <Setting id="image-id" label="Hugging Face-repo"
          note={<>Een diffusers-model, bijvoorbeeld <code>stabilityai/sdxl-turbo</code>. <a href="https://huggingface.co/models?library=diffusers&pipeline_tag=text-to-image" target="_blank" rel="noreferrer">Zoek op Hugging Face</a></>}>
          <input id="image-id" className="control" value={form.id} onChange={(event) => set('id')(event.target.value)} required
            pattern="[\w.\-]+/[\w.\-]+" maxLength={200} spellCheck="false" autoCapitalize="off" autoComplete="off" placeholder="gebruiker/model" />
        </Setting>
      )}
      <Setting id="image-label" label="Naam in de lijst">
        <input id="image-label" className="control" value={form.label} onChange={(event) => set('label')(event.target.value)}
          required maxLength={60} disabled={busy} />
      </Setting>

      <h4 className="model-form-head">Beelden maken</h4>
      <div className="model-grid">
        <Setting id="image-width" label="Breedte (px)"><NumberInput {...field('width')} required min={64} max={2048} step={8} /></Setting>
        <Setting id="image-height" label="Hoogte (px)"><NumberInput {...field('height')} required min={64} max={2048} step={8} /></Setting>
        <Setting id="image-steps" label="Stappen"><NumberInput {...field('steps')} required min={1} max={100} step={1} /></Setting>
        <Setting id="image-guidance_scale" label="Guidance"><NumberInput {...field('guidance_scale')} min={0} max={50} step="any" placeholder="Standaard" /></Setting>
      </div>
      <Setting id="image-negative_prompt" label="Negatieve prompt">
        <input id="image-negative_prompt" className="control" value={form.negative_prompt} onChange={(event) => set('negative_prompt')(event.target.value)}
          maxLength={4000} disabled={busy} placeholder="Geen" />
      </Setting>

      <details className="model-advanced" ref={train} open={adding}>
        <summary>LoRA-training</summary>
        <div className="model-advanced-body">
          <div className="model-grid">
            <Setting id="image-arch" label="Architectuur">
              <Select {...field('arch')} onChange={(event) => set('arch')(event.target.value)}>
                {(archs.includes(form.arch) ? archs : [form.arch, ...archs]).map((arch) => <option key={arch} value={arch}>{arch}</option>)}
              </Select>
            </Setting>
            <Setting id="image-scheduler" label="Scheduler">
              <Select {...field('scheduler')} onChange={(event) => set('scheduler')(event.target.value)}>
                <option value="ddpm">ddpm</option>
                <option value="flowmatch">flowmatch</option>
              </Select>
            </Setting>
            <Setting id="image-train_steps" label="Trainingsstappen"><NumberInput {...field('train_steps')} required min={100} max={10000} step={1} /></Setting>
            <Setting id="image-lr" label="Leersnelheid"><NumberInput {...field('lr')} required min={0.000001} max={0.01} step="any" /></Setting>
            <Setting id="image-rank" label="Rank"><NumberInput {...field('rank')} required min={1} max={256} step={1} /></Setting>
            <Setting id="image-sample_guidance" label="Guidance voorbeelden"><NumberInput {...field('sample_guidance')} required min={0} max={50} step="any" /></Setting>
          </div>
          <p className="field-note">Architectuur en scheduler moeten bij het model passen, anders mislukt de training.</p>
          <Setting id="image-resolution" label="Trainingsresoluties (px)" note="Eén tot vier maten, deelbaar door 64, bijvoorbeeld 512, 768.">
            <input id="image-resolution" className="control" value={form.resolution} onChange={(event) => set('resolution')(event.target.value)}
              required pattern="\s*\d+(\s*,\s*\d+){0,3}\s*" disabled={busy} />
          </Setting>
          <div className="checks">
            <Check id="image-quantize" label="Model kwantiseren" checked={form.quantize} onChange={set('quantize')} disabled={busy} />
            <Check id="image-quantize_te" label="Tekstencoder kwantiseren" checked={form.quantize_te} onChange={set('quantize_te')} disabled={busy} />
            <Check id="image-low_vram" label="Weinig VRAM" checked={form.low_vram} onChange={set('low_vram')} disabled={busy} />
          </div>
          <div className="model-grid">
            <Setting id="image-qtype" label="Kwantisatietype">
              <input id="image-qtype" className="control" value={form.qtype} onChange={(event) => set('qtype')(event.target.value)}
                pattern="[a-z0-9_]{1,20}" disabled={busy} placeholder="Standaard" spellCheck="false" />
            </Setting>
          </div>
          <Setting id="image-assistant_lora_path" label="Training-adapter">
            <input id="image-assistant_lora_path" className="control" value={form.assistant_lora_path} onChange={(event) => set('assistant_lora_path')(event.target.value)}
              pattern="[\w.\-]+/[\w.\-]+/[\w.\/\-]+\.safetensors" maxLength={300} disabled={busy} placeholder="Geen" spellCheck="false" />
          </Setting>
        </div>
      </details>

      {error && <p className="notice error" role="alert">{error}</p>}
      <div className="prompt-actions">
        <p className={'field-status' + (saved ? ' saved' : '')} role="status">{saved ? 'Opgeslagen' : ''}</p>
        <button className={'pill' + (adding ? ' primary' : '')} disabled={busy}>
          {adding ? (busy ? 'Toevoegen…' : 'Toevoegen') : (busy ? 'Opslaan…' : 'Wijzigingen opslaan')}
        </button>
      </div>
      {!adding && !model.builtin && (
        <DeleteModel consequence={`${model.label} gaat voor iedereen uit de lijst. Wie het gebruikt, krijgt weer het standaardmodel.`}
          onDelete={async () => onDeleted(await deleteImageModel(model.id))} />
      )}
    </form>
  )
}

const CHAT_OPTIONS = [
  ['temperature', 'Temperature', { min: 0, max: 2, step: 'any' }],
  ['top_p', 'Top p', { min: 0, max: 1, step: 'any' }],
  ['top_k', 'Top k', { min: 1, max: 500, step: 1 }],
  ['repeat_penalty', 'Herhaalstraf', { min: 0.5, max: 2, step: 'any' }],
  ['num_ctx', 'Context (tokens)', { min: 2048, max: 131072, step: 1 }],
]

// Ollama-opties van een taalmodel. Leeg = de standaard van het model (context: die van de sparringpartner).
function ChatModelForm({ name, settings, onSaved, onDeleted }) {
  const locked = name === settings.default_chat_model
  const own = locked ? settings.default_chat_options : settings.chat_options[name] ?? {}
  const [form, setForm] = useState(() => Object.fromEntries(CHAT_OPTIONS.map(([key]) => [key, own[key] ?? ''])))
  const [saved, setSaved] = useState(false)
  const { busy, error, run } = useAction()

  function submit(event) {
    event.preventDefault()
    const options = Object.fromEntries(Object.entries(form).filter(([, value]) => value !== '').map(([key, value]) => [key, Number(value)]))
    run(async () => { onSaved(await saveChatOptions(name, options)); setSaved(true) })
  }

  return (
    <form className="model-form" onSubmit={submit}>
      {locked && <p className="field-note">Dit is het standaardmodel: de instellingen liggen vast.</p>}
      <div className="model-grid">
        {CHAT_OPTIONS.map(([key, label, limits]) => (
          <Setting key={key} id={'chat-' + key} label={label}>
            <NumberInput id={'chat-' + key} value={form[key]} disabled={busy || locked} {...limits}
              placeholder={key === 'num_ctx' ? String(settings.default_chat_options.num_ctx) : 'Standaard'}
              onChange={(value) => { setForm((old) => ({ ...old, [key]: value })); setSaved(false) }} />
          </Setting>
        ))}
      </div>
      {error && <p className="notice error" role="alert">{error}</p>}
      {!locked && (
        <>
          <div className="prompt-actions">
            <p className={'field-status' + (saved ? ' saved' : '')} role="status">{saved ? 'Opgeslagen' : ''}</p>
            <button className="pill" disabled={busy}>{busy ? 'Opslaan…' : 'Wijzigingen opslaan'}</button>
          </div>
          <DeleteModel consequence={`${name} gaat van de GPU-server af, voor iedereen. Wie het gebruikt, krijgt weer ${settings.default_chat_model}.`}
            onDelete={async () => onDeleted(await deleteChatModel(name))} />
        </>
      )}
    </form>
  )
}

// De pop-up: links (op een telefoon boven) de modellen, rechts de instellingen van het bekeken model. Lijst en
// instellingen scrollen elk apart, de knoppen staan vast onderin. "Gebruik dit model" slaat de keuze op; bekijken
// en aanpassen verandert je keuze niet.
function ModelPicker({ kind, settings, onSettings, onChosen, tasks, onTasksChange, onClose }) {
  const chat = kind === 'chat'
  const field = chat ? 'chat_model' : 'image_model'
  const fallback = chat ? settings.default_chat_model : settings.default_image_model
  const models = chat
    ? [fallback, ...settings.chat_models.filter((name) => name !== fallback)].map((name) => ({ id: name, label: name, builtin: name === fallback }))
    : settings.image_models
  const inUse = models.some((model) => model.id === settings[field]) ? settings[field] : fallback
  const [selected, setSelected] = useState(inUse)
  const { busy, error, run } = useAction()
  const shown = selected === NEW || models.some((model) => model.id === selected) ? selected : inUse  // het bekeken model is verwijderd: terug naar wat in gebruik is
  const model = models.find((item) => item.id === shown)

  const use = () => run(async () => {
    onSettings(await saveSettings({ [field]: selected === fallback ? null : selected }))
    onChosen(field)
    onClose()
  })
  const deleted = (next) => { onSettings(next); setSelected(null) }  // daarna: wat in gebruik is (of de standaard)

  const footer = (
    <>
      {error && <p className="notice error" role="alert">{error}</p>}
      <button type="button" className="pill" disabled={busy} onClick={onClose}>Sluiten</button>
      {shown !== NEW && shown !== inUse && (
        <button type="button" className="pill primary" disabled={busy} onClick={use}>{busy ? 'Opslaan…' : 'Gebruik dit model'}</button>
      )}
    </>
  )

  return (
    <Dialog title={chat ? 'Taalmodel kiezen' : 'Beeldmodel kiezen'} busy={busy} onClose={onClose} wide footer={footer}>
      <div className="picker">
        <fieldset className="model-list">
          <legend className="sr-only">{chat ? 'Taalmodellen' : 'Beeldmodellen'}</legend>
          {models.map((item) => (
            <label key={item.id} className={'model-option' + (shown === item.id ? ' selected' : '')}>
              <input type="radio" name={'model-' + kind} checked={shown === item.id} onChange={() => setSelected(item.id)} />
              <span className="model-option-name" translate="no">{item.label}</span>
              {(item.id === inUse || item.changed) && (
                <span className="model-option-meta">
                  {item.id === inUse && <span className="in-use"><Icon name="ok" size={12} />In gebruik</span>}
                  {item.changed && <span>Aangepast</span>}
                </span>
              )}
            </label>
          ))}
          <label className={'model-option add' + (shown === NEW ? ' selected' : '')}>
            <input type="radio" name={'model-' + kind} checked={shown === NEW} onChange={() => setSelected(NEW)} />
            <span className="model-option-name">{chat ? 'Taalmodel toevoegen' : 'Beeldmodel toevoegen'}</span>
          </label>
          {chat && !settings.chat_models.length && <p className="field-note">De GPU-server is niet bereikbaar, dus je ziet nu alleen de standaard.</p>}
        </fieldset>

        <div className="picker-detail">
          <div className="picker-head">
            <h3 translate={shown === NEW ? undefined : 'no'}>{shown === NEW ? (chat ? 'Taalmodel toevoegen' : 'Beeldmodel toevoegen') : model.label}</h3>
            {!chat && shown !== NEW && <p translate="no">{model.id}</p>}
          </div>
          {shown === NEW && chat && (
            <>
              <AddModel onTasksChange={onTasksChange} installed={settings.chat_models} onChoose={(name) => setSelected(name)} />
              <Downloads tasks={tasks} onTasksChange={onTasksChange} />
            </>
          )}
          {shown === NEW && !chat && (
            <ImageModelForm key={NEW} archs={settings.image_archs} onSaved={(next, id) => { onSettings(next); setSelected(id) }} onDeleted={deleted} />
          )}
          {shown !== NEW && chat && (
            <ChatModelForm key={shown} name={shown} settings={settings} onSaved={onSettings} onDeleted={deleted} />
          )}
          {shown !== NEW && !chat && (
            <ImageModelForm key={shown} model={model} archs={settings.image_archs} onSaved={(next) => onSettings(next)} onDeleted={deleted} />
          )}
        </div>
      </div>
    </Dialog>
  )
}

// Het taal- en beeldmodel van de student: wat er nu gebruikt wordt, Wijzigen (de pop-up) en terug naar de standaard.
function Models({ settings, onSettings, tasks, onTasksChange }) {
  const [saving, setSaving] = useState(null)  // { field, text }: "Opslaan…" of "Opgeslagen" bij het model dat je koos
  const [error, setError] = useState('')
  const [picker, setPicker] = useState(null)  // 'chat' of 'image': die pop-up staat open

  async function choose(field, value) {
    setSaving({ field, text: 'Opslaan…' })
    setError('')
    try {
      onSettings(await saveSettings({ [field]: value }))
      setSaving({ field, text: 'Opgeslagen' })
    } catch (problem) {
      setError(problem.message)
      setSaving(null)
    }
  }

  const busy = saving?.text === 'Opslaan…'
  // Altijd aanwezig, zodat een schermlezer de melding hoort; leeg neemt geen ruimte.
  const status = (field) => (
    <span className={'setting-status' + (saving?.field === field && !busy ? ' saved' : '')} role="status">{saving?.field === field ? saving.text : ''}</span>
  )
  const fallback = settings.default_chat_model
  const imageFallback = settings.image_models.find((model) => model.id === settings.default_image_model)
  // Een keuze die niet meer bestaat telt als de standaard (zo doet de backend het ook).
  const imageChoice = settings.image_models.find((model) => model.id === settings.image_model)
  // Het gekozen model kan van de GPU-server verdwenen zijn: toon het dan toch, de sparringpartner valt terug op de standaard.
  const missing = settings.chat_model && !settings.chat_models.includes(settings.chat_model)
  const backToDefault = (field, name) => (
    <button type="button" className="text-link" disabled={busy} onClick={() => choose(field, null)} title={'Terug naar ' + name}>Standaard gebruiken</button>
  )
  return (
    <>
      <div className="setting-rows">
        <SettingRow label="Taalmodel" actions={
          <button type="button" className="pill" disabled={busy} onClick={() => setPicker('chat')}
            aria-label="Taalmodel wijzigen" title="Kies, bekijk of voeg een taalmodel toe, en stel het in.">Wijzigen</button>
        }>
          <strong translate="no">{settings.chat_model ?? fallback}</strong>
          <span className="setting-meta">{settings.chat_model ? backToDefault('chat_model', fallback) : 'Standaard'}{status('chat_model')}</span>
        </SettingRow>
        <SettingRow label={<>Beeldmodel <InfoDot label="Wanneer telt het beeldmodel?"
          text="Voor beelden zonder LoRA en voor nieuwe LoRA's. Een LoRA maakt altijd beelden met het model waarop hij getraind is." /></>}
          actions={<button type="button" className="pill" disabled={busy} onClick={() => setPicker('image')}
            aria-label="Beeldmodel wijzigen" title="Kies, bekijk of voeg een beeldmodel toe, en stel het in.">Wijzigen</button>}>
          <strong translate="no">{(imageChoice ?? imageFallback).label}</strong>
          <span className="setting-meta">{imageChoice ? backToDefault('image_model', imageFallback.label) : 'Standaard'}{status('image_model')}</span>
        </SettingRow>
      </div>
      {missing && <p className="notice error" role="alert">Je taalmodel staat niet meer op de GPU-server. Je sparringpartner gebruikt nu {fallback}.</p>}
      {error && <p className="notice error" role="alert">{error}</p>}
      <Downloads tasks={tasks} onTasksChange={onTasksChange} />
      {picker && (
        <ModelPicker kind={picker} settings={settings} onSettings={onSettings} tasks={tasks} onTasksChange={onTasksChange}
          onChosen={(field) => setSaving({ field, text: 'Opgeslagen' })} onClose={() => setPicker(null)} />
      )}
    </>
  )
}

// Zolang /api/settings laadt (tot ~10 s als een GPU-server niet antwoordt): de rijen staan er al, de waarde nog niet.
function ModelsLoading({ error, onRetry }) {
  if (error) return <LoadError message={error} onRetry={onRetry} />
  return (
    <div className="setting-rows" aria-busy="true">
      {['Taalmodel', 'Beeldmodel'].map((label) => (
        <SettingRow key={label} label={label}><span className="skeleton" aria-label="Laden" /></SettingRow>
      ))}
    </div>
  )
}

const taskNames = { chat: 'Bezig: chat', train: 'Bezig: training', chat_model: 'Bezig: taalmodel downloaden' }
const serviceNames = [['imagegen', 'Beeldserver'], ['ollama', 'Ollama'], ['toolkit', 'ai-toolkit']]
const outages = {
  imagegen: 'de sparringpartner kan geen beelden maken',
  ollama: 'de sparringpartner kan niet antwoorden',
  toolkit: "LoRA's trainen kan niet",
}

// Laden mislukt: de melding met de knop om het opnieuw te proberen (tijdens het laden staat er weer 'laden…').
function LoadError({ message, onRetry }) {
  return (
    <div className="notice error" role="alert">
      <span>{message}</span>
      <button type="button" className="pill" onClick={onRetry}>Opnieuw laden</button>
    </div>
  )
}

// De GPU-servers, voor de storingsmelding (Sparringpartner) en de lijst (Geavanceerd). Een taak begint of stopt: opnieuw.
function useServers(tasks) {
  const [servers, setServers] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const busy = tasks.filter(isActive).length

  function load() {
    setLoading(true)
    setError('')
    return listServers().then(setServers).catch((problem) => setError(problem.message)).finally(() => setLoading(false))
  }
  useEffect(() => { load() }, [busy])
  return { servers, error, loading, load }
}

// Alleen wat op geen enkele GPU-server draait raakt de student (de scheduler kiest een server waar het wel draait).
function Outages({ servers, loading, load }) {
  if (!servers?.length) return null
  const down = serviceNames.filter(([key]) => servers.every((server) => !server[key]))
  const messages = down.map(([key, label]) => `${label} staat uit: ${outages[key]}.`)
  // Een chat heeft Ollama en de beeldserver op dezelfde server nodig: elk ergens aan is niet genoeg.
  if (!down.some(([key]) => key !== 'toolkit') && !servers.some((server) => server.ollama && server.imagegen)) {
    messages.push('Geen GPU-server heeft Ollama en de beeldserver allebei aan: de sparringpartner kan niet antwoorden.')
  }
  if (!messages.length) return null
  return (
    <div className="notice error" role="alert">
      <span>{messages.join(' ')}</span>
      <button type="button" className="pill" disabled={loading} onClick={load} title="Haalt de laatste controle van de GPU-server opnieuw op.">
        {loading ? 'Vernieuwen…' : 'Vernieuwen'}
      </button>
    </div>
  )
}

// Per GPU-server: welke services de scheduler bij zijn laatste check bereikte, wat er loopt en wat erop staat.
function Servers({ servers, error, loading, load }) {
  if (!servers) return error ? <LoadError message={error} onRetry={load} /> : <p className="field-note">Servers laden…</p>
  if (!servers.length) return <p className="empty-state">Geen GPU-servers ingesteld. Zet ze in <code>INFERENCE_HOSTS</code> in <code>.env</code>.</p>
  return (
    <ul className="server-list">
      {servers.map((server) => (
        <li key={server.host} className="server">
          <div className="server-head">
            <span className="server-name">
              <h4 translate="no">{server.host.replace(/^https?:\/\//, '')}</h4>
              <span className={'tag' + (server.task ? ' ollama' : '')}>{server.task ? taskNames[server.task] ?? 'Bezig' : 'Vrij'}</span>
            </span>
            <span className="server-checked">
              {server.checked_at && (
                <time className="field-note" dateTime={server.checked_at} title={new Date(server.checked_at).toLocaleString('nl-NL')}>
                  Gecontroleerd om {new Date(server.checked_at).toLocaleTimeString('nl-NL', { hour: '2-digit', minute: '2-digit' })}
                </time>
              )}
              <button type="button" className="text-link" disabled={loading} onClick={load} title="Haalt de laatste controle van de GPU-server opnieuw op.">
                {loading ? 'Vernieuwen…' : 'Vernieuwen'}
              </button>
            </span>
          </div>
          <ul className="services" aria-label="Services">
            {serviceNames.map(([key, label]) => (
              <li key={key} className={server[key] ? 'on' : 'off'}>
                <span className="dot" aria-hidden="true" />{label} <span>{server[key] ? 'aan' : 'uit'}</span>
              </li>
            ))}
          </ul>
          <div className="server-models">
            <ModelList title="Taalmodellen" models={server.chat_models} />
            <ModelList title="Beeldmodellen" models={server.image_models} />
          </div>
        </li>
      ))}
    </ul>
  )
}

function ModelList({ title, models }) {
  return (
    <div>
      <h5>{title} <span className="tabular-nums">({models.length})</span></h5>
      {models.length ? <ul translate="no">{models.map((name) => <li key={name}>{name}</li>)}</ul> : <p>Geen</p>}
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
    <>
      <div className="setting-rows">
        <SettingRow label="Ingelogd als" actions={<button type="button" className="pill" onClick={logout}>Uitloggen</button>}>
          <strong translate="no">{account.username}</strong>
        </SettingRow>
        <SettingRow label="Tweestapsverificatie" actions={
          <button type="button" className="pill" onClick={() => setOpen(account.mfa_enabled ? 'mfa-off' : 'mfa-on')}
            title={account.mfa_enabled ? undefined : 'Daarna vraagt inloggen ook om een code uit een app op je telefoon.'}>
            {account.mfa_enabled ? 'Uitzetten' : 'Aanzetten'}
          </button>
        }>
          <strong>{account.mfa_enabled ? 'Aan' : 'Uit'}</strong>
        </SettingRow>
      </div>
      <div className="danger-zone">
        <p className="account-value">Account verwijderen</p>
        <button type="button" className="pill danger-quiet" onClick={() => setOpen('delete')}>Verwijderen…</button>
      </div>
      {open === 'mfa-on' && <TwoFactorOn onClose={close} />}
      {open === 'mfa-off' && <TwoFactorOff onClose={close} />}
      {open === 'delete' && <DeleteAccount username={account.username} onClose={close} />}
    </>
  )
}

const GROUPS = [['sparringpartner', 'Sparringpartner'], ['account', 'Account'], ['geavanceerd', 'Geavanceerd']]

// section: het deel van de route na #/instellingen/. Onbekend of leeg = Sparringpartner.
export default function Settings({ account, tasks, onTasksChange, section }) {
  const shown = GROUPS.some(([key]) => key === section) ? section : GROUPS[0][0]
  const [settings, setSettings] = useState(null)
  const [error, setError] = useState('')
  const servers = useServers(tasks)
  // Klaar met een taalmodel toevoegen: de lijsten opnieuw ophalen, dan staat het nieuwe model erin.
  const added = tasks.filter((task) => task.kind === 'chat_model' && task.status === 'done').length

  function load() {
    setError('')
    getSettings().then(setSettings).catch((problem) => setError(problem.message))
  }
  useEffect(load, [added])

  return (
    <section>
      <PageHeading title="Instellingen" />
      <div className="settings-layout">
        <nav className="settings-nav" aria-label="Onderdelen">
          {GROUPS.map(([key, label]) => (
            <a key={key} href={'#/instellingen/' + key} aria-current={shown === key ? 'page' : undefined}>{label}</a>
          ))}
        </nav>
        <div className="panel settings">
          <Group id="settings-partner" title="Sparringpartner" hidden={shown !== 'sparringpartner'}>
            <Outages {...servers} />
            {settings
              ? <Models settings={settings} onSettings={setSettings} tasks={tasks} onTasksChange={onTasksChange} />
              : <ModelsLoading error={error} onRetry={load} />}
          </Group>
          <Group id="settings-account" title="Account" hidden={shown !== 'account'}>
            <AccountSettings account={account} />
          </Group>
          <Group id="settings-advanced" title="Geavanceerd" hidden={shown !== 'geavanceerd'}>
            <div className="settings-sub">
              {settings ? <SystemPrompt settings={settings} onSaved={setSettings} />
                : error ? <LoadError message={error} onRetry={load} /> : <p className="field-note">Systeemprompt laden…</p>}
            </div>
            <div className="settings-sub">
              <h3 className="settings-subhead">GPU-servers</h3>
              <Servers {...servers} />
            </div>
          </Group>
        </div>
      </div>
    </section>
  )
}
