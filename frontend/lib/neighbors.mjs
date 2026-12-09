/**
 * Cherche les fiches précédente et suivante dans la dernière recherche.
 * Si la fiche ne figure pas dans cette recherche, les critères sont vidés et l'on revient à la liste complète.
 *
 * @param {Function} fetchNeighbors - Appel API recevant les critères et renvoyant `{ found, ... }`.
 * @param {{ value: object | null }} criteria - Référence vers les critères de la dernière recherche, modifiée si besoin.
 * @returns {Promise<object | null>} Le résultat avec ses voisines, ou null si la fiche est introuvable.
 */
export async function findNeighbors(fetchNeighbors, criteria) {
  let result = await fetchNeighbors(criteria.value || {})
  if (!result.found && criteria.value) {
    criteria.value = null
    result = await fetchNeighbors({})
  }
  return result.found ? result : null
}
