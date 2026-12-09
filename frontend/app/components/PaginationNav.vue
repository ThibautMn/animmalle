<script setup>
/**
 * Navigation par numéros de page, avec coupures (« … »).
 *
 * @prop {number} page - Page courante.
 * @prop {number} pageCount - Nombre de pages.
 * @prop {boolean} busy - Désactive la navigation pendant un chargement.
 * @emits go - Numéro de la page demandée.
 */
import { pageEntries } from '../../lib/search.mjs'
const props = defineProps({
  page: { type: Number, required: true },
  pageCount: { type: Number, required: true },
  busy: { type: Boolean, default: false }
})
defineEmits(['go'])
// Numéros de pages affichés (null = coupure).
const entries = computed(() => pageEntries(props.page, props.pageCount))
</script>
<template>
  <nav v-if="pageCount > 1" class="pagination" aria-label="Pagination">
    <PButton
      class="secondary"
      label="Précédente"
      :disabled="page === 1 || busy"
      @click="$emit('go', page - 1)"
    />
    <template v-for="(entry, index) in entries" :key="index">
      <span v-if="entry === null" class="pagination-gap">…</span>
      <PButton
        v-else
        class="secondary"
        :label="String(entry)"
        :disabled="busy"
        :aria-current="entry === page ? 'page' : undefined"
        :aria-label="`Page ${entry}`"
        @click="$emit('go', entry)"
      />
    </template>
    <PButton
      class="secondary"
      label="Suivante"
      :disabled="page >= pageCount || busy"
      @click="$emit('go', page + 1)"
    />
  </nav>
</template>
