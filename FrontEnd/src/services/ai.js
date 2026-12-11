// Backend-aansluitpunt: LoRA’s trainen en sparren met de sparringpartner. Alles wat een GPU nodig heeft, wordt een
// taak in de wachtrij (POST geeft meteen een taak terug); de stand staat in GET /api/tasks.
import { request } from './portfolio.js'

const send = (method, body) => ({ method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })

export const trainableImage = (work) => /\.(jpg|png|webp)$/.test(work.image ?? '')
export const minWorks = 3
export const maxWorks = 30

export const listTasks = () => request('/api/tasks')
export const cancelTask = (id) =>
  request('/api/tasks/' + id, { method: 'DELETE' }, 'Annuleren is mislukt. Probeer het opnieuw.')

export const startTraining = (name, workIds) =>
  request('/api/trainings', send('POST', { name, work_ids: workIds }), 'De training kon niet worden gestart. Probeer het opnieuw.')

export const listLoras = () => request('/api/loras')
export const renameLora = (id, name) =>
  request('/api/loras/' + id, send('PATCH', { name }), 'Hernoemen is mislukt. Probeer het opnieuw.')
export const deleteLora = (id) =>
  request('/api/loras/' + id, { method: 'DELETE' }, 'Verwijderen is mislukt. Probeer het opnieuw.')

// Instellingen: welk taal- en beeldmodel de sparringpartner gebruikt (null = de standaard). Alleen wat je meestuurt verandert.
export const getSettings = () => request('/api/settings', {}, 'Instellingen laden lukt nu niet.')
export const saveSettings = (changes) =>
  request('/api/settings', send('PUT', changes), 'Opslaan is mislukt. Probeer het opnieuw.')
// Een taalmodel toevoegen wordt een taak in de wachtrij; daarna staat het voor iedereen in de lijst.
export const addChatModel = (name) =>
  request('/api/settings/chat-models', send('POST', { name }), 'Toevoegen is mislukt. Probeer het opnieuw.')
// Bestaat dit model op Ollama of Hugging Face, en ziet het beelden en gebruikt het tools? Downloadt niets.
// Eigen Ollama-opties voor een taalmodel (niet voor de standaard), en een taalmodel van de GPU-server halen.
// Een naam kan / bevatten (hf.co/gebruiker/repo): elk deel apart coderen, de backend leest het hele pad.
const modelPath = (name) => name.split('/').map(encodeURIComponent).join('/')
const chatModelUrl = (name) => '/api/settings/chat-models/' + modelPath(name)
export const saveChatOptions = (name, options) =>
  request(chatModelUrl(name) + '/options', send('PUT', options), 'Opslaan is mislukt. Probeer het opnieuw.')
export const deleteChatModel = (name) =>
  request(chatModelUrl(name), { method: 'DELETE' }, 'Verwijderen is mislukt. Probeer het opnieuw.')
// Beeldmodellen: een Hugging Face-repo met instellingen voor beelden maken en LoRA's trainen. Geven de nieuwe instellingen terug.
const imageModelUrl = (id) => '/api/settings/image-models/' + modelPath(id)
export const addImageModel = (id, settings) =>
  request('/api/settings/image-models', send('POST', { id, ...settings }), 'Toevoegen is mislukt. Probeer het opnieuw.')
export const saveImageModel = (id, settings) =>
  request(imageModelUrl(id), send('PUT', settings), 'Opslaan is mislukt. Probeer het opnieuw.')
export const resetImageModel = (id) =>
  request(imageModelUrl(id) + '/reset', { method: 'POST' }, 'Terugzetten is mislukt. Probeer het opnieuw.')
export const deleteImageModel = (id) =>
  request(imageModelUrl(id), { method: 'DELETE' }, 'Verwijderen is mislukt. Probeer het opnieuw.')
export const checkChatModel = (name, signal) =>
  request('/api/settings/chat-models/check?name=' + encodeURIComponent(name), { signal }, 'Controleren lukt nu niet. Toevoegen kan wel.')
// De GPU-servers: welke services aan staan, wat er loopt en welke modellen erop staan.
export const listServers = () => request('/api/servers', {}, 'De GPU-servers laden lukt nu niet.')

// Gesprekken met de sparringpartner. Een bericht wordt een chattaak; het antwoord staat daarna in het gesprek.
export const listConversations = () => request('/api/conversations')
export const getConversation = (id) => request('/api/conversations/' + id)
export const createConversation = (loraId) =>
  request('/api/conversations', send('POST', { lora_id: loraId }), 'Het gesprek kon niet worden gestart. Probeer het opnieuw.')
export const sendMessage = (id, content) =>
  request('/api/conversations/' + id + '/messages', send('POST', { content }), 'Je bericht kon niet worden verstuurd. Probeer het opnieuw.')
export const retryMessage = (id) =>
  request('/api/conversations/' + id + '/retry', { method: 'POST' }, 'Opnieuw proberen is mislukt. Probeer het later opnieuw.')
export const deleteConversation = (id) =>
  request('/api/conversations/' + id, { method: 'DELETE' }, 'Verwijderen is mislukt. Probeer het opnieuw.')
