// Charge les fiches liées (outils, médias) dans `cache`, par identifiant. Une fiche impossible
// à charger est remplacée par une entrée nommée `fallbackName`.
export async function ensureResources(ids, cache, fetchResource, fallbackName) {
  await Promise.all(
    [...new Set(ids)].map(async (id) => {
      try {
        cache[id] = await fetchResource(id)
      } catch {
        cache[id] = { id, nom: fallbackName }
      }
    })
  )
}
