<script setup>
/**
 * Page d'un média : consultation, import et modification.
 */
import { mediaFields, mediaPayload, newMedia } from '~~/lib/forms.mjs'
import { guessMediaType } from '~~/lib/mediatype.mjs'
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
  kind: 'media',
  base: '/media',
  listPath: '/materials',
  newItem: newMedia,
  payloadOf: mediaPayload,
  deleteMessage: 'Supprimer ce média et détacher ses associations ?'
})
/**
 * Prend le fichier choisi. À l'import, le type est proposé d'après le format du fichier ; il reste modifiable. En modification d'un média existant, le type enregistré est conservé.
 *
 * @param {Event} event - Événement de changement du champ de fichier.
 * @returns {void} Rien.
 */
function onFile(event) {
  file.value = event.target.files[0] || null
  if (!file.value || !creating) return
  draft.value.fk_type_mat_id =
    guessMediaType(file.value.name, catalog.family('ref.type_mat')) ??
    draft.value.fk_type_mat_id
}
</script>
<template>
  <NuxtLink to="/materials">← Retour aux ressources</NuxtLink>
  <p v-if="error" role="alert" class="error">{{ error }}</p>
  <p v-if="busy" role="status">Chargement…</p>
  <template v-if="draft"
    ><form v-if="editing" @submit.prevent="save">
      <h1>
        {{ creating ? 'Importer une ressource' : 'Modifier la ressource' }}
      </h1>
      <fieldset :disabled="busy">
        <label
          >Nom *<input v-model="draft.nom" required maxlength="100" /></label
        ><RefSelect
          v-model="draft.fk_type_mat_id"
          :items="catalog.family('ref.type_mat')"
          label="Type *"
          required
        /><TextFields v-model="draft" :fields="mediaFields" /><TagPicker
          v-model="draft.thematiques"
          :items="catalog.family('ref.thematiques')"
          legend="Thématiques"
        /><label>Pièce jointe<input type="file" @change="onFile" /></label>
        <p v-if="!creating && file">
          La notice est enregistrée avant le remplacement du fichier ; vous
          pourrez réessayer si le transfert échoue.
        </p>
        <div class="tip-above tip-start form-buttons">
          <PButton
            type="submit"
            label="Enregistrer"
            data-tooltip="Enregistre les modifications de la ressource"
          /><PButton
            v-if="!creating"
            type="button"
            class="secondary"
            label="Annuler"
            data-tooltip="Abandonne les modifications et revient à la fiche"
            @click="cancel"
          />
        </div>
      </fieldset>
    </form>
    <template v-else
      ><ResourceActions
        kind="media"
        :path="path"
        :name="item.nom"
        :can-edit="canEdit"
        :busy="busy"
        @edit="editing = true"
        @remove="remove"
      />
      <header class="toolbar">
        <div class="tool-title">
          <h1>{{ item.nom }}</h1>
          <p>{{ item.date_modif }}</p>
        </div>
        <span class="tool-badges">
          <span class="badge">{{ catalog.label(item.fk_type_mat_id) }}</span>
        </span>
      </header>
      <MediaPreview v-if="item.has_file" :id="item.id" />
      <section v-for="[key, label] in mediaFields" :key="key" class="card">
        <h2>{{ label }}</h2>
        <RichText v-if="item[key]" :text="item[key]" />
        <p v-else class="prose">Non renseigné</p>
      </section>
      <p class="pictos">
        <PictoIcon
          v-for="tag in item.thematiques"
          :id="tag"
          :key="tag"
          :size="40"
        />
      </p>
      <p>{{ item.thematiques.map(catalog.label).join(' · ') }}</p></template
    ></template
  >
</template>
