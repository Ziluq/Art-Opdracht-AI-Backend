// Backend-aansluitpunt: /api/portfolio. Vite (dev) en nginx (Docker) sturen /api en /auth door naar de backend.
import { getToken, imageUrl, logout } from './auth.js'

export async function request(url, options = {}, failed = 'Opslaan is mislukt. Probeer het opnieuw.') {
  const token = getToken()
  const headers = token ? { ...options.headers, Authorization: 'Bearer ' + token } : options.headers
  const response = await fetch(url, { ...options, headers })
  // Sessie verlopen of account weg: terug naar het inlogscherm.
  if (response.status === 401 && token) logout()
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(typeof body.detail === 'string' ? body.detail : failed)
  return body
}

export const listWorks = () => request('/api/portfolio')

// Geeft het opgeslagen werk terug, met id, date en een permanente image-URL van de backend.
export async function addWork({ image, tags = [], ...fields }) {
  const form = new FormData()
  for (const [key, value] of Object.entries(fields)) form.append(key, value)
  tags.forEach((tag) => form.append('tags', tag))
  form.append('image', await (await fetch(imageUrl(image))).blob())
  return request('/api/portfolio', { method: 'POST', body: form })
}

export const deleteWork = (id) =>
  request('/api/portfolio/' + id, { method: 'DELETE' }, 'Verwijderen is mislukt. Probeer het opnieuw.')

export const imageTypes = ['image/jpeg', 'image/png', 'image/webp', 'image/gif', 'image/avif']
export const maxImageSize = 12 * 1024 * 1024

export async function readLocalImage(file) {
  if (!imageTypes.includes(file.type)) throw new Error('Kies een JPG, PNG, WebP, GIF of AVIF.')
  if (file.size > maxImageSize) throw new Error('Kies een afbeelding van maximaal 12 MB.')

  const source = await new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(reader.result)
    reader.onerror = () => reject(new Error('De afbeelding kon niet worden gelezen.'))
    reader.readAsDataURL(file)
  })
  const image = new Image()
  image.src = source
  try {
    await image.decode()
  } catch {
    throw new Error('De afbeelding kan niet worden geopend. Probeer een ander bestand.')
  }
  return source
}
