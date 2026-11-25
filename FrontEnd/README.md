# ArtLab · Fontys Kunst & Design

ArtLab is een portfolio met een AI-sparringpartner voor studenten. Het project gebruikt React, Vite en Tailwind CSS. De schermen en voorbeeldwerken komen uit het ArtLab-ontwerp in Figma. De blauwe introductie, horizontale navigatie en beeldgerichte galerij zijn geïnspireerd op Dustfolio.

## Lokaal starten

Vereist Node.js 20.19+ binnen de 20-reeks, of Node.js 22.12 of nieuwer, en npm. Pak de ZIP uit en open in je terminal de map `ArtLab`.

```sh
npm ci
npm run dev
```

Open **http://localhost:5173**. `npm install` werkt ook. Voor de eerste installatie is internettoegang nodig. Tijdens gebruik blijven afbeeldingen, lettertypen en demofuncties lokaal. Gebruik hetzelfde adres en browserprofiel als je eerder opgeslagen werk wilt terugzien.

## Productieversie

```sh
npm run build
npm run preview
```

Open opnieuw **http://localhost:5173**. Stop de ontwikkelserver eerst als die nog op poort 5173 draait. De map `dist/` kan via een statische webserver worden geserveerd. De app gebruikt hash-routes, dus de server heeft geen route-omleiding nodig.

## Demo in een paar minuten

1. Log in en kies **Werk toevoegen**, of sleep afbeeldingen op het portfolio. Kies er gerust veel tegelijk;
   een titel is niet nodig (de bestandsnaam wordt de titel). JPG, PNG, WebP, GIF en AVIF tot 12 MB.
   Klik op een werk om het groot te bekijken; **Selecteer** om werken te verwijderen.
2. Kies onder **Mijn LoRA’s** (onderaan het portfolio) 3 tot 30 werken en start een training (20–30 minuten).
3. Kies **✦ Spar hierover** bij de LoRA, of open **Sparringpartner**. Begin met een werkvorm
   (patronen, uitvergroten, met en zonder LoRA, ruimte, een idee) of typ zelf een vraag.
4. De sparringpartner antwoordt met beelden uit je portfolio of beelden die hij maakt, naast elkaar.
   **Hoe kwam dit tot stand?** toont prompt, seed en sterktes. **Dat herken ik niet** laat hem doorvragen.

## Gegevens en integratiepunten

- `src/services/portfolio.js` — `request()` (Bearer-token, uitloggen bij 401), `listWorks()`, `uploadWork(file)`, `deleteWork()`.
- `src/services/ai.js` — wachtrij, trainingen, LoRA’s en gesprekken (`listConversations`, `getConversation`,
  `createConversation`, `sendMessage`, `deleteConversation`). Een bericht wordt een `chat`-taak in de GPU-wachtrij;
  `App.jsx` pollt `GET /api/tasks` en `pages/Sparring.jsx` laadt het gesprek opnieuw als de taak klaar is.
- Alles staat op de backend (Postgres en `data/portfolio/`). Alleen het sessietoken staat in `localStorage`.

## Ontwerpreferenties

- [ArtLab in Figma](https://www.figma.com/design/HvngDjLtyThYQ50ZBfTrBP/Untitled?node-id=1-2)
- [Dustfolio](https://www.dustfolio.com/nl)
