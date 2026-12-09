// Garde des chemins d'API : un chemin ne peut pas sortir de l'API (URL absolue, `//`, `..`, schéma).
// Méthodes HTTP qui ne modifient rien : elles n'ont pas besoin du jeton CSRF.
const SAFE_METHODS = ['GET', 'HEAD', 'OPTIONS']

/**
 * Contrôle qu'un chemin d'API reste dans l'API (pas d'URL absolue, de `//`, de `..`, de schéma ni de caractère de contrôle, même encodés).
 *
 * @param {string} path - Chemin relatif commençant par `/`, avec éventuellement une requête ou un fragment.
 * @returns {string} Le chemin inchangé s'il est acceptable ; sinon une erreur est levée avant tout appel réseau.
 */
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

/**
 * Construit l'URL absolue d'une ressource de l'API, après contrôle du chemin.
 *
 * @param {string} base - Origine et préfixe de l'API (par exemple `https://hote/api`).
 * @param {string} path - Chemin relatif de la ressource.
 * @returns {string} L'URL complète.
 */
export const buildApiUrl = (base, path) => `${base}${checkApiPath(path)}`

/**
 * Prépare l'en-tête CSRF : le jeton n'est joint qu'aux méthodes non sûres.
 *
 * @param {string | undefined} method - Méthode HTTP de la requête (GET par défaut).
 * @param {string | null} token - Jeton CSRF de la session, s'il existe.
 * @returns {object} `{ 'X-CSRF-Token': jeton }` ou un objet vide.
 */
export function csrfHeaders(method, token) {
  const unsafe = !SAFE_METHODS.includes(String(method || 'GET').toUpperCase())
  return unsafe && token ? { 'X-CSRF-Token': token } : {}
}

/**
 * Construit un message d'erreur lisible, borné et sans balisage, à partir de la réponse d'erreur de l'API.
 *
 * @param {object | undefined} detail - Corps `error` de la réponse : `{ message, fields? }`.
 * @param {number} limit - Longueur maximale du message (300 par défaut).
 * @returns {string} Le message à afficher ; un message générique si la réponse est inexploitable.
 */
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
