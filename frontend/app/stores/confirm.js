import { defineStore } from 'pinia'

// Fenêtre de confirmation : `ask` retourne une promesse résolue à true (valider) ou false (annuler).
// Le résolveur n'est pas réactif : il reste hors de l'état.
let resolver = null
export const useConfirmStore = defineStore('confirm', {
  state: () => ({ open: false, message: '' }),
  actions: {
    ask(message) {
      resolver?.(false)
      this.open = true
      this.message = message
      return new Promise((resolve) => {
        resolver = resolve
      })
    },
    answer(value) {
      this.open = false
      this.message = ''
      resolver?.(value)
      resolver = null
    }
  }
})
