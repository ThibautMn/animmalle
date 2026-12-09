import { defineStore } from 'pinia'

// Requête de chargement en cours, partagée entre les appels simultanés.
let pending = null
/**
 * Store du thésaurus partagé.
 * `load()` ne refait la requête que si rien n'est en cache ; `load({ force: true })` recharge (après une modification du thésaurus).
 * `version` sert à invalider l'affichage des pictogrammes.
 *
 * @returns {Store} Store Pinia `catalog` : `items`, `loaded`, `version`, actions `load` et `bumpPictoVersion`.
 */
export const useCatalogStore = defineStore('catalog', {
  state: () => ({ items: [], loaded: false, version: 0 }),
  actions: {
    /**
     * Charge le thésaurus depuis l'API, en partageant la requête déjà en cours.
     *
     * @param {{ force?: boolean }} options - `force` : recharger même si le cache est rempli.
     * @returns {Promise<void>} Rien ; `items` est rempli.
     */
    async load({ force = false } = {}) {
      if (this.loaded && !force) return
      if (pending) return pending
      const api = useApi()
      pending = api('/thesaurus')
        .then((data) => {
          this.items = data.items
          this.loaded = true
        })
        .finally(() => {
          pending = null
        })
      return pending
    },
    /**
     * Incrémente la version pour forcer le rechargement des pictogrammes.
     *
     * @returns {void} Rien.
     */
    bumpPictoVersion() {
      this.version++
    }
  }
})
