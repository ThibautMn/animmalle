import { createPagedSearch, pageCountFor } from '~~/lib/paged-search.mjs'

// Recherche paginée sur l'API. `busy` et `error` peuvent être partagés avec le composant.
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
