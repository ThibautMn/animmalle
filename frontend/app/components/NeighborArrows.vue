<script setup>
/**
 * Flèches vers la fiche précédente et suivante de la dernière recherche (styles dans main.css).
 *
 * @prop {string} kind - 'animation' ou 'outil'.
 * @prop {{ previous?: object, next?: object }} neighbors - Fiches voisines, chacune facultative.
 */
import { resourcePath } from '~~/lib/paths.mjs'
const props = defineProps({
  kind: {
    type: String,
    required: true,
    validator: (v) => ['animation', 'outil'].includes(v)
  },
  neighbors: { type: Object, required: true }
})
// Textes de l'interface selon le type de fiche.
const texts = {
  animation: {
    nav: 'Animations voisines',
    title: 'titre',
    previous: ['Animation précédente', "Passe à l'animation précédente"],
    next: ['Animation suivante', "Passe à l'animation suivante"]
  },
  outil: {
    nav: 'Outils voisins',
    title: 'nom',
    previous: ['Outil précédent', "Passe à l'outil précédent"],
    next: ['Outil suivant', "Passe à l'outil suivant"]
  }
}[props.kind]
// Liens à afficher : un par voisine existante (adresse, libellé, info-bulle).
const links = computed(() =>
  [
    ['previous', 'nav-prev', '‹'],
    ['next', 'nav-next', '›']
  ]
    .filter(([side]) => props.neighbors[side])
    .map(([side, css, arrow]) => {
      const target = props.neighbors[side]
      const [label, tooltip] = texts[side]
      return {
        side,
        css,
        arrow,
        to: resourcePath(props.kind, target.id),
        label: `${label} : ${target[texts.title]}`,
        tooltip: `${tooltip} : ${target[texts.title]}`
      }
    })
)
</script>
<template>
  <nav class="fiche-nav" :aria-label="texts.nav">
    <NuxtLink
      v-for="link in links"
      :key="link.side"
      class="nav-arrow"
      :class="link.css"
      :to="link.to"
      :aria-label="link.label"
      :data-tooltip="link.tooltip"
      >{{ link.arrow }}</NuxtLink
    >
  </nav>
</template>
