// Registre d'URL « blob: » par clé : l'ancienne URL d'une clé est révoquée à son remplacement.
// Après dispose(), plus aucune URL n'est créée (réponse arrivée après la fermeture).
export function createObjectUrls(urls = {}, api = URL) {
  let disposed = false
  function revoke(key) {
    if (!(key in urls)) return
    api.revokeObjectURL(urls[key])
    delete urls[key]
  }
  function set(key, blob) {
    revoke(key)
    if (blob && !disposed) urls[key] = api.createObjectURL(blob)
    return urls[key] || ''
  }
  function clear() {
    Object.keys(urls).forEach(revoke)
  }
  function dispose() {
    disposed = true
    clear()
  }
  return { urls, set, revoke, clear, dispose }
}
