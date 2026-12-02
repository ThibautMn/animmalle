// Exécute une tâche en tenant à jour l'indicateur d'occupation et le message d'erreur.
// Retourne le résultat de la tâche, ou undefined si elle échoue.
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
