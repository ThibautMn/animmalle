// Garde du flux OpenID Connect : adresse de redirection, chemin de retour, adresse de /oidc.

// Chemin interne de retour après connexion ; tout le reste ramène à l'accueil.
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

// Adresse d'autorisation acceptable : https (http seulement si le backend l'autorise pour le
// développement) et origine identique à celle annoncée par /auth/oidc/config.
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
