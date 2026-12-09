<script setup>
/**
 * Ancienne adresse : redirige vers l'onglet du thésaurus de l'administration.
 */
await navigateTo(
  { path: '/administration', query: { onglet: 'thesaurus' } },
  { replace: true }
)
</script>
<template><div /></template>
