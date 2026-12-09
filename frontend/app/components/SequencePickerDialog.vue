<script setup>
/**
 * Fenêtre modale listant toutes les séquences existantes pour en ajouter une copie à l'animation en cours.
 * Méthodes exposées : `open()` et `close()`.
 *
 * @emits add - Séquence choisie, à copier.
 */
import { formatMinutes, sequenceRefs } from '~~/lib/forms.mjs'
import { excerpt } from '~~/lib/text.mjs'
const emit = defineEmits(['add'])
const catalog = useCatalog()
// Élément <dialog> natif.
const dialog = ref(null)
// Liste montée seulement à l'ouverture.
const opened = ref(false)
// Texte recherché.
const text = ref('')
// Un filtre par famille de référence (partie, approche, modalité) : identifiants cochés.
const filters = ref(Object.fromEntries(sequenceRefs.map(([key]) => [key, []])))
// Correspondance entre champs de séquence et paramètres de requête.
const queryKeys = {
  fk_type_seq_id: 'type',
  fk_approche_id: 'approche',
  fk_modalite_id: 'modalite'
}
// Recherche paginée des séquences ; les mots saisis sont des critères distincts, tous requis.
const { items, total, page, pageCount, busy, error, search, searchSoon, go } =
  usePagedSearch({
    endpoint: '/sequences',
    buildQuery() {
      const query = {}
      // Chaque mot est un critère distinct : tous doivent être présents (ET).
      const terms = text.value.split(/\s+/).filter(Boolean)
      if (terms.length) query.q = terms
      for (const [key, name] of Object.entries(queryKeys))
        if (filters.value[key].length) query[name] = filters.value[key]
      return query
    }
  })
// Relance la recherche (page 1) quand le texte ou un filtre change.
watch(
  [text, filters],
  () => {
    page.value = 1
    searchSoon(false)
  },
  { deep: true }
)
/**
 * Ouvre la fenêtre, charge le thésaurus et lance la recherche.
 *
 * @returns {Promise<void>} Rien.
 */
async function open() {
  opened.value = true
  dialog.value.showModal()
  try {
    await catalog.load()
  } catch {
    // Les libellés resteront vides ; la liste reste utilisable.
  }
  await search()
}
/**
 * Ferme la fenêtre.
 *
 * @returns {void} Rien.
 */
function close() {
  dialog.value?.close()
}
defineExpose({ open, close })
</script>
<template>
  <dialog
    ref="dialog"
    class="media-add-dialog sequence-picker-dialog"
    aria-label="Ajouter une séquence existante"
    @close="opened = false"
    @click="$event.target === dialog && close()"
  >
    <div class="toolbar">
      <h2>Ajouter une séquence existante</h2>
      <PButton
        type="button"
        class="icon-button secondary dialog-close"
        aria-label="Fermer"
        title="Fermer"
        @click="close"
        ><ActionIcon name="close"
      /></PButton>
    </div>
    <div v-if="opened" class="sequence-picker">
      <div class="picker-filters">
        <label
          >Recherche<input
            v-model="text"
            type="search"
            maxlength="100"
            placeholder="Titre, objectifs, déroulement, animation…"
        /></label>
        <fieldset v-for="[key, family, label] in sequenceRefs" :key="key">
          <legend>{{ label }}</legend>
          <div class="picker-checks">
            <label
              v-for="term in catalog.family(family)"
              :key="term.id"
              class="check"
              ><input
                v-model="filters[key]"
                type="checkbox"
                :value="term.id"
              />{{ term.label }}</label
            >
          </div>
        </fieldset>
      </div>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <p aria-live="polite">{{ total }} séquence{{ total > 1 ? 's' : '' }}</p>
      <ul class="picker-results" :aria-busy="busy">
        <li v-for="seq in items" :key="seq.id" class="card">
          <div>
            <h3>{{ seq.titre }}</h3>
            <ul class="chips" aria-label="Caractéristiques">
              <li
                v-for="[key, , label] in sequenceRefs"
                :key="key"
                :title="label"
              >
                {{ catalog.label(seq[key]) }}
              </li>
              <li v-if="formatMinutes(seq.duree_minutes)">
                {{ formatMinutes(seq.duree_minutes) }}
              </li>
            </ul>
            <p>{{ excerpt(seq.objectifs || seq.description, 200) }}</p>
            <small>Animation : {{ seq.animation.titre }}</small>
          </div>
          <PButton
            type="button"
            label="Ajouter"
            data-tooltip="Ajoute une copie de cette séquence à l'animation"
            @click="emit('add', seq)"
          />
        </li>
      </ul>
      <p v-if="!busy && !items.length && !error">Aucune séquence trouvée.</p>
      <nav v-if="pageCount > 1" class="pagination" aria-label="Pagination">
        <PButton
          class="secondary"
          label="Précédente"
          :disabled="page === 1 || busy"
          @click="go(page - 1)"
        />
        <span>Page {{ page }} / {{ pageCount }}</span>
        <PButton
          class="secondary"
          label="Suivante"
          :disabled="page === pageCount || busy"
          @click="go(page + 1)"
        />
      </nav>
    </div>
  </dialog>
</template>
