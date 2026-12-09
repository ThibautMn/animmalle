import { createPagedSearch, pageCountFor } from '~~/lib/paged-search.mjs'

/**
 * Recherche paginée sur l'API, liée au cycle de vie du composant.
 *
 * @param {object} options - `busy` et `error` (optionnels, partagés avec le composant), `pageSize`, puis les options de `createPagedSearch` (`endpoint`, `buildQuery`, `onResult`…).
 * @returns {object} Les états `items`, `total`, `page`, `busy`, `error`, le nombre de pages `pageCount` et les actions `search`, `searchSoon`, `go`, `reset`.
 */
export function usePagedSearch({
  busy = ref(false),
  error = ref(''),
  pageSize = 20,
  ...options
}) {
  const items = ref([])
  const total = ref(0)
  const page = ref(1)
  const state = { items, total, page, busy, error }
  const { cancel, ...actions } = createPagedSearch({
    state,
    fetch: useApi(),
    pageSize,
    ...options
  })
  const pageCount = computed(() => pageCountFor(total.value, pageSize))
  onBeforeUnmount(cancel)
  return { ...state, pageCount, ...actions }
}
