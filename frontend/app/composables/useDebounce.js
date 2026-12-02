import { createDebounce } from '../../lib/paged-search.mjs'

export function useDebounce(delay) {
  const debounce = createDebounce(delay)
  onBeforeUnmount(debounce.cancel)
  return debounce
}
