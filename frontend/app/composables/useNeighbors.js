import { findNeighbors } from '~~/lib/neighbors.mjs'

/**
 * Charge les fiches précédente et suivante dans la dernière recherche.
 *
 * @param {string} path - Chemin d'API du type de fiche (par exemple `/animations`).
 * @param {string} stateKey - Clé du store de navigation qui garde les critères de la dernière recherche ('animation_search', 'outil_search').
 * @returns {{ neighbors, loadNeighbors }} `neighbors` (résultat ou null) ; `loadNeighbors()` lance le chargement, sans erreur en cas d'échec.
 */
export function useNeighbors(path, stateKey) {
  const api = useApi()
  const navigation = useNavigationStore()
  const neighbors = ref(null)
  // Charge les voisines de la fiche ; en cas d'échec, il n'y en a pas.
  async function loadNeighbors() {
    try {
      neighbors.value = await findNeighbors(
        (query) => api(`${path}/neighbors`, { query, retry: 0 }),
        toRef(navigation, stateKey)
      )
    } catch {
      neighbors.value = null
    }
  }
  return { neighbors, loadNeighbors }
}
