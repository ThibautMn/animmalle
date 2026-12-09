<script setup>
/**
 * Fenêtre modale d'ajout d'un média : envoi depuis l'ordinateur, choix dans la médiathèque du PNC ou dans celle d'Anim’Malle.
 * Mode « outil » : une seule pièce jointe locale, sans nom ni thématiques ; le fichier et son type sont renvoyés à la fiche, qui les enregistre avec l'outil.
 * Méthode exposée : `open()`.
 *
 * @prop {boolean} tool - Mode « outil ».
 * @prop {number | null} typeId - Type de pièce jointe proposé en mode « outil ».
 * @emits add - Média créé ou choisi (objet média).
 * @emits pick-file - Mode « outil » : `{ file, typeId }` à enregistrer avec la fiche.
 */
import { fileExtension, formatFileSize } from '~~/lib/files.mjs'
import { AUDIOS, IMAGES, VIDEOS, guessMediaType } from '~~/lib/mediatype.mjs'

const props = defineProps({
  tool: Boolean,
  typeId: { type: Number, default: null }
})
const emit = defineEmits(['add', 'pick-file'])
const api = useApi()
const catalog = useCatalog()
// Élément <dialog> natif.
const dialog = ref(null)
// Onglet actif : 'upload', 'pnc' ou 'library'.
const tab = ref('upload')
const { busy, error, run } = useAction()
// Fichier choisi sur l'ordinateur.
const file = ref(null)
// Nom du nouveau média.
const name = ref('')
// Type du nouveau média.
const typeId = ref(null)
// Thématiques du nouveau média.
const themes = ref([])
// Texte recherché dans la médiathèque.
const query = ref('')
// Types de médias filtrés dans la médiathèque.
const types = ref([])
// Vrai après une première recherche aboutie.
const searched = ref(false)
// Médias par page de la médiathèque : 3 lignes de 4 vignettes.
const PAGE_SIZE = 12 // 3 lignes de 4 vignettes
const {
  items: results,
  page,
  pageCount,
  search,
  searchSoon,
  go: goTo,
  reset: resetSearch
} = usePagedSearch({
  endpoint: '/media',
  buildQuery: () => ({ q: query.value, type: types.value }),
  pageSize: PAGE_SIZE,
  busy,
  error,
  onResult: () => (searched.value = true)
})
// Onglets : [clé, libellé].
const tabs = [
  ['upload', "Depuis l'ordinateur"],
  ['pnc', 'Médiathèque du PNC'],
  ['library', 'Médiathèque Anim’Malle']
]
/**
 * Ouvre la fenêtre sur l'onglet d'envoi, après chargement des extensions autorisées.
 *
 * @returns {void} Rien.
 */
function open() {
  error.value = ''
  tab.value = 'upload'
  if (!allowed.value) loadAllowed()
  if (props.tool) typeId.value = props.typeId
  dialog.value.showModal()
}
/**
 * Ferme la fenêtre.
 *
 * @returns {void} Rien.
 */
function close() {
  dialog.value?.close()
}
/**
 * Remet à zéro les saisies et les résultats de recherche.
 *
 * @returns {void} Rien.
 */
function reset() {
  file.value = null
  name.value = ''
  typeId.value = null
  themes.value = []
  query.value = ''
  types.value = []
  resetSearch()
  searched.value = false
  error.value = ''
}
defineExpose({ open })
// Extensions acceptées par le serveur ; null tant qu'elles ne sont pas connues (aucun blocage alors).
const allowed = ref(null)
/**
 * Charge les extensions de fichier acceptées par le serveur ; en cas d'échec, aucun blocage n'est appliqué.
 *
 * @returns {Promise<void>} Rien.
 */
async function loadAllowed() {
  try {
    allowed.value = (await api('/files/config')).allowed_extensions.map(
      (item) => item.toLowerCase()
    )
  } catch {
    allowed.value = null
  }
}
// Extension du fichier choisi.
const extension = computed(() =>
  file.value ? fileExtension(file.value.name) : ''
)
// Vrai si l'extension du fichier choisi n'est pas acceptée par le serveur.
const forbidden = computed(
  () =>
    Boolean(file.value) &&
    Boolean(allowed.value) &&
    !allowed.value.includes(extension.value)
)
// Taille du fichier choisi, lisible.
const fileSize = computed(() => formatFileSize(file.value?.size))
// Aperçu local du fichier choisi, avant tout envoi.
const { url: previewUrl, set: setPreview } = useObjectUrl()
// Famille d'aperçu possible pour le fichier choisi : image, audio, video, pdf ou file.
const previewKind = computed(() => {
  if (!file.value) return ''
  const found = extension.value
  if (
    IMAGES.includes(found) &&
    !['tif', 'tiff', 'heic', 'heif'].includes(found)
  )
    return 'image'
  if (AUDIOS.includes(found)) return 'audio'
  if (VIDEOS.includes(found)) return 'video'
  if (found === 'pdf') return 'pdf'
  return 'file'
})
// Actualise l'aperçu quand le fichier change.
watch(file, setPreview)
/**
 * Prend le fichier choisi, propose son type d'après le format et son nom d'après le nom du fichier.
 *
 * @param {Event} event - Événement de changement du champ de fichier.
 * @returns {void} Rien.
 */
function onFile(event) {
  file.value = event.target.files[0] || null
  if (file.value)
    typeId.value =
      guessMediaType(file.value.name, catalog.family('ref.type_mat')) ??
      typeId.value
  if (file.value && !name.value)
    name.value = file.value.name.replace(/\.[^.]+$/, '').slice(0, 100)
}
/**
 * Envoie le fichier comme nouveau média (ou le renvoie à la fiche en mode « outil »), puis ferme la fenêtre.
 *
 * @returns {Promise<void>} Rien ; émet `add` ou `pick-file`.
 */
async function upload() {
  if (!file.value || !typeId.value || forbidden.value) return
  if (props.tool) {
    emit('pick-file', { file: file.value, typeId: Number(typeId.value) })
    close()
    return
  }
  await run(async () => {
    const body = new FormData()
    body.append(
      'data',
      JSON.stringify({
        nom: name.value,
        fk_type_mat_id: Number(typeId.value),
        thematiques: themes.value
      })
    )
    body.append('file', file.value)
    const media = await api('/media', { method: 'POST', body })
    emit('add', media)
    close()
  })
}
// Informations de pagination transmises au composant de navigation.
const pager = computed(() => ({
  page: page.value,
  pageCount: pageCount.value,
  busy: busy.value
}))
/**
 * Ajoute un média existant de la médiathèque et ferme la fenêtre.
 *
 * @param {object} media - Média choisi.
 * @returns {void} Rien ; émet `add`.
 */
function pick(media) {
  emit('add', media)
  close()
}
// Relance la recherche quand les types filtrés changent.
watch(types, () => dialog.value?.open && search(true))
// À chaque changement d'onglet : efface l'erreur ; la médiathèque se charge à sa première ouverture.
watch(tab, (value) => {
  error.value = ''
  if (value === 'library' && !searched.value) search(true)
})
</script>
<template>
  <dialog
    ref="dialog"
    :class="[
      'media-add-dialog',
      { 'media-library': !tool && tab !== 'upload' }
    ]"
    aria-label="Ajouter un média"
    @close="reset"
    @click="$event.target === dialog && close()"
  >
    <div class="toolbar">
      <h2>Ajouter un média</h2>
      <PButton
        type="button"
        class="icon-button secondary dialog-close"
        aria-label="Fermer"
        title="Fermer"
        @click="close"
        ><ActionIcon name="close"
      /></PButton>
    </div>
    <div v-if="!tool" class="media-add-tabs" role="tablist">
      <button
        v-for="[key, label] in tabs"
        :id="`media-tab-${key}`"
        :key="key"
        type="button"
        role="tab"
        :aria-selected="tab === key"
        :class="{ active: tab === key }"
        @click="tab = key"
      >
        {{ label }}
      </button>
    </div>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <form
      v-if="tab === 'upload'"
      role="tabpanel"
      aria-labelledby="media-tab-upload"
      @submit.prevent="upload"
    >
      <label class="file-picker">
        Fichier
        <input
          type="file"
          required
          class="file-picker-input"
          @change="onFile"
        />
        <span class="file-picker-row">
          <span class="file-picker-button">Parcourir…</span>
          <span class="file-picker-name">{{
            file ? file.name : 'Aucun fichier sélectionné'
          }}</span>
        </span>
      </label>
      <div v-if="file" class="file-details">
        <div class="file-preview" aria-label="Aperçu du fichier">
          <img
            v-if="previewKind === 'image'"
            :src="previewUrl"
            :alt="file.name"
          />
          <video
            v-else-if="previewKind === 'video'"
            :src="previewUrl"
            controls
            preload="metadata"
          />
          <audio
            v-else-if="previewKind === 'audio'"
            :src="previewUrl"
            controls
          />
          <iframe
            v-else-if="previewKind === 'pdf'"
            :src="previewUrl"
            :title="file.name"
          />
          <p v-else class="file-preview-name">{{ extension.toUpperCase() }}</p>
        </div>
        <div class="file-info">
          <p class="file-info-name">{{ file.name }}</p>
          <p v-if="fileSize" class="muted">{{ fileSize }}</p>
          <p v-if="forbidden" role="alert" class="file-forbidden">
            Format de fichier non autorisé
          </p>
          <label>
            {{ tool ? 'Type de pièce jointe' : 'Type de média' }}
            <select v-model="typeId" required>
              <option :value="null" disabled>Choisir…</option>
              <option
                v-for="type in catalog.family('ref.type_mat')"
                :key="type.id"
                :value="type.id"
              >
                {{ type.label }}
              </option>
            </select>
          </label>
        </div>
      </div>
      <label v-if="!tool"
        >Nom du média<input v-model="name" required maxlength="100"
      /></label>
      <TagPicker
        v-if="!tool"
        v-model="themes"
        :items="catalog.family('ref.thematiques')"
        legend="Thématiques"
      />
      <PButton
        type="submit"
        :label="tool ? 'Ajouter' : 'Télécharger et ajouter'"
        :disabled="busy || forbidden"
      />
    </form>
    <div
      v-else-if="tab === 'library'"
      role="tabpanel"
      aria-labelledby="media-tab-library"
    >
      <p class="pnc-intro">
        Ces médias sont ceux déjà enregistrés dans les autres animations
      </p>
      <input
        v-model="query"
        type="search"
        placeholder="Rechercher un média…"
        aria-label="Rechercher dans la médiathèque"
        @input="searchSoon()"
        @keydown.enter.prevent="search(true)"
      />
      <TagPicker
        v-model="types"
        :items="catalog.family('ref.type_mat')"
        legend="Types de média"
        plain
      />
      <MediaPager v-bind="pager" @go="goTo" />
      <p v-if="busy" role="status">Recherche…</p>
      <p v-else-if="searched && !results.length">Aucun média trouvé.</p>
      <SequenceMedia
        v-if="results.length"
        :key="`${query}-${page}`"
        :items="results"
        selectable
        @select="pick"
      />
      <MediaPager v-bind="pager" @go="goTo" />
    </div>
    <div v-else role="tabpanel" aria-labelledby="media-tab-pnc">
      <PncLibrary @add="pick" />
    </div>
  </dialog>
</template>
