<script setup>
/**
 * Actions d'une fiche média ou outil en consultation : téléchargement, modification, suppression.
 *
 * @prop {string} kind - 'media' ou 'outil' : adapte les info-bulles.
 * @prop {string} path - Chemin d'API de la ressource.
 * @prop {string} name - Nom de la ressource.
 * @prop {boolean} canEdit - L'utilisateur peut modifier ou supprimer.
 * @prop {boolean} busy - Désactive les actions pendant une requête.
 * @emits edit - Passage en modification.
 * @emits remove - Suppression demandée.
 */
import { useSessionStore } from '~/stores/session'
const props = defineProps({
  kind: { type: String, required: true },
  path: { type: String, required: true },
  name: { type: String, default: '' },
  canEdit: Boolean,
  busy: Boolean
})
defineEmits(['edit', 'remove'])
// Session, pour les droits de l'utilisateur.
const session = useSessionStore()
// Info-bulles des boutons selon le type de ressource.
const tooltips =
  props.kind === 'outil'
    ? {
        download: "Télécharge l'outil et ses fichiers dans une archive ZIP",
        remove: "Supprime définitivement l'outil après confirmation"
      }
    : {
        download: 'Télécharge le média et ses fichiers dans une archive ZIP',
        remove: 'Supprime définitivement le média après confirmation'
      }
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
      :data-tooltip="tooltips.download"
      icon="pi-box"
      show-label
    /><PButton
      v-if="session.is_admin"
      class="danger icon-button"
      aria-label="Supprimer"
      :data-tooltip="tooltips.remove"
      :disabled="busy"
      @click="$emit('remove')"
      ><ActionIcon name="delete"
    /></PButton>
  </div>
</template>
