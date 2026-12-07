// Fenêtre de confirmation : façade sur le store Pinia `confirm`.
export function useConfirm() {
  const store = useConfirmStore()
  return {
    state: store,
    askConfirm: (message) => store.ask(message),
    answer: (value) => store.answer(value)
  }
}
