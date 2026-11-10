export const palettes = {
  pink: ['#f5d9e5', '#8d70d6', '#f9b9ac'],
  blue: ['#cfe4f3', '#416a83', '#d7e6bd'],
  green: ['#d8e9b5', '#ea8d78', '#d5c1e7'],
  peach: ['#f6d6b8', '#4d7e6c', '#f9d8a9'],
  lilac: ['#eae3ff', '#8d70d6', '#f9b9ac'],
  fragments: ['#f5d9e5', '#416a83', '#d7e6bd'],
}

export const seedWorks = [
  {
    id: 'vormstudie', title: 'Vormstudie #04', medium: 'Digitale illustratie', palette: 'pink',
    tags: ['Abstract', 'Kleur', 'Vorm'],
    description: 'Een experiment met balans, beweging en zachte kleurcontrasten. Ik wilde onderzoeken hoe eenvoudige vormen gevoel en ritme kunnen overbrengen.',
    date: '2026-10-28',
  },
  {
    id: 'tussenruimte', title: 'Tussenruimte', medium: 'Fotografie', palette: 'blue',
    tags: ['Fotografie', 'Compositie'],
    description: 'Een onderzoek naar de ruimte tussen twee vormen. De uitsnede bepaalt wat je blik als eerste volgt.',
    date: '2026-10-24',
  },
  {
    id: 'kleuronderzoek', title: 'Kleuronderzoek', medium: 'Mixed media', palette: 'green',
    tags: ['Kleur', 'Contrast'], description: 'Kleurvlakken in verschillende materialen. Hoe verandert een kleur door wat ernaast ligt?',
    date: '2026-10-21',
  },
  {
    id: 'licht-en-schaduw', title: 'Licht & schaduw', medium: 'Schilderkunst', palette: 'peach',
    tags: ['Licht', 'Compositie'], description: 'Een serie geschilderde studies waarin schaduw zelf een vorm wordt.',
    date: '2026-10-17',
  },
  {
    id: 'organische-vormen', title: 'Organische vormen', medium: '3D experiment', palette: 'lilac',
    tags: ['Vorm', '3D'], description: 'Zachte volumes en onverwachte overlappingen als vertrekpunt voor een ruimtelijk werk.',
    date: '2026-10-12',
  },
  {
    id: 'fragments', title: 'Fragments', medium: 'Collage', palette: 'fragments',
    tags: ['Collage', 'Vorm'], description: 'Losse beeldfragmenten samengebracht in één ritmische compositie.',
    date: '2026-10-07',
  },
]

export const inspiration = [
  { id: 'contrasten', title: 'Zachte contrasten', label: 'Kleur & compositie', subtitle: 'Kleur als gevoel', categories: ['Kleur', 'Vorm'], colors: palettes.pink, shape: 'soft' },
  { id: 'ritme', title: 'Licht & ritme', label: 'Fotografie', subtitle: 'Schaduw als vorm', categories: ['Fotografie'], colors: ['#cfe4f3', '#416a83', '#e2d5bd'], shape: 'photo' },
  { id: 'structuren', title: 'Organische structuren', label: 'Mixed media', subtitle: 'Experimenteer met lagen', categories: ['Mixed media', 'Vorm'], colors: ['#d8e9b5', '#507d66', '#f6d6b8'], shape: 'organic' },
  { id: 'letters', title: 'Letters als beeld', label: 'Typografie', subtitle: 'Spelen met typografie', categories: ['Typografie'], colors: ['#f6d6b8', '#c96d57', '#fff0da'], shape: 'type' },
]
