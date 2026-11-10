# ArtLab · Fontys Kunst & Design

ArtLab is een lokale portfolio- en atelierdemo voor studenten. Het project gebruikt React, Vite en Tailwind CSS. De schermen en voorbeeldwerken komen uit het ArtLab-ontwerp in Figma. De blauwe introductie, horizontale navigatie en beeldgerichte galerij zijn geïnspireerd op Dustfolio.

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

1. Kies **Werk toevoegen**, geef een titel en medium op en selecteer een lokale afbeelding. JPG, PNG, WebP, GIF en AVIF tot 12 MB worden ondersteund. Voeg optioneel een beschrijving en thema’s toe.
2. Kies **Bewaar werk**. Het detail opent meteen. Ververs de pagina om de lokale opslag te demonstreren.
3. Kies **Bespreek met AI**. Je werk verschijnt als referentie. Vraag bijvoorbeeld “Hoe kan ik meer contrast toevoegen?” om een voorbeeldreactie te krijgen.
4. Kies **Genereer kunstwerk**. ArtLab maakt lokaal een geometrische compositie met kleuren uit je referentiewerk. Je kunt een variant maken en het resultaat als PNG downloaden.
5. Open **Inspiratie**. Filter bijvoorbeeld op **Fotografie**, zoek op titel of bewaar een kaart. **Start uitdaging** opent een gesprek over de materiaalopdracht.

## Lokale gegevens en integratiepunten

- `src/services/portfolio.js` biedt `listWorks()` en `addWork(work)`. Die lezen en schrijven nu in IndexedDB. Een werk heeft `id`, `title`, `medium`, `date` (ISO), `description`, `tags` en `image` (nu een lokale data-URL). Bij een backend kan deze module de opslag en het uploaden overnemen en een permanente afbeeldings-URL teruggeven. Voorbeeldwerken in `src/data.js` hebben een `palette` in plaats van `image`.
- `src/services/atelier.js` bevat de asynchrone adapters `discussWork({ message, references })` → antwoordtekst en `generateArtwork({ references, variation })` → `{ image, title }`. Hier kan het team later een lokaal AI-model aansluiten. De huidige chat kiest voorbeeldreacties op basis van trefwoorden en titels. De generatie gebruikt Canvas en de kleuren uit geselecteerd werk.
- Favoriete inspiratie wordt per browserprofiel in `localStorage` bewaard. Chat en het generatieresultaat blijven beschikbaar zolang het betreffende Atelier-scherm open is. Download het PNG-bestand als je het resultaat wilt bewaren.
- Een kopie van de projectmap bevat de broncode en voorbeeldwerken. Zelf toegevoegd werk blijft in het browserprofiel waarin het is opgeslagen.

## Ontwerpreferenties

- [ArtLab in Figma](https://www.figma.com/design/HvngDjLtyThYQ50ZBfTrBP/Untitled?node-id=1-2)
- [Dustfolio](https://www.dustfolio.com/nl)
