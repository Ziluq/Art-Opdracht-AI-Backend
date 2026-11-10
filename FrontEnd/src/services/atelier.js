// Demo-chat. Vervang door een aanroep naar het lokale model (Ollama).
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
