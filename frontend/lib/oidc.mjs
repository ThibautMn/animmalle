// Garde du flux OpenID Connect : adresse de redirection, chemin de retour, adresse de /oidc.

/**
 * Valide le chemin de retour après une connexion OpenID Connect.
 *
 * @param {string} path - Chemin demandé par l'adresse.
 * @returns {string} Le chemin s'il est interne et sûr ; sinon l'accueil (`/`).
 */
export function safeReturnPath(path) {
  if (
    typeof path !== 'string' ||
    !/^\/(?![/\\])/.test(path) ||
    /[\\\u0000-\u001f\u007f]/.test(path) ||
    /^\/oidc/.test(path)
  )
    return '/'
  return path
}

/**
 * Contrôle l'adresse d'autorisation du fournisseur de connexion : https (http seulement si le backend l'autorise en développement) et origine identique à celle annoncée par `/auth/oidc/config`.
 *
 * @param {string} url - Adresse renvoyée par le backend.
 * @param {{ authorization_origin: string, allow_http: boolean }} options - Origine attendue et autorisation du http.
 * @returns {string} L'adresse normalisée ; une erreur est levée si elle est refusée.
 */
export function checkAuthorizationUrl(
  url,
  { authorization_origin, allow_http } = {}
) {
  let parsed
  try {
    parsed = new URL(url)
  } catch {
    throw new Error('Adresse du fournisseur de connexion invalide.')
  }
  const schemeOk =
    parsed.protocol === 'https:' ||
    (allow_http === true && parsed.protocol === 'http:')
  if (
    !schemeOk ||
    parsed.username ||
    parsed.password ||
    typeof authorization_origin !== 'string' ||
    parsed.origin !== authorization_origin
  )
    throw new Error('Adresse du fournisseur de connexion invalide.')
  return parsed.href
}
