import { defineStore } from 'pinia'

/**
 * Store de navigation : critères de la dernière recherche par type, pour les flèches précédente/suivante des fiches.
 *
 * @returns {Store} Store Pinia `navigation` : `animation_search`, `outil_search`.
 */
export const useNavigationStore = defineStore('navigation', {
  state: () => ({ animation_search: null, outil_search: null })
})
