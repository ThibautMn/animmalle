// Garde des chemins d'API : un chemin ne peut pas sortir de l'API (URL absolue, `//`, `..`, schéma).
const SAFE_METHODS = ['GET', 'HEAD', 'OPTIONS']

// Renvoie le chemin s'il est acceptable, sinon lève une erreur (aucun appel réseau n'a alors lieu).
export function checkApiPath(path) {
  if (typeof path !== 'string' || !/^\/(?![/\\])/.test(path))
    throw new Error('Chemin d’API invalide.')
  const [pathname] = path.split(/[?#]/, 1)
  if (/[\\\u0000-\u001f]/.test(path) || pathname.includes('//'))
    throw new Error('Chemin d’API invalide.')
  let decoded = pathname
  for (let i = 0; i < 4; i++) {
    try {
      decoded = decodeURIComponent(decoded)
    } catch {
      throw new Error('Chemin d’API invalide.')
    }
    if (/[\\\u0000-\u001f]/.test(decoded) || decoded.includes('//'))
      throw new Error('Chemin d’API invalide.')
    if (decoded.split('/').some((s) => s === '.' || s === '..'))
      throw new Error('Chemin d’API invalide.')
  }
  return path
}

// URL absolue d'une ressource de l'API, après contrôle du chemin.
export const buildApiUrl = (base, path) => `${base}${checkApiPath(path)}`

// Le jeton CSRF n'est joint qu'aux méthodes non sûres.
export function csrfHeaders(method, token) {
  const unsafe = !SAFE_METHODS.includes(String(method || 'GET').toUpperCase())
  return unsafe && token ? { 'X-CSRF-Token': token } : {}
}

// Message d'erreur borné, sans balisage.
export function errorMessage(detail, limit = 300) {
  if (!detail || typeof detail.message !== 'string')
    return 'Le service est inaccessible. Réessayez.'
  let text = detail.message
  if (detail.fields) {
    try {
      text += ' — ' + JSON.stringify(detail.fields)
    } catch {}
  }
  text = text.replace(/<[^>]*>/g, '')
  return text.length > limit ? text.slice(0, limit - 1) + '…' : text
}
