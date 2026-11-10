// Backend-aansluitpunt: LoRA’s trainen, beelden maken en chatten. Alles wat een GPU nodig heeft, wordt een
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

export const listGenerations = () => request('/api/generations')
export const generate = ({ loraId, prompt, seed }) =>
  request('/api/generations', send('POST', { lora_id: loraId, prompt, seed }), 'Het beeld kon niet in de wachtrij worden gezet. Probeer het opnieuw.')
export const deleteGeneration = (id) =>
  request('/api/generations/' + id, { method: 'DELETE' }, 'Verwijderen is mislukt. Probeer het opnieuw.')

export const askChat = ({ messages, workIds }) =>
  request('/api/chat', send('POST', { messages, work_ids: workIds }), 'Je vraag kon niet worden verstuurd. Probeer het opnieuw.')
