import { toPlainText } from './richtext.mjs'

/**
 * Retire accents et majuscules d'un texte, pour les comparaisons.
 *
 * @param {string} text - Texte d'origine.
 * @returns {string} Texte replié.
 */
export const foldText = (text) =>
  String(text || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()

/**
 * Extrait le début d'un contenu, en texte brut sur une ligne.
 *
 * @param {string} text - Texte brut ou HTML.
 * @param {number} length - Nombre maximal de caractères.
 * @returns {string} Le début du texte, suivi de « … » s'il est coupé.
 */
export function excerpt(text, length) {
  const plain = toPlainText(text).replace(/\s+/g, ' ').trim()
  return plain.length > length ? `${plain.slice(0, length)}…` : plain
}
