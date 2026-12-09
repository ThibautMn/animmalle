import { ofetch } from 'ofetch'
import { checkApiPath, csrfHeaders, errorMessage } from '~~/lib/api-guard.mjs'
import { useSessionStore } from '~/stores/session'

/**
 * Fournit la fonction d'appel de l'API : chemin contrôlé, cookies de session, jeton CSRF, déconnexion locale sur 401 et erreurs normalisées.
 *
 * @returns {(path: string, options?: object) => Promise<any>} Fonction qui appelle l'API (`path` : chemin relatif ; `options` : options ofetch) et renvoie le corps de la réponse ; elle lève une erreur portant `message` et `status`.
 */
export function useApi() {
  const session = useSessionStore()
  const config = useRuntimeConfig()
  return async (path, options = {}) => {
    checkApiPath(path)
    try {
      return await ofetch(path, {
        baseURL: config.public.apiBase,
        credentials: 'include',
        retry: 0,
        ...options,
        headers: {
          ...csrfHeaders(options.method, session.csrf_token),
          ...options.headers
        }
      })
    } catch (error) {
      if (error.status === 401 && path !== '/auth/login') session.clear()
      let data = error.data
      if (typeof Blob !== 'undefined' && data instanceof Blob) {
        try {
          data = JSON.parse(await data.text())
        } catch {
          data = null
        }
      }
      const detail = data?.error
      throw Object.assign(new Error(errorMessage(detail)), {
        status: error.status
      })
    }
  }
}
