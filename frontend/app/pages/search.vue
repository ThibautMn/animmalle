<script setup>
/**
 * Recherche générale : résultats par onglet (animations, outils, médias) avec filtres, compteurs et pagination.
 */
import { resourcePath } from '~~/lib/paths.mjs'
import { ANIMATION_FILTER_GROUPS } from '~~/lib/forms.mjs'
import { splitTerms } from '~~/lib/search.mjs'
import { STATUSES, statusLabel } from '~~/lib/status.mjs'
const catalog = useCatalog()
const route = useRoute()
// Onglets de résultats : clé (paramètre `onglet`) et libellé.
const tabs = [
  { key: 'animations', label: 'Animations' },
  { key: 'outils', label: 'Outils facilitateurs' },
  { key: 'media', label: 'Média' }
]
// Onglet actif (animations par défaut).
const kind = computed(() =>
  tabs.some((tab) => tab.key === route.query.onglet)
    ? route.query.onglet
    : 'animations'
)
// Texte recherché, lu dans l'adresse (`?q=`).
const queryText = computed(() =>
  typeof route.query.q === 'string' ? route.query.q.trim() : ''
)
// Mots de la recherche : tous doivent être trouvés.
const terms = computed(() => splitTerms(queryText.value))
// Filtres propres à chaque onglet (cases à cocher), conservés quand on change d'onglet.
const filters = reactive({
  animations: { statut: [], non_statut: [], tag: [], non_tag: [] },
  outils: { type: [], non_type: [], difficulte: [], non_difficulte: [] },
  media: { type: [], non_type: [], tag: [], non_tag: [] }
})
// Nombre de résultats par onglet.
const counts = ref(null)
// Recherche paginée sur `/search`, vidée quand la saisie ne contient aucun mot.
const {
  items,
  total,
  page,
  pageCount: page_count,
  busy,
  error,
  search,
  searchSoon,
  go: go_to_page
} = usePagedSearch({
  endpoint: '/search',
  buildQuery: () =>
    terms.value.length
      ? { q: queryText.value, kind: kind.value, ...filters[kind.value] }
      : null,
  clearOnError: true,
  onResult: (result) => (counts.value = result.counts),
  onClear: () => (counts.value = null)
})
// Relance la recherche quand un filtre change.
watch(filters, () => searchSoon(), { deep: true })
// Relance la recherche (page 1) quand le texte ou l'onglet change.
watch(
  () => [route.query.q, route.query.onglet],
  () => search(true)
)
// Première recherche, puis chargement du thésaurus.
onMounted(async () => {
  search(true)
  try {
    await catalog.load()
  } catch (e) {
    error.value = e.message
  }
})
/**
 * Change de page et remonte en haut de la page.
 *
 * @param {number} target - Numéro de page.
 * @returns {Promise<void>} Rien.
 */
async function go(target) {
  if (await go_to_page(target)) window.scrollTo({ top: 0, behavior: 'smooth' })
}
// Critères de la recherche de médias, pour les flèches de l'aperçu.
const mediaQuery = computed(() => ({ q: terms.value, ...filters.media }))
/**
 * Rassemble les libellés des filtres cochés de l'onglet actif.
 *
 * @param {string} prefix - '' pour les critères requis, 'non_' pour les exclus.
 * @returns {string[]} Libellés non vides.
 */
const summaryOf = (prefix = '') =>
  ['statut', 'tag', 'type', 'difficulte']
    .flatMap((key) =>
      (filters[kind.value][prefix + key] || []).map((id) =>
        key === 'statut' ? statusLabel(id) : catalog.label(id)
      )
    )
    .filter(Boolean)
// Libellés des critères requis.
const summaryIncluded = computed(() => summaryOf())
// Libellés des critères exclus.
const summaryExcluded = computed(() => summaryOf('non_'))
// Type de fiche correspondant à chaque onglet.
const RESOURCE_KINDS = {
  animations: 'animation',
  outils: 'outil',
  media: 'media'
}
/**
 * Construit l'adresse de la fiche d'un résultat.
 *
 * @param {{ id: number | string }} item - Résultat.
 * @returns {string} Adresse de la fiche.
 */
const link = (item) => resourcePath(RESOURCE_KINDS[kind.value], item.id)
</script>
<template>
  <div class="toolbar">
    <h1>Résultats de la recherche</h1>
  </div>
  <p v-if="!terms.length" class="muted">
    Saisissez un ou plusieurs mots dans la barre de recherche : tous doivent
    figurer dans le contenu, sans ordre imposé.
  </p>
  <template v-else>
    <p class="muted search-summary">
      Mots recherchés (tous requis) :
      <mark v-for="term in terms" :key="term" class="search-term">{{
        term
      }}</mark>
    </p>
    <div class="search-tabs" role="tablist" aria-label="Type de résultats">
      <NuxtLink
        v-for="tab in tabs"
        :key="tab.key"
        role="tab"
        :aria-selected="kind === tab.key"
        :class="['search-tab', { active: kind === tab.key }]"
        :to="{ path: '/search', query: { q: queryText, onglet: tab.key } }"
        replace
      >
        {{ tab.label }}
        <span v-if="counts" class="badge">{{ counts[tab.key] }}</span>
      </NuxtLink>
    </div>
    <div
      :class="[
        'catalog-layout with-sidebar',
        kind === 'outils' && 'tools-tint'
      ]"
    >
      <form
        class="card filters"
        aria-label="Filtres"
        @submit.prevent="search(true)"
      >
        <template v-if="kind === 'animations'">
          <fieldset class="status-box">
            <legend>Statut</legend>
            <label v-for="[value, label] in STATUSES" :key="value" class="check"
              ><TriCheck
                v-model="filters.animations.statut"
                v-model:excluded="filters.animations.non_statut"
                :value="String(value)"
              />{{ label }}</label
            >
          </fieldset>
          <TagPicker
            v-for="group in ANIMATION_FILTER_GROUPS"
            :key="group"
            v-model="filters.animations.tag"
            v-model:excluded="filters.animations.non_tag"
            :items="catalog.family(group)"
            :legend="catalog.groupLabel(group)"
          />
        </template>
        <template v-else-if="kind === 'outils'">
          <TagPicker
            v-model="filters.outils.type"
            v-model:excluded="filters.outils.non_type"
            :items="catalog.family('ref.type_outil')"
            legend="Type d'outil"
          />
          <TagPicker
            v-model="filters.outils.difficulte"
            v-model:excluded="filters.outils.non_difficulte"
            :items="catalog.family('ref.difficulte')"
            legend="Difficulté"
          />
        </template>
        <template v-else>
          <TagPicker
            v-model="filters.media.type"
            v-model:excluded="filters.media.non_type"
            :items="catalog.family('ref.type_mat')"
            legend="Types de ressources"
          />
          <TagPicker
            v-model="filters.media.tag"
            v-model:excluded="filters.media.non_tag"
            :items="catalog.family('ref.thematiques')"
            legend="Thématiques"
          />
        </template>
      </form>
      <div class="catalog-results" role="tabpanel">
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
          <p v-if="!busy && !error" class="muted" aria-live="polite">
            {{ total }} résultat{{ total > 1 ? 's' : '' }}
          </p>
          <PaginationNav
            :page="page"
            :page-count="page_count"
            :busy="busy"
            @go="go"
          />
          <SequenceMedia
            v-if="kind === 'media'"
            :items="items"
            :query="mediaQuery"
            details
            @deleted="
              (id) => {
                items = items.filter((entry) => entry.id !== id)
                search()
              }
            "
            @updated="
              (updated) =>
                (items = items.map((entry) =>
                  entry.id === updated.id ? { ...entry, ...updated } : entry
                ))
            "
          />
          <div v-else class="resource-list cards-list search-results">
            <article v-for="item in items" :key="item.id" class="card">
              <div class="card-title-row">
                <h2>
                  <NuxtLink :to="link(item)"
                    ><HighlightedText
                      :text="item.titre || item.nom"
                      :terms="terms"
                  /></NuxtLink>
                </h2>
                <span class="duration-badges">
                  <span
                    v-if="kind === 'animations'"
                    class="badge"
                    :class="`statut-${item.statut}`"
                    >{{ statusLabel(item.statut) }}</span
                  >
                  <span
                    v-if="
                      catalog.label(
                        item.fk_type_outil_id || item.fk_type_mat_id
                      )
                    "
                    class="badge duration-badge"
                    >{{
                      catalog.label(
                        item.fk_type_outil_id || item.fk_type_mat_id
                      )
                    }}</span
                  >
                  <span v-if="item.extension" class="badge duration-badge">{{
                    item.extension
                  }}</span>
                </span>
              </div>
              <p v-if="kind === 'animations'" class="pictos">
                <PictoIcon v-for="tag in item.tags" :id="tag" :key="tag" />
              </p>
              <p v-if="item.debut" class="search-start">
                <HighlightedText :text="item.debut" :terms="terms" />
              </p>
              <ul v-if="item.extraits?.length" class="search-snippets">
                <li v-for="(extract, index) in item.extraits" :key="index">
                  <span class="snippet-source">{{ extract.source }}</span>
                  <span class="snippet-text"
                    ><HighlightedText :text="extract.text" :terms="terms"
                  /></span>
                </li>
              </ul>
              <p v-if="kind === 'animations'" class="muted">
                {{ item.auteurs }}
              </p>
            </article>
          </div>
          <p v-if="!busy && !error && !items.length">
            Aucun résultat pour ces critères.
          </p>
          <PaginationNav
            :page="page"
            :page-count="page_count"
            :busy="busy"
            @go="go"
          />
        </div>
      </div>
    </div>
  </template>
</template>
