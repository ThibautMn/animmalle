// URL absolue d'une ressource de l'API, pour les balises <img>, les lecteurs et fetch.
export function useApiUrl() {
  const config = useRuntimeConfig()
  return (path) => `${config.public.apiBase}${path}`
}
