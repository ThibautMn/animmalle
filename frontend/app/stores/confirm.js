import { defineStore } from 'pinia'

// Résolveur de la demande en cours.
// Il n'est pas réactif : il reste hors de l'état.
let resolver = null
/**
 * Store de la fenêtre de confirmation.
 *
 * @returns {Store} Store Pinia `confirm` : `open`, `message`, actions `ask` et `answer`.
 */
export const useConfirmStore = defineStore('confirm', {
  state: () => ({ open: false, message: '' }),
  actions: {
    /**
     * Ouvre la fenêtre de confirmation ; une demande déjà ouverte est refusée.
     *
     * @param {string} message - Question posée à l'utilisateur.
     * @returns {Promise<boolean>} Résolue à vrai (valider) ou faux (annuler).
     */
    ask(message) {
      resolver?.(false)
      this.open = true
      this.message = message
      return new Promise((resolve) => {
        resolver = resolve
      })
    },
    /**
     * Referme la fenêtre et transmet la réponse.
     *
     * @param {boolean} value - Vrai pour valider, faux pour annuler.
     * @returns {void} Rien.
     */
    answer(value) {
      this.open = false
      this.message = ''
      resolver?.(value)
      resolver = null
    }
  }
})
