// Mécanique commune des recherches : anti-rebond, réponses obsolètes et pagination.
// Les états sont des objets { value } (refs Vue dans l'application).

/**
 * Crée un compteur de requêtes pour ignorer les réponses obsolètes.
 *
 * @returns {Function} Fonction qui ouvre une nouvelle requête et renvoie un test indiquant si cette requête est toujours la dernière.
 */
export function createLatest() {
  let last = 0
  // Ouvre une requête et renvoie le test « suis-je encore la dernière ? ».
  const start = () => {
    const id = ++last
    return () => id === last
  }
  return start
}

/**
 * Crée un anti-rebond : seule la dernière tâche programmée pendant le délai est exécutée.
 *
 * @param {number} delay - Délai d'attente en millisecondes.
 * @returns {{ schedule: Function, cancel: Function }} `schedule(tâche)` programme la tâche, `cancel()` annule celle en attente.
 */
export function createDebounce(delay = 300) {
  let timer = null
  // Annule la tâche en attente.
  const cancel = () => clearTimeout(timer)
  // Remplace la tâche en attente par celle-ci, exécutée après le délai.
  const schedule = (task) => {
    cancel()
    timer = setTimeout(task, delay)
  }
  return { schedule, cancel }
}

/**
 * Calcule le nombre de pages d'un résultat.
 *
 * @param {number} total - Nombre total d'éléments.
 * @param {number} pageSize - Éléments par page.
 * @returns {number} Nombre de pages, au moins 1.
 */
export function pageCountFor(total, pageSize) {
  return Math.max(1, Math.ceil(total / pageSize))
}

/**
 * Crée une recherche paginée, avec anti-rebond, abandon des réponses obsolètes et gestion des erreurs.
 *
 * @param {object} options - `state` ({ items, total, page, busy, error }, des objets { value }) ; `fetch` (appel API) ; `endpoint` ; `buildQuery` (renvoie les critères, ou null s'il n'y a rien à chercher et que les résultats sont vidés) ; `pageSize` ; `delay` ; `clearOnError` ; `onResult(résultat, requête)` ; `onClear()`.
 * @returns {{ search, searchSoon, go, reset, cancel }} Les opérations : `search(reset)` lance la recherche, `searchSoon(reset)` la lance après le délai, `go(page)` change de page, `reset()` vide tout, `cancel()` annule la recherche programmée.
 */
export function createPagedSearch({
  state: { items, total, page, busy, error },
  fetch,
  endpoint,
  buildQuery,
  pageSize = 20,
  delay = 300,
  clearOnError = false,
  onResult,
  onClear
}) {
  const latest = createLatest()
  const debounce = createDebounce(delay)
  let pending = false

  // Vide la liste et le total.
  const clearResults = () => {
    items.value = []
    total.value = 0
  }

  /**
   * Lance la recherche avec les critères courants.
   *
   * @param {boolean} reset - Si vrai, revient à la première page.
   * @returns {Promise<void>} Rien ; les états `items`, `total`, `busy` et `error` sont mis à jour.
   */
  async function search(reset = false) {
    if (reset) page.value = 1
    const isCurrent = latest()
    error.value = ''
    try {
      const criteria = buildQuery()
      if (!criteria) {
        clearResults()
        onClear?.()
        pending = false
        busy.value = false
        return
      }
      pending = true
      busy.value = true
      const query = { page: page.value, page_size: pageSize, ...criteria }
      const result = await fetch(endpoint, { query })
      if (!isCurrent()) return
      items.value = result.items
      total.value = result.total
      onResult?.(result, query)
    } catch (e) {
      if (!isCurrent()) return
      if (clearOnError) clearResults()
      error.value = e.message
    }
    if (isCurrent()) {
      pending = false
      busy.value = false
    }
  }

  // Lance la recherche après le délai d'anti-rebond.
  const searchSoon = (reset = true) => debounce.schedule(() => search(reset))

  /**
   * Va à une page donnée et relance la recherche.
   *
   * @param {number} target - Numéro de la page demandée (à partir de 1).
   * @returns {Promise<boolean>} Faux si la page est hors limites ou déjà affichée, vrai sinon.
   */
  async function go(target) {
    if (
      target < 1 ||
      target > pageCountFor(total.value, pageSize) ||
      target === page.value
    )
      return false
    page.value = target
    await search()
    return true
  }

  /**
   * Vide les résultats ; la recherche en attente ou en cours est abandonnée.
   *
   * @returns {void} Rien.
   */
  function reset() {
    debounce.cancel()
    latest()
    // `busy` peut être partagé : il n'est relâché que si une recherche le détenait.
    if (pending) busy.value = false
    pending = false
    page.value = 1
    clearResults()
  }

  return { search, searchSoon, go, reset, cancel: debounce.cancel }
}
