import { palettes } from '../data.js'

// AI-aansluitpunt. Vervang deze functies door aanroepen naar het lokale model.
export async function discussWork({ message, references }) {
  const question = message.toLocaleLowerCase('nl')
  const subject = references.length
    ? 'Neem “' + references.map((work) => work.title).join('” en “') + '” als vertrekpunt.'
    : 'Kies één werk als vertrekpunt.'
  if (/kleur|contrast|palet|licht/.test(question)) {
    return subject + ' Maak drie varianten met hetzelfde beeld. Wissel per versie één accentkleur of lichtwaarde en kijk waar je blik als eerste naartoe gaat.'
  }
  if (/vorm|compositie|ritme|balans/.test(question)) {
    return subject + ' Maak een uitsnede in drie verschillende verhoudingen. Welke versie geeft de belangrijkste vorm genoeg ademruimte?'
  }
  if (/materiaal|techniek|mixed|laag|uitdaging/.test(question)) {
    return subject + ' Combineer een glad en een ruw materiaal in een kleine studie. Laat beide materialen elkaar op één plek overlappen en beschrijf wat er verandert.'
  }
  return subject + ' Benoem één keuze die je wilt behouden en één die je wilt onderzoeken. Maak daarna twee snelle studies waarbij je alleen die tweede keuze verandert.'
}

async function getColors(work) {
  if (!work.image) return palettes[work.palette] ?? palettes.pink
  const image = new Image()
  image.src = work.image
  await image.decode()
  const swatch = document.createElement('canvas')
  swatch.width = 3
  swatch.height = 1
  const context = swatch.getContext('2d')
  context.fillStyle = '#f6f2ea'
  context.fillRect(0, 0, 3, 1)
  context.drawImage(image, 0, 0, 3, 1)
  const { data } = context.getImageData(0, 0, 3, 1)
  return [0, 4, 8].map((index) => 'rgb(' + data.slice(index, index + 3).join(' ') + ')')
}

export async function generateArtwork({ references, variation = 0 }) {
  const colors = (await Promise.all(references.map(getColors))).flat()
  const canvas = document.createElement('canvas')
  canvas.width = 1000
  canvas.height = 660
  const context = canvas.getContext('2d')

  context.fillStyle = '#f6f2ea'
  context.fillRect(0, 0, canvas.width, canvas.height)
  const seed = references.map(({ id }) => id).join('').split('').reduce((sum, char) => sum + char.charCodeAt(0), variation * 29)
  const angle = (seed % 30 - 15) * Math.PI / 180
  const shapes = [
    [290, 330, 178, 224],
    [504, 306, 188, 184],
    [698, 400, 174, 142],
    [733, 198, 72, 74],
  ]
  shapes.forEach(([x, y, rx, ry], index) => {
    context.fillStyle = colors[(index + variation) % colors.length]
    context.beginPath()
    context.ellipse(x, y, rx, ry, angle * (index + 1), 0, 2 * Math.PI)
    context.fill()
  })
  context.strokeStyle = '#201f24'
  context.lineWidth = 3
  context.beginPath()
  context.ellipse(510, 343, 383, 184, angle, 0, 2 * Math.PI)
  context.stroke()

  return { image: canvas.toDataURL('image/png'), title: 'Kleurstudie ' + String(variation + 1).padStart(2, '0') }
}
