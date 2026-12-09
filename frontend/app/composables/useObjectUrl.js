import { createObjectUrls } from '~~/lib/object-urls.mjs'

/**
 * Gère plusieurs URL « blob: » indexées par clé, toutes révoquées au démontage.
 *
 * @returns {object} Le registre `{ urls, set, revoke, clear, dispose }` (voir `createObjectUrls`).
 */
export function useObjectUrls() {
  const registry = createObjectUrls(reactive({}))
  onBeforeUnmount(registry.dispose)
  return registry
}
/**
 * Gère une seule URL « blob: ».
 *
 * @returns {{ url, set, clear }} `url` (réactif, vide si aucune) ; `set(blob)` remplace la précédente (null la libère) ; `clear()` la libère.
 */
export function useObjectUrl() {
  const registry = useObjectUrls()
  const url = computed(() => registry.urls.current || '')
  // Remplace l'URL courante par celle du blob (null la libère).
  const set = (blob) => registry.set('current', blob)
  // Libère l'URL courante.
  const clear = () => registry.revoke('current')
  return { url, set, clear }
}
