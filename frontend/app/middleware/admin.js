import { useSessionStore } from '~/stores/session'
import { canAdminister } from '~~/lib/access.mjs'

/**
 * Garde de route de l'administration : ramène à l'accueil si la session connue n'a pas le droit d'administrer.
 * Ergonomie uniquement : le serveur reste seul juge. Avant le chargement de la session (premier affichage), la page n'est montée qu'une fois la session connue et se garde elle-même.
 *
 * @returns {RouteLocation | undefined} Une redirection vers `/`, ou rien pour laisser passer.
 */
export default defineNuxtRouteMiddleware(() => {
  const session = useSessionStore()
  if (session.ready && !canAdminister(session)) return navigateTo('/')
})
