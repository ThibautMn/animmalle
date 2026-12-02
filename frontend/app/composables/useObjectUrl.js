import { createObjectUrls } from '../../lib/object-urls.mjs'

// Plusieurs URL « blob: » indexées par clé, toutes révoquées au démontage.
export function useObjectUrls() {
  const registry = createObjectUrls(reactive({}))
  onBeforeUnmount(registry.dispose)
  return registry
}
// Une seule URL « blob: » : set(blob) remplace la précédente, set(null) la libère.
export function useObjectUrl() {
  const registry = useObjectUrls()
  const url = computed(() => registry.urls.current || '')
  const set = (blob) => registry.set('current', blob)
  const clear = () => registry.revoke('current')
  return { url, set, clear }
}
