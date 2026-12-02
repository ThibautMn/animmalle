import { findNeighbors } from '../../lib/neighbors.mjs'

// `stateKey` désigne les critères de la dernière recherche ('animation_search', 'outil_search').
export function useNeighbors(path, stateKey) {
  const api = useApi()
  const criteria = useState(stateKey, () => null)
  const neighbors = ref(null)
  async function loadNeighbors() {
    try {
      neighbors.value = await findNeighbors(
        (query) => api(`${path}/neighbors`, { query, retry: 0 }),
        criteria
      )
    } catch {
      neighbors.value = null
    }
  }
  return { neighbors, loadNeighbors }
}
