import { useEffect, useState } from 'react'
import { PageHeading } from '../components.jsx'
import { getSettings } from '../services/ai.js'

// Hoe de sparringpartner werkt, met de modellen die deze student nu gebruikt (uit Instellingen).
export default function Uitleg() {
  const [settings, setSettings] = useState(null)
  useEffect(() => { getSettings().then(setSettings).catch(() => setSettings(false)) }, [])

  const chatModel = settings ? settings.chat_model || settings.default_chat_model : null
  const imageId = settings ? settings.image_model || settings.default_image_model : null
  const imageModel = settings && (settings.image_models.find((m) => m.id === imageId)?.label ?? imageId)
  const show = (value) => settings === null ? 'Laden…' : settings === false ? 'Niet geladen' : value

  return (
    <section className="info-page">
      <PageHeading title="Hoe het werkt" />

      <article className="panel overview-card">
        <h2>De modellen</h2>
        <dl className="info-models">
          <div>
            <dt>Taalmodel</dt>
            <dd className="info-value">{show(chatModel)}</dd>
            <dd>Leest je vraag, ziet beelden en kiest zelf welk hulpmiddel het gebruikt: werk uit je portfolio laten zien of beelden maken. Draait lokaal op de GPU-server van de opleiding.</dd>
          </div>
          <div>
            <dt>Beeldmodel</dt>
            <dd className="info-value">{show(imageModel)}</dd>
            <dd>Maakt de beelden in het gesprek. Praat je met een LoRA, dan gebruikt het gesprek het beeldmodel waarop die LoRA getraind is.</dd>
          </div>
          <div>
            <dt>Jouw LoRA</dt>
            <dd className="info-value">Getraind op jouw werk</dd>
            <dd>Een kleine aanvulling op het beeldmodel, getraind op de werken die jij kiest. Sterkte 0 is zonder LoRA, 1 is jouw stijl, 2 vergroot hem uit.</dd>
          </div>
        </dl>
        <a className="text-link" href="#/instellingen">Ander model kiezen</a>
      </article>

      <article className="panel overview-card mt-4">
        <h2>Waarop het getraind is</h2>
        <ul className="info-list">
          <li>Het taalmodel en het beeldmodel zijn door hun makers getraind op grote verzamelingen teksten en beelden van internet. Stable Diffusion 1.5 bijvoorbeeld op beelden met bijschriften uit LAION-5B.</li>
          <li>Jouw werk zit niet in die modellen. Alleen je eigen LoRA leert van je werk, en alleen van de werken die je bij het trainen kiest.</li>
          <li>Je LoRA, je portfolio en je gesprekken staan alleen in jouw account. Verwijder je je account, dan gaan ze mee.</li>
        </ul>
      </article>

      <article className="panel overview-card mt-4">
        <h2>Zo komt een observatie tot stand</h2>
        <ol className="info-steps">
          <li><strong>Elk werk wordt één keer bekeken.</strong> De app telt de vijf meest gebruikte kleuren en het taalmodel beschrijft kleur, textuur, onderwerp en compositie, zonder oordeel.</li>
          <li><strong>Het model zoekt wat terugkomt.</strong> Het leest die beschrijvingen samen met je titels, tags en je vraag.</li>
          <li><strong>Het laat bewijs zien.</strong> Werken uit je portfolio naast elkaar, of nieuwe beelden: met en zonder je LoRA met dezelfde prompt en seed, of iets wat juist niet in je portfolio zit.</li>
          <li><strong>Het kijkt naar die beelden</strong> en antwoordt in een paar zinnen, met een open vraag aan jou.</li>
          <li><strong>Herken je het niet?</strong> Kies ‘Dat herken ik niet’. Dan verdedigt het model zich niet, maar vraagt het wat jij ziet.</li>
        </ol>
        <p className="info-note">Het model geeft geen cijfer en zegt niet of iets goed of mooi is. Het kan zich vergissen: jij beslist wat klopt.</p>
      </article>

      <article className="panel overview-card mt-4">
        <h2>Je gesprekken</h2>
        <ul className="info-list">
          <li>Alleen jij ziet je gesprekken, ook docenten niet.</li>
          <li>‘Verwijder gesprek’ haalt het gesprek weg met alle beelden die erin gemaakt zijn.</li>
        </ul>
      </article>
    </section>
  )
}
