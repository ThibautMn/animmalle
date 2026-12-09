/**
 * Façade sur le store Pinia `confirm` pour la fenêtre de confirmation.
 *
 * @returns {{ state, askConfirm, answer }} `state` (état du store) ; `askConfirm(message)` renvoie une promesse résolue à vrai (valider) ou faux (annuler) ; `answer(valeur)` clôt la demande.
 */
export function useConfirm() {
  const store = useConfirmStore()
  return {
    state: store,
    askConfirm: (message) => store.ask(message),
    answer: (value) => store.answer(value)
  }
}
