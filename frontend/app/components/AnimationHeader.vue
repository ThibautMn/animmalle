<script setup>
/**
 * En-tête collant d'une fiche animation : titre, statut et actions de consultation ou d'édition.
 *
 * @prop {object} item - État enregistré de la fiche : il détermine les actions proposées.
 * @prop {object} draft - Brouillon en cours de saisie ; le titre et l'état y sont modifiés directement.
 * @prop {boolean} editing - Édition en cours.
 * @prop {boolean} creating - Création d'une nouvelle fiche.
 * @prop {boolean} canEdit - L'utilisateur peut modifier la fiche.
 * @prop {boolean} busy - Désactive les actions pendant une requête.
 * @prop {string} path - Adresse d'API de l'animation.
 * @emits edit - Passer en édition.
 * @emits cancel - Abandonner les modifications.
 * @emits validate - Demander la validation de la fiche.
 * @emits reassign - Ouvrir le changement d'auteur.
 * @emits remove - Supprimer la fiche.
 */
import { useSessionStore } from '~/stores/session'
import { statusLabel } from '~~/lib/status.mjs'
const props = defineProps({
  // État enregistré de la fiche : il détermine les actions proposées.
  item: { type: Object, required: true },
  // Brouillon en cours de saisie ; le titre et l'état y sont modifiés directement.
  draft: { type: Object, required: true },
  editing: Boolean,
  creating: Boolean,
  canEdit: Boolean,
  busy: Boolean,
  // Adresse d'API de l'animation.
  path: { type: String, required: true }
})
const emit = defineEmits(['edit', 'cancel', 'validate', 'reassign', 'remove'])
// Session, pour les droits de l'utilisateur.
const session = useSessionStore()
// Vrai si la fiche est un brouillon (statut 3).
const isDraft = computed(() => props.item.statut === 3)
// Vrai si le statut permet de choisir entre « validée » et « à valider » (statuts 1 et 2).
const hasStateChoice = computed(() => [1, 2].includes(props.item.statut))
// Menu déroulant « Autres actions ».
const menu = ref(null)
/**
 * Referme le menu « Autres actions » puis déclenche l'action choisie.
 *
 * @param {string} event - Nom de l'événement à émettre.
 * @returns {void} Rien.
 */
function fromMenu(event) {
  menu.value.open = false
  emit(event)
}
/**
 * Ouvre la boîte d'impression du navigateur.
 *
 * @returns {void} Rien.
 */
function print() {
  window.print()
}
// Élément de l'en-tête, dont la hauteur est publiée dans `--fiche-h`.
const headEl = ref(null)
useCssSizeVar(headEl, '--fiche-h')
</script>
<template>
  <header ref="headEl" class="fiche-head">
    <div class="fiche-title">
      <template v-if="editing">
        <input
          v-model="draft.titre"
          form="fiche-form"
          class="title-input"
          aria-label="Titre *"
          placeholder="Titre de l’animation *"
          required
          maxlength="100"
        />
      </template>
      <template v-else>
        <h1>{{ item.titre }}</h1>
        <span class="badge" :class="`statut-${item.statut}`">{{
          statusLabel(item.statut)
        }}</span>
      </template>
    </div>
    <p v-if="editing" class="muted">
      {{ creating ? 'Création d’une animation' : 'Modification' }} · le titre et
      les références des séquences sont obligatoires.
    </p>
    <p v-else class="muted">
      {{ item.auteurs }} · modifiée le {{ item.date_modif }}
    </p>
    <div v-if="editing" class="actions edit-actions tip-below tip-start">
      <template v-if="isDraft">
        <PButton
          type="submit"
          form="fiche-form"
          class="secondary"
          label="Enregistrer le brouillon"
          data-tooltip="Enregistre votre travail sans prévenir les administrateurs : vous pourrez le compléter plus tard"
          :disabled="busy"
          @click="draft.statut = 3"
        />
        <PButton
          type="submit"
          form="fiche-form"
          label="Finaliser"
          data-tooltip="Enregistre la version finale et prévient les administrateurs pour qu'ils valident l'animation"
          :disabled="busy"
          @click="draft.statut = 2"
        />
      </template>
      <PButton
        v-else
        type="submit"
        form="fiche-form"
        label="Enregistrer"
        data-tooltip="Enregistre les modifications de l'animation"
        :disabled="busy"
      />
      <PButton
        v-if="!creating"
        type="button"
        class="secondary"
        label="Annuler"
        data-tooltip="Abandonne les modifications et revient à la fiche"
        @click="emit('cancel')"
      />
      <label v-if="hasStateChoice" class="state-field"
        >État<select v-model="draft.statut" form="fiche-form">
          <option :value="3">Brouillon</option>
          <option :value="2">Complète, à valider</option>
          <option v-if="session.is_admin" :value="1">Validée</option>
          <option v-if="session.is_admin" :value="4">Archivée</option>
        </select></label
      >
    </div>
    <div v-else class="actions tip-below tip-start">
      <PButton
        v-if="canEdit"
        label="Modifier"
        data-tooltip="Passe la fiche en mode modification"
        :disabled="busy"
        @click="emit('edit')"
      /><PButton
        v-if="session.is_admin && item.statut !== 1"
        label="Valider"
        data-tooltip="Marque l'animation comme validée (réservé aux administrateurs)"
        :disabled="busy"
        @click="emit('validate')"
      /><DownloadButton
        :path="`${path}/download`"
        :filename="`${item.titre}.zip`"
        label="Télécharger le kit"
        data-tooltip="Télécharge l'animation et ses médias dans une archive ZIP"
        icon="pi-box"
        show-label
      /><PButton
        class="icon-button"
        aria-label="Imprimer"
        data-tooltip="Ouvre la fenêtre d'impression de la fiche"
        @click="print"
        ><ActionIcon name="print"
      /></PButton>
      <details v-if="canEdit || session.is_admin" ref="menu" class="more">
        <summary
          class="icon-button"
          aria-label="Autres actions"
          data-tooltip="Réattribuer ou supprimer l'animation"
        >
          <ActionIcon name="more" />
        </summary>
        <ul>
          <li v-if="session.is_admin">
            <button
              type="button"
              :disabled="busy"
              @click="fromMenu('reassign')"
            >
              Réattribuer la fiche…
            </button>
          </li>
          <li v-if="canEdit">
            <button
              type="button"
              class="danger-item"
              :disabled="busy"
              @click="fromMenu('remove')"
            >
              Supprimer l’animation
            </button>
          </li>
        </ul>
      </details>
    </div>
  </header>
</template>
<style scoped>
.fiche-head {
  position: sticky;
  top: var(--site-h, 0px);
  z-index: 15;
  margin: 0 0 20px;
  padding: 12px 0 8px;
  border-bottom: 1px solid var(--c-line);
  background: var(--c-bg);
}
.fiche-title {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}
.fiche-title h1 {
  margin: 0;
}
.fiche-head p {
  margin: 4px 0 12px;
}
.title-input {
  flex: 1;
  min-width: min(100%, 320px);
  margin: 0;
  font-size: 1.5rem;
  font-weight: 500;
}
.state-field {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
}
.state-field select {
  width: auto;
  margin: 0;
}
.fiche-head :deep(.icon-button) {
  min-width: 40px;
  min-height: 40px;
  padding: 8px;
  background: var(--c-primary-soft);
  color: var(--c-primary-dark);
}
.fiche-head :deep(.icon-button.danger) {
  background: var(--c-primary-soft);
  color: var(--c-danger);
}
.fiche-head .actions {
  align-items: center;
  gap: 8px;
}
/* Téléphone : les info-bulles d'édition s'alignent sur la barre pour rester à l'écran. */
@media screen and (max-width: 600px) {
  .edit-actions :deep([data-tooltip]) {
    position: static;
  }
}
/* Téléphone : titre et ligne de l'auteur plus petits. */
@media screen and (max-width: 760px) {
  .fiche-title h1,
  .title-input {
    font-size: 1.35rem;
  }
  .fiche-head p {
    font-size: 0.85rem;
  }
}
.more {
  position: relative;
}
.more summary {
  display: grid;
  place-items: center;
  list-style: none;
  cursor: pointer;
  border-radius: var(--radius);
}
.more summary::-webkit-details-marker {
  display: none;
}
.more ul {
  position: absolute;
  right: 0;
  z-index: 10;
  min-width: 220px;
  margin: 4px 0 0;
  padding: 4px;
  list-style: none;
  background: var(--c-surface);
  border: 1px solid var(--c-line);
  border-radius: var(--radius);
  box-shadow: var(--shadow-hover);
}
.more li button {
  width: 100%;
  padding: 8px 12px;
  border: 0;
  background: transparent;
  color: var(--c-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
  border-radius: var(--radius);
}
.more li button:hover:not(:disabled) {
  background: var(--c-primary-soft);
}
.more .danger-item {
  color: var(--c-danger);
}
@media print {
  .more {
    display: none;
  }
}
</style>
