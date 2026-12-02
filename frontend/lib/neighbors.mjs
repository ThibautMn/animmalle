// Fiches précédente et suivante dans la dernière recherche. `criteria` est une référence :
// si la fiche n'y figure pas, elle est vidée et l'on revient à la liste complète.
export async function findNeighbors(fetchNeighbors, criteria) {
  let result = await fetchNeighbors(criteria.value || {})
  if (!result.found && criteria.value) {
    criteria.value = null
    result = await fetchNeighbors({})
  }
  return result.found ? result : null
}
