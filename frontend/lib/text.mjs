import { toPlainText } from './richtext.mjs'

// Texte sans accents ni majuscules, pour les comparaisons.
export const foldText = (text) =>
  String(text || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()

// Début d'un contenu, en texte brut sur une ligne, suivi de « … » s'il est coupé.
export function excerpt(text, length) {
  const plain = toPlainText(text).replace(/\s+/g, ' ').trim()
  return plain.length > length ? `${plain.slice(0, length)}…` : plain
}
