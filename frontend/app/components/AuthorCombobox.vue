<script setup>
/**
 * Saisie libre d'un auteur, avec les noms connus proposés sous le champ.
 *
 * @prop {string[]} authors - Noms connus à proposer.
 * @model {string} modelValue - Nom saisi.
 */
import { matchNames } from '~~/lib/user.mjs'
const props = defineProps({ authors: { type: Array, default: () => [] } })
const model = defineModel({ type: String, default: '' })
// Liste de propositions ouverte ?
const open = ref(false)
// Noms proposés d'après la saisie en cours.
const matches = computed(() => matchNames(props.authors, model.value))
/**
 * Choisit un nom proposé et referme la liste.
 *
 * @param {string} name - Nom choisi.
 * @returns {void} Rien ; le modèle reçoit le nom.
 */
function select(name) {
  model.value = name
  open.value = false
}
</script>
<template>
  <label
    >Auteur<span class="author-combo"
      ><input
        v-model="model"
        autocomplete="off"
        @focus="open = true"
        @input="open = true"
        @blur="open = false"
        @keydown.esc="open = false"
      />
      <ul v-if="open && matches.length" class="author-popup">
        <li
          v-for="name in matches"
          :key="name"
          @mousedown.prevent="select(name)"
        >
          {{ name }}
        </li>
      </ul></span
    >
  </label>
</template>
