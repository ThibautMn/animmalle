<script setup>
import { fileKind, kindFromTypeLabel } from '~~/lib/files.mjs'
import { resourcePath } from '~~/lib/paths.mjs'
import { fetchThumbnail } from '~~/lib/thumbnail.mjs'

const props = defineProps({
  items: { type: Array, required: true },
  // Ressource de l'API : '/media' ou '/outils'.
  base: { type: String, default: '/media' },
  // Vignettes seules, sans légende.
  bare: Boolean,
  editable: Boolean,
  // Mode choix : la vignette est un bouton qui sélectionne le média.
  selectable: Boolean,
  // Fenêtre d'aperçu avec le formulaire d'informations du média.
  details: Boolean,
  // Critères de la liste filtrée, pour naviguer entre médias dans l'aperçu.
  query: { type: Object, default: null }
})
const emit = defineEmits(['remove', 'select', 'updated', 'deleted'])
const api = useApi()
const { askConfirm } = useConfirm()
const catalog = useCatalog()
const thumbnails = useObjectUrls()
const sources = thumbnails.urls
const errors = ref({})
// Fenêtres d'aperçu par média, pour ouvrir l'aperçu depuis le titre.
const previews = {}
let disposed = false
const items = computed(() => props.items.filter(Boolean))
// Formats dont le backend fournit une vignette ou un aperçu.
const THUMBNAILED = ['image', 'video', 'pdf', 'presentation', 'document']
const PREVIEWABLE = [
  'image',
  'video',
  'audio',
  'pdf',
  'presentation',
  'document',
  'spreadsheet'
]
function kind(item) {
  const found = fileKind(item.extension)
  if (found !== 'file') return found
  return kindFromTypeLabel(
    catalog.label(item.fk_type_mat_id || item.fk_type_mat_outil_id)
  )
}
// Vignette réelle quand elle est disponible ; sinon tuile avec l'icône du format.
function showsImage(item) {
  return THUMBNAILED.includes(kind(item)) && Boolean(sources[item.id])
}
function showsError(item) {
  return kind(item) === 'image' && Boolean(errors.value[item.id])
}
function loading(item) {
  return (
    THUMBNAILED.includes(kind(item)) &&
    !sources[item.id] &&
    !errors.value[item.id]
  )
}
async function askRemove(item) {
  if (await askConfirm(`Retirer le média « ${item.nom} » ?`))
    emit('remove', item.id)
}
// Un outil et un média peuvent porter le même identifiant : le lien doit garder le type.
const fichePath = (item) =>
  resourcePath(props.base === '/outils' ? 'outil' : 'media', item.id)
function extensionLabel(item) {
  return (item.extension || '').toUpperCase()
}
async function loadThumbnails() {
  await Promise.all(
    items.value
      .filter(
        (item) =>
          THUMBNAILED.includes(kind(item)) &&
          !sources[item.id] &&
          !errors.value[item.id]
      )
      .map(async (item) => {
        try {
          // Vignette légère ; l'original n'est chargé qu'à l'ouverture de l'aperçu.
          const blob = await fetchThumbnail(api, props.base, item.id)
          if (!disposed) thumbnails.set(item.id, blob)
        } catch (error) {
          if (!disposed) errors.value[item.id] = error.message
        }
      })
  )
}
onMounted(loadThumbnails)
// L'extension fait partie de la clé : une fiche complétée après coup (séquence copiée) déclenche la vignette.
watch(
  () =>
    items.value
      .map(
        (item) =>
          `${item.id}.${item.extension || ''}.${item.fk_type_mat_id || ''}`
      )
      .join(','),
  loadThumbnails
)
onBeforeUnmount(() => {
  disposed = true
})
</script>
<template>
  <div v-if="items.length || editable" class="sequence-images">
    <figure
      v-for="item in items"
      :key="item.id"
      :class="{ 'has-remove': editable && !selectable }"
    >
      <button
        v-if="editable && !selectable"
        type="button"
        class="thumb-remove"
        :aria-label="`Retirer ${item.nom}`"
        data-tooltip="Retirer ce média"
        @click="askRemove(item)"
      >
        <ActionIcon name="close" />
      </button>
      <p v-if="showsError(item)" role="alert">{{ errors[item.id] }}</p>
      <p v-else-if="loading(item)" role="status">Chargement…</p>
      <span v-else-if="selectable" class="selectable-thumb">
        <MediaPreview
          v-if="PREVIEWABLE.includes(kind(item))"
          :id="item.id"
          icon
          class="thumbnail-preview"
        >
          <MediaTile
            :item="item"
            :kind="kind(item)"
            :source="sources[item.id]"
            :image="showsImage(item)"
            :extension="extensionLabel(item)"
          />
        </MediaPreview>
        <span v-else class="thumbnail-preview">
          <MediaTile
            :item="item"
            :kind="kind(item)"
            :source="sources[item.id]"
            :image="showsImage(item)"
            :extension="extensionLabel(item)"
          />
        </span>
        <button
          type="button"
          class="add-media-button"
          data-tooltip="Ajouter le média"
          :aria-label="`Ajouter le média ${item.nom}`"
          @click="emit('select', item)"
        >
          <ActionIcon name="add" />
        </button>
      </span>
      <MediaPreview
        v-else-if="PREVIEWABLE.includes(kind(item))"
        :id="item.id"
        :base="base"
        icon
        :ref="(component) => (previews[item.id] = component)"
        :details="details"
        :query="query"
        class="thumbnail-preview"
        @updated="emit('updated', $event)"
        @deleted="emit('deleted', $event)"
      >
        <MediaTile
          :item="item"
          :kind="kind(item)"
          :source="sources[item.id]"
          :image="showsImage(item)"
          :extension="extensionLabel(item)"
        />
      </MediaPreview>
      <NuxtLink v-else :to="fichePath(item)" class="file-tile-link">
        <span :class="['file-tile', `file-tile--${kind(item)}`]">
          <FileTypeIcon :kind="kind(item)" />
          <span v-if="extensionLabel(item)" class="file-ext">{{
            extensionLabel(item)
          }}</span>
        </span>
      </NuxtLink>
      <figcaption v-if="selectable">{{ item.nom }}</figcaption>
      <figcaption v-else-if="!bare">
        <a
          v-if="details && PREVIEWABLE.includes(kind(item))"
          href="#"
          @click.prevent="previews[item.id]?.preview()"
          >{{ item.nom }}</a
        >
        <NuxtLink v-else :to="fichePath(item)">{{ item.nom }}</NuxtLink>
        <DownloadButton
          :path="`${base}/${item.id}/file`"
          icon="download"
          :label="`Télécharger ${item.nom}`"
        />
      </figcaption>
    </figure>
    <slot />
  </div>
</template>
