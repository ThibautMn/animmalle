import { createDebounce } from '~~/lib/paged-search.mjs'

/**
 * Crée un anti-rebond annulé automatiquement au démontage du composant.
 *
 * @param {number} delay - Délai d'attente en millisecondes.
 * @returns {{ schedule: Function, cancel: Function }} Programmation et annulation de la tâche.
 */
export function useDebounce(delay) {
  const debounce = createDebounce(delay)
  onBeforeUnmount(debounce.cancel)
  return debounce
}
