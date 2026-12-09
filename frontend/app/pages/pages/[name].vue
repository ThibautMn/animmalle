<script setup>
/**
 * Page éditoriale (contenu Markdown/riche) affichée par son nom ; un administrateur peut la modifier ou la créer.
 */
import { apiPath, isPageName, resourcePath } from '~~/lib/paths.mjs'
// Le nom de la page doit avoir une forme valide, sinon la route est refusée.
definePageMeta({ validate: (route) => isPageName(route.params.name) })
import { useSessionStore } from '~/stores/session'
// Route courante, pour le nom de la page.
const route = useRoute()
const api = useApi()
const session = useSessionStore()
const catalog = useCatalog()
// Page chargée : `contenu`, `html`, `documents`.
const page = ref(null)
// Brouillon du contenu et mode édition.
const {
  draft: content,
  editing,
  resetDraft,
  cancel
} = useEditableDraft(() => page.value.contenu, {
  message: 'Quitter sans enregistrer la page ?'
})
const { busy, error, run } = useAction({ busy: ref(true) })
// Message de confirmation affiché après l'enregistrement.
const notice = ref('')
/**
 * Charge la page ; si elle n'existe pas, un administrateur la crée en passant en édition.
 *
 * @returns {Promise<void>} Rien ; les erreurs vont dans `error`.
 */
async function load() {
  await run(async () => {
    try {
      await catalog.load()
      page.value = await api(apiPath('pages', route.params.name))
      resetDraft()
    } catch (e) {
      if (e.status !== 404 || !session.is_admin) throw e
      page.value = { contenu: '', html: '', documents: [] }
      resetDraft()
      editing.value = true
    }
  })
}
/**
 * Enregistre le contenu, recharge la page et indique si la notification par courriel a réussi.
 *
 * @returns {Promise<void>} Rien.
 */
async function save() {
  notice.value = ''
  await run(async () => {
    const result = await api(apiPath('pages', route.params.name), {
      method: 'PUT',
      body: { contenu: content.value }
    })
    editing.value = false
    await load()
    notice.value =
      result.notification === 'failed'
        ? 'Page enregistrée ; la notification par courriel a échoué.'
        : 'Page enregistrée.'
  })
}
// Chargement initial de la page.
onMounted(load)
</script>
<template>
  <NuxtLink to="/outils">← Outils facilitateurs</NuxtLink>
  <h1>
    {{
      catalog
        .family('ref.type_outil')
        .find((item) => item.code === route.params.name)?.label ||
      route.params.name
    }}
  </h1>
  <p v-if="error" role="alert" class="error">{{ error }}</p>
  <p v-if="notice" role="status">{{ notice }}</p>
  <p v-if="busy" role="status">Chargement…</p>
  <template v-if="page"
    ><form v-if="editing" @submit.prevent="save">
      <label
        >Contenu Markdown<textarea
          v-model="content"
          required
          maxlength="1000000"
          rows="24"
        /></label
      ><PButton
        type="submit"
        label="Enregistrer la page"
        :disabled="busy"
      /><PButton
        type="button"
        class="secondary"
        label="Annuler"
        @click="cancel"
      />
    </form>
    <template v-else
      ><PButton
        v-if="session.is_admin"
        label="Modifier cette page"
        @click="editing = true"
      />
      <RichText class="card page-html" :html="page.html" />
      <h2>Documents associés</h2>
      <article v-for="item in page.documents" :key="item.id" class="card">
        <NuxtLink :to="resourcePath('outil', item.id)">{{ item.nom }}</NuxtLink>
        <p>{{ item.description }}</p>
      </article></template
    ></template
  >
</template>
