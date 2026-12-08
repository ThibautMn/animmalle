<script setup>
import { isResourceId } from '~~/lib/paths.mjs'
const route = useRoute()
// Même identifiant possible pour un média et un outil : recharger la page quand le type change.
definePageMeta({
  key: (route) => route.fullPath,
  validate: (route) => isResourceId(route.params.id)
})
// Les médias et les outils facilitateurs sont deux ressources distinctes de l'API.
const tool = route.query.kind === 'outil'
</script>
<template>
  <OutilPage v-if="tool" />
  <MediaPage v-else />
</template>
