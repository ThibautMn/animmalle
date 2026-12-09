<script setup>
/**
 * Seul composant autorisé à utiliser `v-html` : le contenu passe toujours par DOMPurify.
 *
 * @prop {string} text - Texte brut historique ou HTML de l'éditeur.
 * @prop {string} html - HTML déjà produit (page Markdown).
 */
import { sanitizeRichHtml, toRichHtml } from '~~/lib/richtext.mjs'
const props = defineProps({ text: String, html: String })
// HTML nettoyé à afficher.
const content = computed(() =>
  props.html === undefined
    ? toRichHtml(props.text)
    : sanitizeRichHtml(props.html, 'page')
)
</script>
<template>
  <div class="rich-view" v-html="content" />
</template>
