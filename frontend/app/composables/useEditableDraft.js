/**
 * Gère le brouillon d'une fiche : copie de l'état enregistré, abandon des modifications et garde de navigation (confirmation avant de quitter en édition).
 *
 * @param {() => object} source - Fournit l'état enregistré à copier.
 * @param {{ editing?: boolean, message?: string }} options - Édition active au départ ; message de confirmation en quittant.
 * @returns {{ draft, editing, resetDraft, cancel }} `draft` (copie modifiable) ; `editing` (indicateur d'édition) ; `resetDraft()` recopie l'état enregistré ; `cancel()` abandonne les modifications.
 */
export function useEditableDraft(
  source,
  {
    editing = false,
    message = 'Quitter sans enregistrer les modifications ?'
  } = {}
) {
  const draft = ref(null)
  const isEditing = ref(editing)
  // Remplace le brouillon par une copie de l'état enregistré.
  function resetDraft() {
    draft.value = structuredClone(toRaw(source()))
  }
  // Abandonne les modifications et quitte le mode édition.
  function cancel() {
    resetDraft()
    isEditing.value = false
  }
  onBeforeRouteLeave(() => !isEditing.value || window.confirm(message))
  return { draft, editing: isEditing, resetDraft, cancel }
}
