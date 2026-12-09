<script setup>
/**
 * Pièce jointe d'un outil en édition : vignette (fichier enregistré ou fichier choisi, avant enregistrement) ; un clic ouvre la fenêtre de remplacement.
 *
 * @prop {object} item - Outil édité.
 * @prop {File | null} file - Fichier choisi, pas encore enregistré.
 * @emits edit - Ouvrir la fenêtre de remplacement.
 * @emits clear - Annuler le remplacement par le fichier choisi.
 * @emits remove - Retirer la pièce jointe enregistrée.
 */
import { fileExtension, fileKind } from '~~/lib/files.mjs'
import { fetchThumbnail } from '~~/lib/thumbnail.mjs'

const props = defineProps({
  item: { type: Object, required: true },
  file: { type: Object, default: null }
})
const emit = defineEmits(['edit', 'clear', 'remove'])
const { askConfirm } = useConfirm()
/**
 * Demande confirmation, puis annule le remplacement ou retire la pièce jointe.
 *
 * @returns {Promise<void>} Rien ; émet `clear` ou `remove`.
 */
async function askRemove() {
  const message = props.file
    ? `Annuler le remplacement par « ${props.file.name} » ?`
    : `Retirer le média « ${props.item.nom} » de l’outil ?`
  if (!(await askConfirm(message))) return
  emit(props.file ? 'clear' : 'remove')
}
const api = useApi()
// Adresse « blob: » de la vignette.
const { url: source, set: setSource, clear: release } = useObjectUrl()
// Vrai si la vignette n'a pas pu être chargée.
const failed = ref(false)
// Extension de la pièce jointe (fichier choisi ou enregistré).
const extension = computed(() =>
  props.file
    ? fileExtension(props.file.name)
    : (props.item.extension || '').toLowerCase()
)
// Famille du fichier.
const kind = computed(() => fileKind(extension.value))
// Nom affiché de la pièce jointe.
const name = computed(() => props.file?.name || props.item.nom)
/**
 * Recalcule l'aperçu : fichier choisi, sinon vignette du fichier enregistré.
 *
 * @returns {Promise<void>} Rien ; `source` et `failed` sont mis à jour.
 */
async function refresh() {
  release()
  failed.value = false
  if (props.file) {
    // Aperçu immédiat du fichier choisi : image, ou première page d'un PDF via le lecteur du navigateur.
    if (kind.value === 'image' || kind.value === 'pdf') setSource(props.file)
    return
  }
  if (!props.item.has_file) return
  try {
    setSource(await fetchThumbnail(api, '/outils', props.item.id))
  } catch {
    failed.value = true
  }
}
// Actualise l'aperçu quand le fichier ou l'outil change.
watch(() => [props.file, props.item.has_file, props.item.id], refresh, {
  immediate: true
})
</script>
<template>
  <figure class="outil-attachment has-remove">
    <button
      type="button"
      class="thumb-remove"
      :aria-label="`Retirer ${name}`"
      data-tooltip="Retirer le média"
      @click="askRemove"
    >
      <ActionIcon name="close" />
    </button>
    <button type="button" class="outil-attachment-button" @click="emit('edit')">
      <span
        v-if="file && kind === 'pdf' && source"
        class="video-thumbnail thumbnail-pdf pdf-live"
      >
        <iframe
          :src="`${source}#toolbar=0&navpanes=0&scrollbar=0&view=FitH`"
          :title="name"
          tabindex="-1"
        />
        <span class="media-badge pdf-badge" aria-hidden="true"
          ><FileTypeIcon kind="pdf" :size="14" />PDF</span
        >
      </span>
      <MediaTile
        v-else
        :item="{ nom: name }"
        :kind="kind"
        :source="source"
        :image="Boolean(source)"
        :extension="extension.toUpperCase()"
      />
      <span class="outil-attachment-hover">
        <i class="pi pi-pencil" aria-hidden="true" />
        <span>Remplacer le média</span>
      </span>
    </button>
    <figcaption v-if="file">
      Nouveau fichier : <strong>{{ file.name }}</strong>
      <PButton
        type="button"
        class="icon-button secondary danger-icon"
        :aria-label="`Annuler le remplacement par ${file.name}`"
        data-tooltip="Annule le remplacement et conserve le fichier actuel"
        @click="emit('clear')"
        ><ActionIcon name="close"
      /></PButton>
    </figcaption>
  </figure>
</template>
