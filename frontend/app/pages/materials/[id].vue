<script setup>
const route = useRoute()
// Même identifiant possible pour un média et un outil : recharger la page quand le type change.
definePageMeta({ key: (route) => route.fullPath })
// Les médias et les outils facilitateurs sont deux ressources distinctes de l'API.
const tool = route.query.kind === 'outil'
</script>
<template>
  <OutilPage v-if="tool" />
  <MediaPage v-else />
</template>
