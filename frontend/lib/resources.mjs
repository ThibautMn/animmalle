/**
 * Charge les fiches liées (outils, médias) dans un cache, par identifiant. Une fiche impossible à charger est remplacée par une entrée de secours.
 *
 * @param {number[]} ids - Identifiants à charger (les doublons sont ignorés).
 * @param {object} cache - Cache modifié sur place, indexé par identifiant.
 * @param {(id) => Promise<object>} fetchResource - Charge une fiche.
 * @param {string} fallbackName - Nom de l'entrée de secours.
 * @returns {Promise<void>} Rien ; le cache est rempli.
 */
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
