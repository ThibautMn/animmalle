import { useSessionStore } from '~/stores/session'
import { canAdminister } from '~~/lib/access.mjs'

// Ergonomie uniquement : le serveur reste seul juge. Avant le chargement de la session
// (premier affichage), la page n'est montée qu'une fois la session connue et se garde elle-même.
export default defineNuxtRouteMiddleware(() => {
  const session = useSessionStore()
  if (session.ready && !canAdminister(session)) return navigateTo('/')
})
