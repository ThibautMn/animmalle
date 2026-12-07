import { defineStore } from 'pinia'

// Critères de la dernière recherche par type, pour les flèches précédente/suivante des fiches.
export const useNavigationStore = defineStore('navigation', {
  state: () => ({ animation_search: null, outil_search: null })
})
