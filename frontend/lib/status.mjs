// Statuts d'une animation, dans l'ordre d'affichage des filtres.
export const STATUSES = [
  [1, 'Validée'],
  [2, 'À valider'],
  [3, 'Brouillon'],
  [4, 'Archivée']
]
const LABELS = Object.fromEntries(STATUSES)

// `id` : numéro ou chaîne (paramètres d'URL, cases à cocher).
export const statusLabel = (id) => LABELS[id] || ''
