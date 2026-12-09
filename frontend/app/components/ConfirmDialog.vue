<script setup>
/**
 * Fenêtre modale de confirmation, pilotée par le store `confirm` (voir `useConfirm`).
 */
const { state, answer } = useConfirm()
// Élément <dialog> natif.
const dialog = ref(null)
// Ouvre ou ferme la boîte de dialogue selon l'état du store.
watch(
  () => state.open,
  (open) => {
    if (open && !dialog.value?.open) dialog.value?.showModal()
    else if (!open && dialog.value?.open) dialog.value.close()
  }
)
</script>
<template>
  <dialog
    ref="dialog"
    class="confirm-dialog"
    aria-labelledby="confirm-text"
    @cancel.prevent="answer(false)"
  >
    <p id="confirm-text">{{ state.message }}</p>
    <div class="confirm-actions">
      <button type="button" class="confirm-cancel" @click="answer(false)">
        <ActionIcon name="back" />Annuler
      </button>
      <button type="button" class="confirm-ok" @click="answer(true)">
        <ActionIcon name="delete" />Valider
      </button>
    </div>
  </dialog>
</template>
