<script setup>
/**
 * Une séquence d'une fiche animation en consultation.
 *
 * @prop {object} seq - Séquence affichée.
 * @prop {number} index - Position de la séquence (à partir de 0).
 * @prop {object} outils - Fiches des outils, par identifiant.
 * @prop {object} media - Fiches des médias, par identifiant.
 */
import { sequenceFields, sequenceRefs, formatMinutes } from '~~/lib/forms.mjs'
defineProps({
  seq: { type: Object, required: true },
  index: { type: Number, required: true },
  outils: { type: Object, required: true },
  media: { type: Object, required: true }
})
const catalog = useCatalog()
</script>
<template>
  <li
    :id="`seq-${index + 1}`"
    class="sequence"
    :class="catalog.sequenceKind(seq)"
  >
    <div class="rail">
      <span class="rail-label">{{ catalog.label(seq.fk_type_seq_id) }}</span>
    </div>
    <span class="step" aria-hidden="true">{{ index + 1 }}</span>
    <article class="card">
      <header>
        <h3>{{ seq.titre }}</h3>
        <ul class="chips" aria-label="Caractéristiques">
          <li
            v-for="[key, , label] in sequenceRefs.slice(1)"
            v-show="seq[key]"
            :key="key"
            :title="label"
          >
            {{ catalog.label(seq[key]) }}
          </li>
          <li
            v-show="formatMinutes(seq.duree_minutes)"
            class="chip-duration"
            title="Durée"
          >
            {{ formatMinutes(seq.duree_minutes) }}
          </li>
        </ul>
      </header>
      <fieldset
        v-for="[key, label] in sequenceFields"
        v-show="seq[key]"
        :key="key"
        class="block block-sequence"
        :class="`block-seq-${key}`"
      >
        <legend>{{ label }}</legend>
        <RichText :text="seq[key]" />
      </fieldset>
      <div v-if="seq.outils.length" class="seq-outils">
        <OutilSheet
          v-for="id in seq.outils"
          :key="id"
          :item="outils[id] || { id }"
          embedded
        />
      </div>
      <div v-if="seq.materiel.length">
        <h4>Médias</h4>
        <SequenceMedia :items="seq.materiel.map((id) => media[id])" />
      </div>
    </article>
  </li>
</template>
<style scoped src="~/assets/fiche-block.css"></style>
<style scoped src="~/assets/fiche-sequence.css"></style>
<style scoped>
.sequence h3 {
  margin: 0 0 8px;
}
.sequence h4 {
  margin: 14px 0 4px;
  font-size: 0.8rem;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--c-muted);
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.chips li {
  padding: 2px 10px;
  border-radius: 20px;
  background: var(--c-primary-soft);
  color: var(--c-primary-dark);
  font-size: 0.85rem;
}
.chips .chip-duration {
  background: var(--c-primary-mid);
  font-weight: 600;
}
/* Tablette : pastilles réduites. */
@media screen and (min-width: 761px) and (max-width: 1180px) {
  .chips li {
    padding: 1px 8px;
    font-size: 0.75rem;
  }
}
</style>
