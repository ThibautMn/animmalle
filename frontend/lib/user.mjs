const words = (name) => String(name || '').trim().split(/\s+/).filter(Boolean)

export const firstName = (name) => words(name)[0] || ''

// Initiales de l'avatar : les deux premiers mots du nom
export const initials = (name) =>
  words(name)
    .slice(0, 2)
    .map((word) => Array.from(word)[0].toLocaleUpperCase('fr-FR'))
    .join('')
