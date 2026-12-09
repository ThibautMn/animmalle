<script setup>
/**
 * Une séquence du brouillon d'une animation, en modification. `seq` est modifiée directement.
 *
 * @prop {object} seq - Séquence éditée.
 * @prop {number} index - Position de la séquence (à partir de 0).
 * @prop {number} count - Nombre de séquences.
 * @prop {object} outils - Fiches des outils, par identifiant.
 * @prop {object} media - Fiches des médias, par identifiant.
 * @emits move - Déplacement de la séquence.
 * @emits remove - Retrait de la séquence.
 * @emits add-outil - Demande d'ajout d'un outil.
 */
import { sequenceFields, sequenceRefs, moveSequence } from '~~/lib/forms.mjs'
const props = defineProps({
  seq: { type: Object, required: true },
  index: { type: Number, required: true },
  count: { type: Number, required: true },
  outils: { type: Object, required: true },
  media: { type: Object, required: true }
})
defineEmits(['move', 'remove', 'add-outil'])
const catalog = useCatalog()
/**
 * Retire un outil de la séquence.
 *
 * @param {number} index - Position de l'outil dans la séquence.
 * @returns {void} Rien ; la séquence est modifiée.
 */
function removeOutil(index) {
  props.seq.outils.splice(index, 1)
}
</script>
<template>
  <li class="sequence" :class="catalog.sequenceKind(seq)">
    <div class="rail" aria-hidden="true">
      <span class="rail-label">{{ catalog.label(seq.fk_type_seq_id) }}</span>
    </div>
    <span class="step" aria-hidden="true">{{ index + 1 }}</span>
    <article class="card">
      <header class="seq-edit-head">
        <input
          v-model="seq.titre"
          class="seq-title-input"
          aria-label="Titre de la séquence *"
          :title="`Séquence ${index + 1}`"
          placeholder="Titre de la séquence *"
          required
          maxlength="100"
        />
        <ReorderTools
          kind="sequence"
          :index="index"
          :count="count"
          @move="$emit('move', $event)"
          @remove="$emit('remove')"
        />
      </header>
      <div class="grid seq-refs">
        <RefSelect
          v-for="[key, family, label] in sequenceRefs"
          :key="key"
          v-model="seq[key]"
          :items="catalog.family(family)"
          :label="label + ' *'"
          required
        />
        <div>
          <label :for="`seq-duree-${index}`">Durée (minutes) *</label>
          <DurationStepper
            :id="`seq-duree-${index}`"
            v-model="seq.duree_minutes"
            :min="1"
            :step-floor="5"
            :max="1440"
            required
          />
        </div>
      </div>
      <fieldset
        v-for="[key, label] in sequenceFields"
        :key="key"
        class="block block-sequence"
        :class="`block-seq-${key}`"
      >
        <legend>{{ label }}</legend>
        <RichEditor v-model="seq[key]" :label="label" />
      </fieldset>
      <div class="seq-outils">
        <div
          v-for="(id, outilIndex) in seq.outils"
          :key="id"
          class="animation-outil"
        >
          <ReorderTools
            kind="outil"
            :index="outilIndex"
            :count="seq.outils.length"
            @move="moveSequence(seq.outils, outilIndex, $event)"
            @remove="removeOutil(outilIndex)"
          />
          <OutilSheet v-if="outils[id]" :item="outils[id]" embedded />
        </div>
        <div class="tip-above tip-start">
          <PButton
            type="button"
            class="secondary"
            label="Ajouter un outil facilitateur"
            data-tooltip="Choisit un outil facilitateur à ajouter à cette séquence"
            @click="$emit('add-outil')"
          />
        </div>
      </div>
      <MediaEditor v-model="seq.materiel" :media="media" />
    </article>
  </li>
</template>
<style scoped src="~/assets/fiche-block.css"></style>
<style scoped src="~/assets/fiche-sequence.css"></style>
<style scoped>
.animation-outil {
  display: grid;
  gap: 6px;
}
.animation-outil .seq-tools {
  justify-self: end;
}
.seq-edit-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.seq-title-input {
  flex: 1;
  margin: 0;
  font-size: 1.17rem;
  font-weight: 600;
}
.seq-refs {
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 0 12px;
  margin-top: 4px;
}
</style>
