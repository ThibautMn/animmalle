/**
 * Crée un registre d'URL « blob: » par clé : l'ancienne URL d'une clé est révoquée à son remplacement.
 * Après `dispose()`, plus aucune URL n'est créée (réponse arrivée après la fermeture).
 *
 * @param {object} urls - Objet (souvent réactif) qui reçoit les URL par clé.
 * @param {object} api - Fournisseur de `createObjectURL` et `revokeObjectURL` (`URL` par défaut ; substituable en test).
 * @returns {{ urls, set, revoke, clear, dispose }} Les URL et les opérations : `set(clé, blob)` renvoie la nouvelle URL, `revoke(clé)`, `clear()`, `dispose()`.
 */
export function createObjectUrls(urls = {}, api = URL) {
  let disposed = false
  // Libère l'URL associée à une clé, si elle existe.
  function revoke(key) {
    if (!(key in urls)) return
    api.revokeObjectURL(urls[key])
    delete urls[key]
  }
  // Associe un blob à une clé (en libérant l'ancienne URL) et renvoie l'URL, ou une chaîne vide.
  function set(key, blob) {
    revoke(key)
    if (blob && !disposed) urls[key] = api.createObjectURL(blob)
    return urls[key] || ''
  }
  // Libère toutes les URL du registre.
  function clear() {
    Object.keys(urls).forEach(revoke)
  }
  // Ferme le registre : libère tout et refuse toute nouvelle URL.
  function dispose() {
    disposed = true
    clear()
  }
  return { urls, set, revoke, clear, dispose }
}
