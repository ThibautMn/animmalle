<script setup>
/**
 * Texte dont les termes recherchés sont entourés de <mark>, sans élément enveloppant.
 *
 * @prop {string} text - Texte à afficher.
 * @prop {string[]} terms - Termes à surligner.
 * @prop {boolean} plain - Contenu riche à ramener en texte brut avant le découpage.
 */
import { toPlainText } from '~~/lib/richtext.mjs'
import { highlightParts } from '~~/lib/search.mjs'
const props = defineProps({
  text: { type: String, default: '' },
  terms: { type: Array, required: true },
  plain: Boolean
})
// Segments du texte, avec `hit` pour les passages à surligner.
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
