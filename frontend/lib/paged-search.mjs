// Mécanique commune des recherches : anti-rebond, réponses obsolètes et pagination.
// Les états sont des objets { value } (refs Vue dans l'application).

// Chaque appel ouvre une nouvelle requête ; la fonction retournée indique si elle est toujours la dernière.
export function createLatest() {
  let last = 0
  const start = () => {
    const id = ++last
    return () => id === last
  }
  return start
}

// Seule la dernière tâche programmée pendant le délai est exécutée.
export function createDebounce(delay = 300) {
  let timer = null
  const cancel = () => clearTimeout(timer)
  const schedule = (task) => {
    cancel()
    timer = setTimeout(task, delay)
  }
  return { schedule, cancel }
}

export function pageCountFor(total, pageSize) {
  return Math.max(1, Math.ceil(total / pageSize))
}

// `buildQuery` retourne les critères, ou null s'il n'y a rien à chercher (les résultats sont vidés).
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

  const clearResults = () => {
    items.value = []
    total.value = 0
  }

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

  const searchSoon = (reset = true) => debounce.schedule(() => search(reset))

  // Retourne false si la page demandée est hors limites ou déjà affichée.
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

  // Vide les résultats ; la recherche en attente ou en cours est abandonnée.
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
