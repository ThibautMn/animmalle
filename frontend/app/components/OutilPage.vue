<script setup>
// Page d'un outil facilitateur : consultation (`OutilSheet`) et modification.
import { toPlainText } from '../../lib/richtext.mjs'
import { newOutil, outilFields, outilPayload } from '../../lib/forms.mjs'
import { resourcePath } from '../../lib/paths.mjs'
const route = useRoute()
const {
  creating,
  path,
  item,
  file,
  draft,
  editing,
  canEdit,
  busy,
  error,
  catalog,
  save,
  remove,
  cancel
} = useResourcePage({
  kind: 'outil',
  base: '/outils',
  listPath: '/outils',
  newItem: newOutil,
  payloadOf: outilPayload,
  deleteMessage: 'Supprimer cet outil et détacher ses associations ?',
  // Sans pièce jointe, le type de pièce jointe n'a pas de sens (et peut être une valeur historique invalide).
  beforeSave: ({ draft, item, file }) => {
    if (!file && !item.has_file) draft.fk_type_mat_outil_id = null
  },
  afterLoad: () => loadNeighbors()
})
const { neighbors, loadNeighbors } = useNeighbors(`/outils/${route.params.id}`, 'outil_search')
// Le matériel est saisi à part, dans la colonne latérale.
const fields = outilFields.filter(([key]) => key !== 'materiel')
const fileDialog = ref(null)
function pickFile({ file: picked, typeId }) {
  file.value = picked
  draft.value.fk_type_mat_outil_id = typeId
}
</script>
<template>
  <NuxtLink to="/outils">← Retour aux ressources</NuxtLink>
  <nav v-if="neighbors && !editing" class="fiche-nav" aria-label="Outils voisins">
    <NuxtLink
      v-if="neighbors.previous"
      class="nav-arrow nav-prev"
      :to="resourcePath('outil', neighbors.previous.id)"
      :aria-label="`Outil précédent : ${neighbors.previous.nom}`"
      :data-tooltip="`Passe à l'outil précédent : ${neighbors.previous.nom}`"
      >‹</NuxtLink
    >
    <NuxtLink
      v-if="neighbors.next"
      class="nav-arrow nav-next"
      :to="resourcePath('outil', neighbors.next.id)"
      :aria-label="`Outil suivant : ${neighbors.next.nom}`"
      :data-tooltip="`Passe à l'outil suivant : ${neighbors.next.nom}`"
      >›</NuxtLink
    >
  </nav>
  <p v-if="error" role="alert" class="error">{{ error }}</p>
  <p v-if="busy" role="status">Chargement…</p>
  <template v-if="draft"
    ><form v-if="editing" @submit.prevent="save">
      <fieldset :disabled="busy" class="tool-edit">
        <div class="tool-sheet tools-tint">
          <header class="toolbar tool-header">
            <div class="tool-title tool-title-edit">
              <div class="tool-name-row">
                <input
                  v-model="draft.nom"
                  class="tool-name-input"
                  required
                  maxlength="100"
                  placeholder="Nom de l’outil"
                  aria-label="Nom de l’outil (obligatoire)"
                /><span class="required-mark" aria-hidden="true">*</span>
              </div>
              <div class="tool-refs">
                <RefSelect
                  v-model="draft.fk_type_outil_id"
                  :items="catalog.family('ref.type_outil')"
                  label="Type *"
                  required
                /><RefSelect
                  v-model="draft.difficulte_id"
                  :items="catalog.family('ref.difficulte')"
                  label="Difficulté"
                />
              </div>
            </div>
          </header>
          <div class="tool-body">
            <div class="tool-main">
              <fieldset
                v-for="[key, label] in fields"
                :key="key"
                :class="['tool-block', key === 'variante' && 'tool-block-variante']"
              >
                <legend>{{ label }}</legend>
                <RichEditor v-model="draft[key]" :label="label" />
              </fieldset>
            </div>
            <aside class="tool-side">
              <OutilAttachment
                v-if="item.has_file || file"
                :item="item"
                :file="file"
                @edit="fileDialog.open()"
                @clear="file = null"
              />
              <figure v-else class="media-add">
                <button
                  type="button"
                  class="media-add-tile"
                  data-tooltip="Choisit un fichier ou un média de la bibliothèque à joindre à l'outil"
                  @click="fileDialog.open()"
                >
                  <ActionIcon name="add" />
                  <span>Ajouter un média</span>
                </button>
              </figure>
              <fieldset class="tool-block tool-block-materiel">
                <legend>Matériel</legend>
                <RichEditor v-model="draft.materiel" label="Matériel" simple />
              </fieldset>
            </aside>
          </div>
        </div>
        <p v-if="!creating && file">
          La notice est enregistrée avant le remplacement du fichier ; vous
          pourrez réessayer si le transfert échoue.
        </p>
        <PButton
          type="submit"
          label="Enregistrer"
          data-tooltip="Enregistre les modifications de la fiche"
        /><PButton
          v-if="!creating"
          type="button"
          class="secondary"
          label="Annuler"
          data-tooltip="Abandonne les modifications et revient à la fiche"
          @click="cancel"
        />
      </fieldset>
    </form>
    <template v-else
      ><ResourceActions
        kind="outil"
        :class="{ 'actions-narrow': item.has_file || toPlainText(item.materiel) }"
        :path="path"
        :name="item.nom"
        :can-edit="canEdit"
        :busy="busy"
        @edit="editing = true"
        @remove="remove"
      />
      <OutilSheet :item="item" /></template
  ></template>
  <MediaAddDialog
    v-if="draft"
    ref="fileDialog"
    tool
    :type-id="draft.fk_type_mat_outil_id"
    @pick-file="pickFile"
  />
</template>
