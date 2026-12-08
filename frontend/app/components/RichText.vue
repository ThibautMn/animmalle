<script setup>
import { sanitizeRichHtml, toRichHtml } from '~~/lib/richtext.mjs'
// Seul composant autorisé à utiliser `v-html` : le contenu passe toujours par DOMPurify.
// `text` : texte brut historique ou HTML ; `html` : HTML déjà produit (page Markdown).
const props = defineProps({ text: String, html: String })
const content = computed(() =>
  props.html === undefined
    ? toRichHtml(props.text)
    : sanitizeRichHtml(props.html, 'page')
)
</script>
<template>
  <div class="rich-view" v-html="content" />
</template>
