<script setup>
/**
 * Administration des bannières de l'accueil : liste avec aperçu, réglage du cadrage, ajout d'une image et suppression.
 */
import { apiPath } from '~~/lib/paths.mjs'
import { useSessionStore } from '~/stores/session'
import { bannerImagePath } from '~~/lib/paths.mjs'
import { firstName } from '~~/lib/user.mjs'
const session = useSessionStore()
const api = useApi()
const apiUrl = useApiUrl()
// Bannières existantes.
const items = ref([])
const { busy, error, run } = useAction()
// Champ de choix de fichier (caché).
const input = ref(null)
/**
 * Donne l'adresse de l'image d'une bannière.
 *
 * @param {string} name - Nom de la bannière.
 * @returns {string} URL absolue de l'image.
 */
const imageUrl = (name) => apiUrl(bannerImagePath(name))
/**
 * Charge la liste des bannières. L'image est cadrée comme sur la page d'accueil : seule sa hauteur (0 % haut, 100 % bas) se règle.
 *
 * @returns {Promise<void>} Rien ; les erreurs vont dans `error`.
 */
async function load() {
  try {
    items.value = (await api('/banners')).items
  } catch (e) {
    error.value = e.message
  }
}
// Minuteurs d'enregistrement du cadrage, par nom de bannière.
let timers = {}
/**
 * Enregistre le nouveau cadrage d'une bannière après une courte pause, pour ne pas envoyer une requête par pixel de curseur.
 *
 * @param {{ name: string, position: number }} item - Bannière dont le curseur a bougé.
 * @returns {void} Rien.
 */
function moved(item) {
  // enregistrement après une courte pause, pour ne pas envoyer une requête par pixel de curseur
  clearTimeout(timers[item.name])
  timers[item.name] = setTimeout(async () => {
    error.value = ''
    try {
      await api(apiPath('banners', item.name), {
        method: 'PUT',
        body: { position: Number(item.position) }
      })
    } catch (e) {
      error.value = e.message
    }
  }, 400)
}
/**
 * Envoie l'image choisie comme nouvelle bannière, puis recharge la liste.
 *
 * @param {Event} event - Événement de changement du champ de fichier.
 * @returns {Promise<void>} Rien.
 */
async function add(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file) return
  await run(async () => {
    const body = new FormData()
    body.append('file', file)
    await api('/banners', { method: 'POST', body })
    await load()
  })
}
const { askConfirm } = useConfirm()
/**
 * Supprime une bannière après confirmation, puis recharge la liste.
 *
 * @param {{ name: string }} item - Bannière à supprimer.
 * @returns {Promise<void>} Rien.
 */
async function remove(item) {
  if (!(await askConfirm(`Supprimer la bannière « ${item.name} » ?`))) return
  error.value = ''
  try {
    await api(apiPath('banners', item.name), { method: 'DELETE' })
    await load()
  } catch (e) {
    error.value = e.message
  }
}
// Chargement initial de la liste.
onMounted(load)
// Annule les enregistrements de cadrage encore en attente.
onBeforeUnmount(() => Object.values(timers).forEach(clearTimeout))
</script>
<template>
  <div>
    <div class="toolbar">
      <p class="muted">
        Images affichées au hasard en haut de la page d’accueil. Réglez la
        hauteur du cadrage avec le curseur.
      </p>
      <input
        ref="input"
        type="file"
        accept="image/jpeg,image/png,image/webp"
        hidden
        @change="add"
      />
      <PButton
        type="button"
        label="Ajouter une bannière"
        :disabled="busy"
        @click="input.click()"
      />
    </div>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="!items.length" class="muted">Aucune bannière.</p>
    <ul class="banner-list">
      <li v-for="item in items" :key="item.name" class="card">
        <HomeHero
          class="banner-preview"
          :first-name="firstName(session.user?.name)"
          :image="imageUrl(item.name)"
          :position="Number(item.position)"
        />
        <div class="banner-controls">
          <label
            >Hauteur dans le cadre
            <input
              v-model="item.position"
              type="range"
              min="0"
              max="100"
              @input="moved(item)"
            />
          </label>
          <small class="muted">{{ item.name }}</small>
          <PButton
            type="button"
            class="linkbtn"
            label="Supprimer"
            @click="remove(item)"
          />
        </div>
      </li>
    </ul>
  </div>
</template>
<style scoped>
.banner-list {
  list-style: none;
  margin: 16px 0 0;
  padding: 0;
  display: grid;
  gap: 16px;
}
.banner-preview.hero {
  margin: 0;
  border-radius: var(--radius);
}
.banner-controls {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 16px;
  margin-top: 10px;
}
.banner-controls label {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 1;
  min-width: 240px;
}
.banner-controls input[type='range'] {
  flex: 1;
  padding: 0;
}
</style>
