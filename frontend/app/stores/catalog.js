import { defineStore } from 'pinia'

// Thésaurus partagé. `load()` ne refait la requête que si rien n'est en cache ;
// `load({ force: true })` recharge (après une modification du thésaurus).
// `version` sert à invalider l'affichage des pictogrammes.
let pending = null
export const useCatalogStore = defineStore('catalog', {
  state: () => ({ items: [], loaded: false, version: 0 }),
  actions: {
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
    bumpPictoVersion() {
      this.version++
    }
  }
})
