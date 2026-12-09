<script setup>
/**
 * Champs de texte riche d'une fiche, un éditeur par champ.
 *
 * @prop {Array<[string, string]>} fields - Champs à afficher : [clé, libellé].
 * @model {object} modelValue - Objet dont les clés reçoivent le texte.
 */
defineProps({ fields: Array })
const model = defineModel({ required: true })
</script>
<template>
  <div v-for="[key, label] in fields" :key="key" class="rich-field">
    <span class="rich-label">{{ label }}</span
    ><RichEditor v-model="model[key]" :label="label" />
  </div>
</template>
