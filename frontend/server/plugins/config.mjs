import { defineNitroPlugin, useRuntimeConfig } from 'nitropack/runtime'
import { publicSettings } from '~~/lib/config.mjs'

/**
 * Plugin Nitro : lit une fois au démarrage les réglages publics du fichier de configuration central et les place dans la configuration d'exécution de chaque requête (aucun secret).
 *
 * @param {NitroApp} app - Application Nitro, dont on utilise les hooks.
 * @returns {void} Rien.
 */
export default defineNitroPlugin((app) => {
  const settings = publicSettings(useRuntimeConfig().centralConfigPath)
  app.hooks.hook('request', (event) => {
    useRuntimeConfig(event).public.apiBase = settings.apiBase
  })
})
