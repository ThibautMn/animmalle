// Fenêtre de confirmation : retourne une promesse résolue à true (valider) ou false (annuler).
let resolver = null
export function useConfirm() {
  const state = useState('confirm', () => ({ open: false, message: '' }))
  function askConfirm(message) {
    resolver?.(false)
    state.value = { open: true, message }
    return new Promise((resolve) => {
      resolver = resolve
    })
  }
  function answer(value) {
    state.value = { open: false, message: '' }
    resolver?.(value)
    resolver = null
  }
  return { state, askConfirm, answer }
}
