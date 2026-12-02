// Backend-aansluitpunt: /api/portfolio. Vite (dev) en nginx (Docker) sturen /api en /auth door naar de backend.
import { getToken, logout } from './auth.js'

// keepSession: bij 401 niet uitloggen. Voor routes die 401 geven op een fout wachtwoord of een foute code (2FA).
export async function request(url, { keepSession, ...options } = {}, failed = 'Opslaan is mislukt. Probeer het opnieuw.') {
  const token = getToken()
  const headers = token ? { ...options.headers, Authorization: 'Bearer ' + token } : options.headers
  const response = await fetch(url, { ...options, headers })
  // Sessie verlopen of account weg: terug naar het inlogscherm.
  if (response.status === 401 && token && !keepSession) logout()
  const body = await response.json().catch(() => ({}))
  if (!response.ok) throw new Error(response.status !== 401 && typeof body.detail === 'string' ? body.detail : failed)
  return body
}

export const listWorks = () => request('/api/portfolio')

export const imageTypes = ['image/jpeg', 'image/png', 'image/webp', 'image/gif', 'image/avif']
export const maxImageSize = 12 * 1024 * 1024

// Eén bestand uploaden. Zonder titel maakt de backend er de bestandsnaam van. Geeft het opgeslagen werk terug.
export async function uploadWork(file) {
  if (!imageTypes.includes(file.type)) throw new Error('Geen JPG, PNG, WebP, GIF of AVIF.')
  if (file.size > maxImageSize) throw new Error('Groter dan 12 MB.')
  const form = new FormData()
  form.append('image', file, file.name)
  return request('/api/portfolio', { method: 'POST', body: form }, 'Uploaden is mislukt.')
}

export const deleteWork = (id) =>
  request('/api/portfolio/' + id, { method: 'DELETE' }, 'Verwijderen is mislukt. Probeer het opnieuw.')
