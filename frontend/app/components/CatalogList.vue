<script setup>
/**
 * Catalogue avec recherche, filtres, tri et pagination : pédathèque (animations), outils facilitateurs ou médiathèque selon `kind`.
 *
 * @prop {string} kind - 'animation' (par défaut), 'outil' ou 'media'.
 * @prop {boolean} picker - Mode sélection (fenêtre modale d'une animation) : pas de lien vers les fiches ni d'actions d'administration.
 * @prop {Array} selected - Identifiants déjà retenus, dont le bouton d'ajout est désactivé.
 * @emits pick - Élément choisi en mode sélection.
 */
import { apiPath } from '~~/lib/paths.mjs'
import { useSessionStore } from '~/stores/session'
import {
  CATALOG_KINDS,
  catalogQuery,
  createDurationBounds,
  newCatalogFilters,
  toggleSort
} from '~~/lib/catalog.mjs'
import { splitTerms, withoutPaging } from '~~/lib/search.mjs'
import { STATUSES, statusLabel } from '~~/lib/status.mjs'
const props = defineProps({
  kind: { type: String, default: 'animation' },
  // Mode sélection (fenêtre modale d'une animation) : pas de lien vers les fiches ni d'actions d'administration.
  picker: Boolean,
  // Identifiants déjà retenus, dont le bouton d'ajout est désactivé.
  selected: { type: Array, default: () => [] }
})
const emit = defineEmits(['pick'])
const session = useSessionStore()
const api = useApi()
const catalog = useCatalog()
const route = useRoute()
// Description du catalogue affiché (voir `CATALOG_KINDS`).
const config = CATALOG_KINDS[props.kind]
// La pédathèque seule a l'auteur, le statut, la durée et la colonne de filtres.
const animations = props.kind === 'animation'
// La médiathèque s'affiche en vignettes, comme dans les fiches animations.
const thumbnails = props.kind === 'media'
// Filtres de recherche, présélectionnés par l'adresse.
const filters = reactive(newCatalogFilters(route.query))
// Auteurs connus, proposés dans le filtre « auteur ».
const authors = ref([])
// Encarts de filtres de la pédathèque, repliés derrière un bouton sur téléphone.
const filtersOpen = ref(false)
// Termes de la dernière recherche aboutie, surlignés dans les résultats.
const markedTerms = ref([])
/**
 * Rassemble les libellés d'un résumé de filtres.
 *
 * @param {string[]} statuses - Identifiants de statut.
 * @param {number[]} ids - Identifiants d'entrées du thésaurus.
 * @returns {string[]} Libellés non vides.
 */
const summary = (statuses, ids) =>
  [...statuses.map(statusLabel), ...ids.map((id) => catalog.label(id))].filter(
    Boolean
  )
// Libellés des critères requis.
const summaryIncluded = computed(() =>
  summary(filters.statuses, [
    ...filters.tags,
    ...filters.types,
    ...filters.difficulties
  ])
)
// Libellés des critères exclus.
const summaryExcluded = computed(() =>
  summary(filters.nonStatuses, [
    ...filters.nonTags,
    ...filters.nonTypes,
    ...filters.nonDifficulties
  ])
)
// Dernières recherches, réutilisées pour les flèches précédente/suivante des fiches.
const navigation = useNavigationStore()
// Critères de la dernière recherche de médias, pour les flèches de l'aperçu.
const mediaFilters = ref(null)
/**
 * Mémorise les critères de la dernière recherche selon le type de catalogue.
 *
 * @param {object} criteria - Critères sans pagination.
 * @returns {void} Rien.
 */
function remember(criteria) {
  if (animations) navigation.animation_search = criteria
  else if (thumbnails) mediaFilters.value = criteria
  else if (!props.picker) navigation.outil_search = criteria
}
// Bornes de durée par défaut, reprises du premier résultat.
const durationBounds = createDurationBounds()
// Recherche paginée : résultats, pagination et actions.
const {
  items,
  page,
  pageCount,
  busy,
  error,
  search,
  searchSoon,
  go: goToPage
} = usePagedSearch({
  endpoint: config.endpoint,
  buildQuery: () => catalogQuery(props.kind, filters),
  onResult(result, query) {
    remember(withoutPaging(query))
    markedTerms.value = splitTerms(query.q || [])
    if (animations) durationBounds.apply(filters, result)
  }
})
// Relance la recherche (après un court délai) quand un filtre change.
watch(
  filters,
  () => {
    if (!durationBounds.consumeFill()) searchSoon()
  },
  { deep: true }
)
/**
 * Filtre les animations sur l'utilisateur connecté et relance la recherche.
 *
 * @returns {void} Rien.
 */
function searchMine() {
  filters.author = session.user.name
  search(true)
}
const { askConfirm } = useConfirm()
/**
 * Supprime un outil après confirmation, puis recharge la liste.
 *
 * @param {{ id: number }} item - Outil à supprimer.
 * @returns {Promise<void>} Rien.
 */
async function remove(item) {
  if (!(await askConfirm('Supprimer cet outil et détacher ses associations ?')))
    return
  try {
    await api(apiPath(config.endpoint.slice(1), item.id), { method: 'DELETE' })
    if (items.value.length === 1 && page.value > 1) page.value--
    await search()
  } catch (e) {
    error.value = e.message
  }
}
/**
 * Retire un média supprimé de la liste affichée, puis relance la recherche.
 *
 * @param {number} id - Identifiant du média supprimé.
 * @returns {void} Rien.
 */
function removeMedia(id) {
  items.value = items.value.filter((entry) => entry.id !== id)
  search()
}
/**
 * Reporte dans la liste les modifications d'un média.
 *
 * @param {object} updated - Média modifié.
 * @returns {void} Rien.
 */
function updateMedia(updated) {
  items.value = items.value.map((entry) =>
    entry.id === updated.id ? { ...entry, ...updated } : entry
  )
}
/**
 * Change de page et remonte en haut de la page (hors mode sélection).
 *
 * @param {number} target - Numéro de page.
 * @returns {Promise<void>} Rien.
 */
async function go(target) {
  if ((await goToPage(target)) && !props.picker)
    window.scrollTo({ top: 0, behavior: 'smooth' })
}
// Première recherche, puis chargement du thésaurus et des auteurs.
onMounted(async () => {
  await search()
  try {
    await catalog.load()
    if (animations) authors.value = (await api('/authors')).items
  } catch (e) {
    error.value = e.message
  }
})
</script>
<template>
  <div v-if="!picker" class="toolbar">
    <h1>{{ config.heading }}</h1>
    <NuxtLink v-if="session.canWrite" class="button" :to="config.createPath">{{
      config.createLabel
    }}</NuxtLink>
  </div>
  <div
    :class="[
      'catalog-layout',
      animations && 'with-sidebar',
      picker && 'catalog-picker',
      kind === 'outil' && 'tools-tint'
    ]"
  >
    <form class="card filters" @submit.prevent="search(true)">
      <div class="search-field">
        <label
          >Recherche<span class="search-row"
            ><input
              v-model="filters.text"
              type="search"
              maxlength="100"
              :placeholder="config.searchPlaceholder" />
            <PButton
              v-if="filters.text.trim()"
              type="button"
              class="secondary icon-button"
              title="Ajouter un critère de recherche (ET)"
              aria-label="Ajouter un critère de recherche"
              label="+"
              @click="filters.extraTerms.push('')"
          /></span>
        </label>
        <div
          v-for="(term, index) in filters.extraTerms"
          :key="index"
          class="search-row"
        >
          <input
            v-model="filters.extraTerms[index]"
            type="search"
            maxlength="100"
            placeholder="ET autre critère…"
            :aria-label="`Critère de recherche ${index + 2}`"
          />
          <PButton
            type="button"
            class="secondary icon-button"
            title="Retirer ce critère"
            aria-label="Retirer ce critère"
            label="×"
            @click="filters.extraTerms.splice(index, 1)"
          />
        </div>
      </div>
      <div v-if="animations" class="author-row">
        <AuthorCombobox v-model="filters.author" :authors="authors" />
        <PButton
          v-if="session.canWrite"
          type="button"
          class="secondary"
          label="Mes animations"
          @click="searchMine"
        />
      </div>
      <button
        v-if="animations"
        type="button"
        class="secondary filters-toggle"
        aria-controls="filter-boxes"
        :aria-expanded="filtersOpen"
        @click="filtersOpen = !filtersOpen"
      >
        <i
          :class="['pi', filtersOpen ? 'pi-times' : 'pi-bars']"
          aria-hidden="true"
        />Filtres
      </button>
      <div id="filter-boxes" :class="['filter-boxes', filtersOpen && 'open']">
        <TagPicker
          v-if="config.typeFamily"
          v-model="filters.types"
          v-model:excluded="filters.nonTypes"
          :items="catalog.family(config.typeFamily)"
          :legend="config.typeLegend"
        />
        <fieldset v-if="animations" class="status-box">
          <legend>Statut</legend>
          <label v-for="[value, label] in STATUSES" :key="value" class="check"
            ><TriCheck
              v-model="filters.statuses"
              v-model:excluded="filters.nonStatuses"
              :value="String(value)"
            />{{ label }}</label
          >
        </fieldset>
        <TagPicker
          v-if="kind === 'outil'"
          v-model="filters.difficulties"
          v-model:excluded="filters.nonDifficulties"
          :items="catalog.family('ref.difficulte')"
          legend="Difficulté"
        />
        <TagPicker
          v-for="group in config.filterGroups"
          :key="group"
          v-model="filters.tags"
          v-model:excluded="filters.nonTags"
          :items="catalog.family(group)"
          :legend="catalog.groupLabel(group)"
        >
          <div v-if="group === 'ref.duree'" class="duration-range">
            <span class="duration-range-title">Durée totale des séquences</span>
            <div class="duration-range-fields">
              <label
                >Entre
                <DurationStepper v-model="filters.durationMin" :max="100000" />
              </label>
              <label
                >et
                <DurationStepper v-model="filters.durationMax" :max="100000" />
                minutes
              </label>
            </div>
          </div>
        </TagPicker>
      </div>
    </form>
    <div class="catalog-results">
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <div v-if="busy" class="loading-overlay">
        <p role="status" class="loading-status">
          <span class="loader-bar" aria-hidden="true" />Recherche en cours…
        </p>
      </div>
      <div class="results-content" :inert="busy" :aria-busy="busy">
        <FilterSummary
          :included="summaryIncluded"
          :excluded="summaryExcluded"
        />
        <PaginationNav
          :page="page"
          :page-count="pageCount"
          :busy="busy"
          @go="go"
        />
        <SortLinks
          :mode="filters.sortMode"
          :desc="filters.sortDesc"
          @sort="toggleSort(filters, $event)"
        />
        <SequenceMedia
          v-if="thumbnails"
          :items="items"
          :query="mediaFilters"
          details
          @deleted="removeMedia"
          @updated="updateMedia"
        />
        <div v-else-if="animations" class="resource-list cards-list">
          <AnimationCard
            v-for="item in items"
            :key="item.id"
            :item="item"
            :terms="markedTerms"
          />
        </div>
        <div v-else class="tool-grid">
          <OutilCard
            v-for="item in items"
            :key="item.id"
            :item="item"
            :terms="markedTerms"
            :picker="picker"
            :selected="selected.includes(item.id)"
            @pick="emit('pick', $event)"
            @remove="remove"
          />
        </div>
        <p v-if="!busy && !items.length">Aucune ressource pour ces critères.</p>
        <PaginationNav
          :page="page"
          :page-count="pageCount"
          :busy="busy"
          @go="go"
        />
      </div>
    </div>
  </div>
</template>
