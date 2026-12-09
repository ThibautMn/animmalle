/**
 * Publie la hauteur d'un élément dans une variable CSS de la page, tant qu'il est affiché ; la variable est retirée au démontage.
 *
 * @param {Ref<HTMLElement | null>} elRef - Élément observé.
 * @param {string} name - Nom de la variable CSS (par exemple `--entete`).
 * @returns {void} Rien.
 */
export function useCssSizeVar(elRef, name) {
  let observer
  // Arrête l'observation de la taille.
  function stop() {
    observer?.disconnect()
    observer = undefined
  }
  watch(elRef, (el) => {
    stop()
    if (!el || typeof ResizeObserver === 'undefined') return
    observer = new ResizeObserver(() => {
      document.documentElement.style.setProperty(name, `${el.offsetHeight}px`)
    })
    observer.observe(el)
  })
  onBeforeUnmount(() => {
    stop()
    document.documentElement.style.removeProperty(name)
  })
}
