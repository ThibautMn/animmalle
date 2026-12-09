import { defineStore } from 'pinia'

/**
 * Store de la session : utilisateur connecté, rôle, droits et jeton CSRF renvoyés par le serveur.
 *
 * @returns {Store} Store Pinia `session` : états, getter `canWrite`, actions `apply` et `clear`.
 */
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
    /**
     * Enregistre la session renvoyée par le serveur.
     *
     * @param {object} data - Réponse de la session : user, role, is_admin, can_edit_thesaurus, csrf_token.
     * @returns {void} Rien ; `ready` passe à vrai.
     */
    apply(data) {
      this.user = data.user
      this.role = data.role
      this.is_admin = data.is_admin
      this.can_edit_thesaurus = data.can_edit_thesaurus
      this.csrf_token = data.csrf_token
      this.ready = true
    },
    /**
     * Efface la session (déconnexion locale).
     *
     * @returns {void} Rien.
     */
    clear() {
      this.$reset()
    }
  }
})
