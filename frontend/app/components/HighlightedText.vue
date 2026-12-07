<script setup>
import { toPlainText } from '~~/lib/richtext.mjs'
import { highlightParts } from '~~/lib/search.mjs'
// Texte dont les termes recherchés sont entourés de <mark>, sans élément enveloppant.
const props = defineProps({
  text: { type: String, default: '' },
  terms: { type: Array, required: true },
  // Contenu riche à ramener en texte brut avant le découpage.
  plain: Boolean
})
const parts = computed(() =>
  highlightParts(
    props.plain ? toPlainText(props.text) : props.text,
    props.terms
  )
)
</script>
<template>
  <template v-for="(part, index) in parts" :key="index"
    ><mark v-if="part.hit">{{ part.text }}</mark
    ><template v-else>{{ part.text }}</template></template
  >
</template>
