// Brouillon d'une fiche : copie de l'état enregistré (`source`), abandon et garde de navigation.
export function useEditableDraft(
  source,
  {
    editing = false,
    message = 'Quitter sans enregistrer les modifications ?'
  } = {}
) {
  const draft = ref(null)
  const isEditing = ref(editing)
  function resetDraft() {
    draft.value = structuredClone(toRaw(source()))
  }
  function cancel() {
    resetDraft()
    isEditing.value = false
  }
  onBeforeRouteLeave(() => !isEditing.value || window.confirm(message))
  return { draft, editing: isEditing, resetDraft, cancel }
}
