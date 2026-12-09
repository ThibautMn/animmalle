/**
 * Construit l'adresse de la fiche d'une ressource.
 *
 * @param {string} kind - 'animation', 'outil' ou 'media'.
 * @param {number | string} id - Identifiant de la fiche, ou « nouveau ».
 * @param {{ edit?: boolean }} options - `edit` : ouvrir directement en édition.
 * @returns {string} Adresse de la page, avec sa requête éventuelle.
 */
export function resourcePath(kind, id, { edit = false } = {}) {
  const path = `/${kind === 'animation' ? 'animations' : 'materials'}/${id}`
  const query = [kind === 'outil' && 'kind=outil', edit && 'edit=1']
    .filter(Boolean)
    .join('&')
  return query ? `${path}?${query}` : path
}

/**
 * Construit le chemin d'API de l'image d'une bannière.
 *
 * @param {string} name - Nom de la bannière.
 * @returns {string} Chemin d'API, nom encodé.
 */
export const bannerImagePath = (name) =>
  `/banners/${encodeURIComponent(name)}/image`

/**
 * Vérifie un identifiant de fiche accepté dans l'adresse : entier positif ou « nouveau ».
 *
 * @param {any} value - Valeur lue dans l'adresse.
 * @returns {boolean} Vrai si l'identifiant est acceptable.
 */
export const isResourceId = (value) =>
  typeof value === 'string' && /^(?:[1-9][0-9]{0,9}|nouveau)$/.test(value)

/**
 * Vérifie un identifiant de fiche animation : chaîne alphanumérique de 40 caractères au plus (hexadécimal généré par le backend, ou ancien identifiant) ou « nouveau ».
 *
 * @param {any} value - Valeur lue dans l'adresse.
 * @returns {boolean} Vrai si l'identifiant est acceptable.
 */
export const isAnimationId = (value) =>
  typeof value === 'string' && /^[A-Za-z0-9_-]{1,40}$/.test(value)

/**
 * Vérifie le nom d'une page éditoriale (même motif que le backend).
 *
 * @param {any} value - Valeur lue dans l'adresse.
 * @returns {boolean} Vrai si le nom est acceptable.
 */
export const isPageName = (value) =>
  typeof value === 'string' && /^[a-zA-Z0-9_-]{1,80}$/.test(value)

/**
 * Construit un chemin d'API dont chaque segment variable est encodé.
 * Les entiers sont acceptés tels quels ; une chaîne vide, `.`, `..` ou contenant `/` ou `\` (même encodée) est refusée.
 * Le premier segment est le préfixe constant, sans `/` initial : `apiPath('animations', id, 'file')`.
 *
 * @param {Array<string | number>} ...segments - Segments du chemin, dans l'ordre.
 * @returns {string} Chemin commençant par `/` ; une erreur est levée si un segment est invalide.
 */
export function apiPath(...segments) {
  if (!segments.length) throw new Error('Chemin d’API invalide.')
  return (
    '/' +
    segments
      .map((segment) => {
        if (typeof segment === 'number') {
          if (!Number.isInteger(segment) || segment < 0)
            throw new Error('Identifiant invalide.')
          return String(segment)
        }
        if (typeof segment !== 'string') throw new Error('Segment invalide.')
        let decoded = segment
        try {
          for (let i = 0; i < 3; i++) decoded = decodeURIComponent(decoded)
        } catch {
          throw new Error('Segment invalide.')
        }
        if (
          !decoded ||
          decoded === '.' ||
          decoded === '..' ||
          /[/\\\u0000-\u001f]/.test(decoded)
        )
          throw new Error('Segment invalide.')
        return encodeURIComponent(segment)
      })
      .join('/')
  )
}
