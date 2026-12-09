// Configuration Nuxt : application monopage (sans rendu serveur), servie avec l'adresse de l'API lue dans la configuration centrale.
import { fileURLToPath } from 'node:url'
import { configPath } from './lib/config.mjs'

export default defineNuxtConfig({
  compatibilityDate: '2026-11-05',
  ssr: false,
  devtools: { enabled: false },
  nitro: {
    externals: {
      inline: [fileURLToPath(new URL('./lib/config.mjs', import.meta.url))]
    }
  },
  modules: ['@pinia/nuxt'],
  hooks: {
    // Le scanneur d'imports prend l'option `actions` des stores pour un export : on l'écarte.
    'imports:extend'(imports) {
      for (let i = imports.length - 1; i >= 0; i--) {
        if (imports[i].name === 'actions') imports.splice(i, 1)
      }
    }
  },
  css: ['primeicons/primeicons.css', '~/assets/main.css'],
  runtimeConfig: { centralConfigPath: configPath, public: { apiBase: '' } },
  app: {
    head: {
      title: 'Anim’Malle',
      link: [{ rel: 'icon', type: 'image/png', href: '/favicon.png' }],
      htmlAttrs: { lang: 'fr' },
      meta: [
        {
          name: 'description',
          content: 'Les ressources pédagogiques du Parc national des Cévennes'
        }
      ]
    }
  }
})
