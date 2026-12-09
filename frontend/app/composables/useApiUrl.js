import { buildApiUrl } from '~~/lib/api-guard.mjs'

/**
 * Fournit le constructeur d'URL absolue d'une ressource de l'API, pour les balises <img>, les lecteurs et fetch.
 *
 * @returns {(path: string) => string} Fonction qui renvoie l'URL absolue d'un chemin d'API.
 */
export function useApiUrl() {
  const config = useRuntimeConfig()
  return (path) => buildApiUrl(config.public.apiBase, path)
}
