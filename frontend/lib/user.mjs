import { foldText } from './text.mjs'

const words = (name) =>
  String(name || '')
    .trim()
    .split(/\s+/)
    .filter(Boolean)

export const firstName = (name) => words(name)[0] || ''

// Initiales de l'avatar : les deux premiers mots du nom
export const initials = (name) =>
  words(name)
    .slice(0, 2)
    .map((word) => Array.from(word)[0].toLocaleUpperCase('fr-FR'))
    .join('')

// Noms de la forme « Prénom Nom » : tri sur le nom, puis le prénom.
export function compareByLastName(a, b) {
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

// Noms proposés pendant la saisie, sans tenir compte de la casse ni des accents.
export function matchNames(names, input, limit = 10) {
  const query = foldText(input.trim())
  return names
    .filter((name) => foldText(name).includes(query) && name !== input)
    .sort(compareByLastName)
    .slice(0, limit)
}
