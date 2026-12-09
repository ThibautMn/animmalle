import PrimeVue from 'primevue/config'
import Button from 'primevue/button'

/**
 * Plugin Nuxt : installe PrimeVue en mode sans style (la mise en forme est dans nos feuilles CSS) et enregistre le bouton sous le nom `PButton`.
 *
 * @param {NuxtApp} app - Application Nuxt.
 * @returns {void} Rien.
 */
export default defineNuxtPlugin((app) => {
  app.vueApp.use(PrimeVue, { unstyled: true })
  app.vueApp.component('PButton', Button)
})
