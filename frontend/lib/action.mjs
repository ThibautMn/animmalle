/**
 * Exécute une tâche en tenant à jour l'indicateur d'occupation et le message d'erreur.
 *
 * @param {{ busy: { value: boolean }, error: { value: string } }} state - Indicateur d'occupation et message d'erreur (refs).
 * @param {() => Promise} task - Tâche à exécuter.
 * @returns {Promise<any | undefined>} Le résultat de la tâche, ou undefined si elle échoue (le message est alors dans `error`).
 */
export async function runAction({ busy, error }, task) {
  busy.value = true
  error.value = ''
  try {
    return await task()
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
