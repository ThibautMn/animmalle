<script setup>
import { useSessionStore } from '~/stores/session'
import { canAdminister } from '~~/lib/access.mjs'
definePageMeta({ middleware: 'admin' })
const session = useSessionStore()
const route = useRoute()
// Le thésaurus relève du groupe thésaurus ; utilisateurs et bannières, des administrateurs.
const tabs = computed(() =>
  [
    {
      id: 'thesaurus',
      label: 'Thésaurus',
      allowed: session.can_edit_thesaurus
    },
    { id: 'utilisateurs', label: 'Utilisateurs', allowed: session.is_admin },
    { id: 'banniere', label: 'Bannière', allowed: session.is_admin }
  ].filter((tab) => tab.allowed)
)
// La page n'est montée qu'une fois la session connue : sans droit, retour à l'accueil.
if (session.ready && !canAdminister(session))
  await navigateTo('/', { replace: true })
const current = computed(
  () => tabs.value.find((tab) => tab.id === route.query.onglet) || tabs.value[0]
)
</script>
<template>
  <h1>Administration</h1>
  <p v-if="!tabs.length" role="alert">
    Cette page est réservée aux administrateurs.
  </p>
  <template v-else>
    <nav class="admin-tabs" aria-label="Sections de l’administration">
      <NuxtLink
        v-for="tab in tabs"
        :key="tab.id"
        :to="{ path: '/administration', query: { onglet: tab.id } }"
        :class="{ active: current.id === tab.id }"
        >{{ tab.label }}</NuxtLink
      >
    </nav>
    <AdminThesaurus v-if="current.id === 'thesaurus'" />
    <AdminUsers v-else-if="current.id === 'utilisateurs'" />
    <AdminBanners v-else />
  </template>
</template>
