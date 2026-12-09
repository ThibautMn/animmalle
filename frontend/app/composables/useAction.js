import { runAction } from '~~/lib/action.mjs'

/**
 * Suit l'exécution d'une action asynchrone : indicateur d'occupation et message d'erreur.
 *
 * @param {{ busy?: Ref<boolean>, error?: Ref<string> }} options - États éventuellement fournis par le composant quand il les partage ou les initialise autrement.
 * @returns {{ busy, error, run }} Les deux états et `run(tâche)`, qui exécute la tâche et renvoie son résultat (undefined en cas d'échec).
 */
export function useAction({ busy = ref(false), error = ref('') } = {}) {
  /**
   * Exécute une tâche en suivant son état.
   *
   * @param {() => Promise} task - Tâche à exécuter.
   * @returns {Promise<any | undefined>} Résultat de la tâche, undefined en cas d'échec.
   */
  const run = (task) => runAction({ busy, error }, task)
  return { busy, error, run }
}
