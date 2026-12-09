<script setup>
/**
 * Fenêtre de réattribution d'une animation à un autre auteur. La page envoie la demande.
 * Méthodes exposées : `open()` et `close()`.
 *
 * @prop {boolean} busy - Désactive la validation pendant une requête.
 * @model {string} modelValue - Nom de l'auteur saisi.
 * @emits submit - Validation de la réattribution.
 * @emits error - Échec de la recherche d'utilisateurs (message).
 */
defineProps({ busy: Boolean })
const emit = defineEmits(['submit', 'error'])
const author = defineModel({ type: String, required: true })
const api = useApi()
// Utilisateurs proposés d'après la saisie.
const suggestions = ref([])
// Élément <dialog> natif.
const dialog = ref(null)
/**
 * Cherche les utilisateurs dont le nom correspond à la saisie.
 *
 * @returns {Promise<void>} Rien ; `suggestions` est mis à jour, une erreur est signalée par `error`.
 */
async function searchUsers() {
  try {
    suggestions.value = (
      await api('/users', { query: { q: author.value } })
    ).items
  } catch (e) {
    emit('error', e.message)
  }
}
defineExpose({
  open: () => dialog.value.showModal(),
  close: () => dialog.value.close()
})
</script>
<template>
  <dialog ref="dialog" class="reassign">
    <form @submit.prevent="emit('submit')">
      <h2>Réattribuer la fiche</h2>
      <label
        >Auteur<input
          v-model="author"
          list="users"
          required
          maxlength="200"
          @input="author.trim().length >= 2 && searchUsers()"
      /></label>
      <datalist id="users">
        <option v-for="name in suggestions" :key="name" :value="name" />
      </datalist>
      <div class="actions">
        <PButton type="submit" label="Réattribuer" :disabled="busy" />
        <PButton
          type="button"
          class="secondary"
          label="Annuler"
          @click="dialog.close()"
        />
      </div>
    </form>
  </dialog>
</template>
<style scoped>
.reassign {
  width: min(440px, 92vw);
  padding: 24px;
  border: 1px solid var(--c-line);
  border-radius: var(--radius);
}
.reassign h2 {
  margin-top: 0;
}
.reassign .actions {
  margin-top: 16px;
}
@media print {
  .reassign {
    display: none;
  }
}
</style>
