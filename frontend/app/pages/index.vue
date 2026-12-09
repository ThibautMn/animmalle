<script setup>
/**
 * Accueil : bannière aléatoire, nouveautés et liens vers les animations de l'utilisateur.
 */
import { useSessionStore } from '~/stores/session'
import { bannerImagePath } from '~~/lib/paths.mjs'
import { statusLabel } from '~~/lib/status.mjs'
import { excerpt } from '~~/lib/text.mjs'
import { firstName } from '~~/lib/user.mjs'
const session = useSessionStore()
const api = useApi()
// Données de l'accueil (nouveautés) renvoyées par l'API.
const home = ref(null)
// Constructeur d'URL absolue. La bannière est tirée au hasard par le backend (côté client, pour éviter un écart d'hydratation).
const apiUrl = useApiUrl()
// Adresse de l'image de la bannière.
const banniere = ref('')
// Cadrage vertical de la bannière, en pourcentage.
const bannierePosition = ref(50)
// Message d'erreur de chargement.
const error = ref('')
/**
 * Met une date au format français.
 *
 * @param {string | null} value - Date ISO.
 * @returns {string} Date « jj/mm/aaaa », ou une chaîne vide.
 */
const formatDate = (value) =>
  value ? new Date(value).toLocaleDateString('fr-FR') : ''
// Charge la bannière, puis les nouveautés.
onMounted(async () => {
  try {
    const chosen = await api('/banners/random')
    bannierePosition.value = chosen.position
    banniere.value = apiUrl(bannerImagePath(chosen.name))
  } catch {
    // sans bannière, le fond par défaut reste affiché
  }
  try {
    home.value = await api('/home')
  } catch {
    error.value = 'Impossible de charger les nouveautés.'
  }
})
</script>
<template>
  <HomeHero
    :first-name="firstName(session.user?.name)"
    :image="banniere"
    :position="bannierePosition"
  />
  <div class="home-actions">
    <NuxtLink class="button" to="/animations">Parcourir la pédathèque</NuxtLink>
    <NuxtLink
      v-if="session.canWrite"
      class="button secondary"
      to="/animations/nouveau"
      >Créer une animation</NuxtLink
    >
  </div>
  <p v-if="error" class="error" role="alert">{{ error }}</p>
  <div v-else-if="home" class="home-panels">
    <section class="home-panel home-panel--wide" aria-labelledby="home-latest">
      <h2 id="home-latest" class="section-title">La dernière animation</h2>
      <p v-if="!home.latest" class="muted">Aucune animation.</p>
      <div v-else class="home-latest">
        <NuxtLink :to="`/animations/${home.latest.id}`">{{
          home.latest.titre
        }}</NuxtLink>
        <small
          >{{ home.latest.auteurs }} ·
          {{ formatDate(home.latest.date_modif) }}</small
        >
        <span>{{ excerpt(home.latest.description, 140) }}</span>
      </div>
    </section>
    <section class="home-panel" aria-labelledby="home-comments">
      <h2 id="home-comments" class="section-title">Derniers commentaires</h2>
      <p v-if="!home.comments.length" class="muted">Aucun commentaire.</p>
      <ul v-else class="home-list">
        <li v-for="item in home.comments" :key="item.id">
          <NuxtLink :to="`/animations/${item.animation_id}`">{{
            item.animation_titre
          }}</NuxtLink>
          <small>{{ item.auteur }} · {{ formatDate(item.date) }}</small>
          <span>{{ excerpt(item.commentaire, 140) }}</span>
        </li>
      </ul>
    </section>
    <section
      v-if="home.to_validate"
      class="home-panel home-panel--alert"
      aria-labelledby="home-validate"
    >
      <h2 id="home-validate" class="section-title">
        <NuxtLink
          class="section-title-link"
          :to="{ path: '/animations', query: { statut: 2 } }"
          >Animations à valider</NuxtLink
        >
        <span class="home-count">{{ home.to_validate.length }}</span>
      </h2>
      <p v-if="!home.to_validate.length" class="muted">
        Aucune animation en attente.
      </p>
      <ul v-else class="home-list">
        <li
          v-for="item in home.to_validate"
          :key="item.id"
          class="home-list-inline"
        >
          <small v-if="item.date_modif">{{
            formatDate(item.date_modif)
          }}</small>
          <NuxtLink :to="`/animations/${item.id}`">{{ item.titre }}</NuxtLink>
        </li>
      </ul>
    </section>
    <section
      v-else-if="session.canWrite"
      class="home-panel home-panel--alert"
      aria-labelledby="home-mine"
    >
      <h2 id="home-mine" class="section-title">Mes animations</h2>
      <p v-if="!home.mine?.length" class="muted">
        Vous n’avez pas encore créé d’animation.
      </p>
      <ul v-else class="home-list">
        <li v-for="item in home.mine" :key="item.id">
          <NuxtLink :to="`/animations/${item.id}`">{{ item.titre }}</NuxtLink>
          <small>{{ statusLabel(item.statut) }}</small>
        </li>
      </ul>
    </section>
  </div>
</template>
