// Backend-aansluitpunt: /auth. Het sessietoken (geldig tot 1 uur na het laatste gebruik) staat in localStorage en gaat als Bearer-header mee.
import { request } from './portfolio.js'

const KEY = 'artlab-token'

export function getToken() {
  try { return localStorage.getItem(KEY) } catch { return null }
}

function setToken(token) {
  try { localStorage.setItem(KEY, token) } catch { /* privévenster: alleen deze sessie ingelogd */ }
}

export function logout() {
  try { localStorage.removeItem(KEY) } catch { /* niets te wissen */ }
  window.location.reload()
}

const send = (body) => ({ method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export async function login({ username, password, code }) {
  const body = await request('/auth/login', send({ username, password, code: code || null }),
    'Inloggen is mislukt. Controleer je gebruikersnaam en wachtwoord.')
  setToken(body.access_token)
}

export async function register({ username, password }) {
  await request('/auth/register', send({ username, password }),
    'Gebruik 3 tot 50 letters, cijfers of _ . - als naam en minstens 8 tekens als wachtwoord.')
  await login({ username, password })
}

export const me = () => request('/auth/me')

// Tweestapsverificatie. Een fout wachtwoord of een foute code geeft 401: dat is hier geen verlopen sessie.
const check = (path, body, failed) => request('/auth' + path, { ...send(body), keepSession: true }, failed)
// Geeft { secret, provisioning_uri, qr (data-URL), expires_in }. De sleutel is 10 minuten geldig.
export const setupTwoFactor = (password) => check('/2fa/setup?format=json', { password }, 'Je wachtwoord klopt niet.')
// Geeft { recovery_codes }. Daarna zijn alle sessies verlopen: opnieuw inloggen.
export const confirmTwoFactor = (password, code) =>
  check('/2fa/confirm', { password, code }, 'De code klopt niet. Typ de nieuwste code uit je app.')
export const disableTwoFactor = (password, code) =>
  check('/2fa/disable', { password, code }, 'Je wachtwoord of de code klopt niet.')
export const deleteAccount = () => request('/auth/me', { method: 'DELETE' }, 'Verwijderen is mislukt. Probeer het opnieuw.')

// Een <img> kan geen header sturen; de backend accepteert het token daarom ook als ?token=.
export function imageUrl(url) {
  const token = getToken()
  return url?.startsWith('/api/') && token ? url + '?token=' + encodeURIComponent(token) : url
}
