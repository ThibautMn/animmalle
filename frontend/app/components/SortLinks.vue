<script setup>
/**
 * Liens de choix du tri (nom, date de modification), avec la flèche du sens.
 *
 * @prop {string | null} mode - Critère de tri actif.
 * @prop {boolean} desc - Tri décroissant.
 * @emits sort - Critère choisi.
 */
import { sortArrow } from '~~/lib/catalog.mjs'
defineProps({ mode: { type: String, default: null }, desc: Boolean })
defineEmits(['sort'])
// Critères de tri : [valeur, libellé].
const choices = [
  ['nom', 'Nom'],
  ['date', 'Date de modification']
]
</script>
<template>
  <p class="sort-links">
    Trier par :
    <a
      v-for="[value, label] in choices"
      :key="value"
      href="#"
      :class="{ active: mode === value }"
      :aria-current="mode === value ? 'true' : undefined"
      @click.prevent="$emit('sort', value)"
      >{{ label }} {{ sortArrow(mode, desc, value) }}</a
    >
  </p>
</template>
