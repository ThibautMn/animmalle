import { defineStore } from 'pinia'

export const useSessionStore = defineStore('session', {
  state: () => ({
    user: null,
    role: null,
    is_admin: false,
    can_edit_thesaurus: false,
    csrf_token: '',
    ready: false
  }),
  getters: {
    // Un visiteur consulte et télécharge ; le serveur refuse de toute façon ses écritures.
    canWrite: (state) => state.role !== 'visiteur'
  },
  actions: {
    apply(data) {
      this.user = data.user
      this.role = data.role
      this.is_admin = data.is_admin
      this.can_edit_thesaurus = data.can_edit_thesaurus
      this.csrf_token = data.csrf_token
      this.ready = true
    },
    clear() {
      this.$reset()
    }
  }
})
