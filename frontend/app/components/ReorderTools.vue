<script setup>
/**
 * Boutons « monter », « descendre » et « retirer » d'une séquence ou d'un outil d'une séquence.
 *
 * @prop {string} kind - 'sequence' ou 'outil' : adapte les textes.
 * @prop {number} index - Position de l'élément (à partir de 0).
 * @prop {number} count - Nombre d'éléments de la liste.
 * @emits move - Déplacement demandé (-1 vers le haut, +1 vers le bas).
 * @emits remove - Retrait demandé.
 */
const props = defineProps({
  kind: {
    type: String,
    required: true,
    validator: (v) => ['sequence', 'outil'].includes(v)
  },
  index: { type: Number, required: true },
  count: { type: Number, required: true }
})
defineEmits(['move', 'remove'])
// Libellés et info-bulles selon le type d'élément.
const texts = {
  sequence: {
    up: ['Monter la séquence', "Monte la séquence d'un cran"],
    down: ['Descendre la séquence', "Descend la séquence d'un cran"],
    remove: ['Retirer la séquence', "Retire la séquence de l'animation"]
  },
  outil: {
    up: ["Monter l'outil", "Monte l'outil d'un cran"],
    down: ["Descendre l'outil", "Descend l'outil d'un cran"],
    remove: ["Retirer l'outil", "Retire l'outil de la séquence"]
  }
}[props.kind]
</script>
<template>
  <div class="seq-tools tip-above">
    <PButton
      type="button"
      class="icon-button secondary"
      :aria-label="texts.up[0]"
      :data-tooltip="texts.up[1]"
      :disabled="index === 0"
      @click="$emit('move', -1)"
      ><ActionIcon name="up"
    /></PButton>
    <PButton
      type="button"
      class="icon-button secondary"
      :aria-label="texts.down[0]"
      :data-tooltip="texts.down[1]"
      :disabled="index === count - 1"
      @click="$emit('move', 1)"
      ><ActionIcon name="down"
    /></PButton>
    <PButton
      type="button"
      class="icon-button secondary danger-icon"
      :aria-label="texts.remove[0]"
      :data-tooltip="texts.remove[1]"
      @click="$emit('remove')"
      ><ActionIcon name="delete"
    /></PButton>
  </div>
</template>
<style scoped>
.seq-tools {
  display: flex;
  gap: 4px;
}
.seq-tools :deep(.icon-button) {
  min-width: 36px;
  min-height: 36px;
  margin: 0;
  padding: 6px;
}
.seq-tools :deep(.danger-icon) {
  color: var(--c-danger);
}
</style>
