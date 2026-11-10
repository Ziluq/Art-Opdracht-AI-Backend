// Backend-aansluitpunt. Houd dit contract aan bij vervanging door een API.
const databaseName = 'artlab'
const storeName = 'portfolio'

function openDatabase() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(databaseName, 1)
    request.onupgradeneeded = () => request.result.createObjectStore(storeName, { keyPath: 'id' })
    request.onsuccess = () => {
      request.result.onversionchange = () => request.result.close()
      resolve(request.result)
    }
    request.onerror = () => reject(request.error)
  })
}

async function withStore(mode, run) {
  const database = await openDatabase()
  try {
    return await new Promise((resolve, reject) => {
      const transaction = database.transaction(storeName, mode)
      const request = run(transaction.objectStore(storeName))
      transaction.oncomplete = () => resolve(request.result)
      transaction.onabort = () => reject(transaction.error ?? request.error)
    })
  } finally {
    database.close()
  }
}

export const listWorks = () => withStore('readonly', (store) => store.getAll())
export const addWork = (work) => withStore('readwrite', (store) => store.add(work))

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
