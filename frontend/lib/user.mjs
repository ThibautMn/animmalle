import { foldText } from './text.mjs'

/**
 * Découpe un nom en mots.
 *
 * @param {string} name - Nom complet.
 * @returns {string[]} Les mots non vides.
 */
const words = (name) =>
  String(name || '')
    .trim()
    .split(/\s+/)
    .filter(Boolean)

/**
 * Extrait le prénom (premier mot) d'un nom.
 *
 * @param {string} name - Nom complet.
 * @returns {string} Le prénom, ou une chaîne vide.
 */
export const firstName = (name) => words(name)[0] || ''

/**
 * Calcule les initiales de l'avatar : celles des deux premiers mots du nom.
 *
 * @param {string} name - Nom complet.
 * @returns {string} Une ou deux majuscules.
 */
export const initials = (name) =>
  words(name)
    .slice(0, 2)
    .map((word) => Array.from(word)[0].toLocaleUpperCase('fr-FR'))
    .join('')

/**
 * Compare deux noms de la forme « Prénom Nom » : tri sur le nom, puis sur le prénom.
 *
 * @param {string} a - Premier nom complet.
 * @param {string} b - Second nom complet.
 * @returns {number} Négatif, nul ou positif, comme pour `Array.sort`.
 */
export function compareByLastName(a, b) {
  // Sépare un nom complet en [nom de famille, prénoms].
  const split = (full) => {
    const parts = words(full)
    return [parts.length > 1 ? parts.pop() : '', parts.join(' ')]
  }
  const [lastA, firstA] = split(a)
  const [lastB, firstB] = split(b)
  const options = { sensitivity: 'base' }
  return (
    (lastA || firstA).localeCompare(lastB || firstB, 'fr', options) ||
    firstA.localeCompare(firstB, 'fr', options)
  )
}

/**
 * Propose des noms pendant la saisie, sans tenir compte de la casse ni des accents.
 *
 * @param {string[]} names - Noms connus.
 * @param {string} input - Saisie en cours.
 * @param {number} limit - Nombre maximal de propositions.
 * @returns {string[]} Noms contenant la saisie (sauf celui déjà saisi en entier), triés par nom.
 */
export function matchNames(names, input, limit = 10) {
  const query = foldText(input.trim())
  return names
    .filter((name) => foldText(name).includes(query) && name !== input)
    .sort(compareByLastName)
    .slice(0, limit)
}
