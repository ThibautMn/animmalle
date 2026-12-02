<script setup>
import { useSessionStore } from '~/stores/session'
// Actions d'une fiche média ou outil en consultation.
defineProps({
  path: { type: String, required: true },
  name: { type: String, default: '' },
  canEdit: Boolean,
  busy: Boolean
})
defineEmits(['edit', 'remove'])
const session = useSessionStore()
</script>
<template>
  <div class="actions actions-end">
    <PButton
      v-if="canEdit"
      label="Modifier"
      data-tooltip="Passe la fiche en mode modification"
      @click="$emit('edit')"
    /><DownloadButton
      :path="`${path}/download`"
      :filename="`${name}.zip`"
      label="Télécharger le kit"
      data-tooltip="Télécharge l'outil et ses fichiers dans une archive ZIP"
      icon="pi-box"
      show-label
    /><PButton
      v-if="session.is_admin"
      class="danger icon-button"
      aria-label="Supprimer"
      data-tooltip="Supprime définitivement l'outil après confirmation"
      :disabled="busy"
      @click="$emit('remove')"
      ><ActionIcon name="delete"
    /></PButton>
  </div>
</template>
