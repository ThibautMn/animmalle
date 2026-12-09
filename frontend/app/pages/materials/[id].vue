<script setup>
/**
 * Fiche d'un média ou d'un outil selon `?kind=` ; l'identifiant est contrôlé (entier ou « nouveau »).
 */
import { isResourceId } from '~~/lib/paths.mjs'
// Route courante.
const route = useRoute()
// Même identifiant possible pour un média et un outil : recharger la page quand le type change.
definePageMeta({
  key: (route) => route.fullPath,
  validate: (route) => isResourceId(route.params.id)
})
// Vrai pour un outil (`?kind=outil`), faux pour un média.
const tool = route.query.kind === 'outil'
</script>
<template>
  <OutilPage v-if="tool" />
  <MediaPage v-else />
</template>
