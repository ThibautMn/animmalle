<script setup>
import { matchNames } from '~~/lib/user.mjs'
// Saisie libre d'un auteur, avec les noms connus proposés sous le champ.
const props = defineProps({ authors: { type: Array, default: () => [] } })
const model = defineModel({ type: String, default: '' })
const open = ref(false)
const matches = computed(() => matchNames(props.authors, model.value))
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
