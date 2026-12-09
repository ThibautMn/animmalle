// Statuts d'une animation, dans l'ordre d'affichage des filtres : [identifiant, libellé].
export const STATUSES = [
  [1, 'Validée'],
  [2, 'À valider'],
  [3, 'Brouillon'],
  [4, 'Archivée']
]
// Libellés des statuts, par identifiant.
const LABELS = Object.fromEntries(STATUSES)

/**
 * Donne le libellé d'un statut.
 *
 * @param {number | string} id - Identifiant, numérique ou texte (paramètres d'URL, cases à cocher).
 * @returns {string} Le libellé, ou une chaîne vide si le statut est inconnu.
 */
export const statusLabel = (id) => LABELS[id] || ''
