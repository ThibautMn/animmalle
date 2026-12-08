<script setup>
import { apiPath } from '~~/lib/paths.mjs'
import { typeIdForKind } from '~~/lib/files.mjs'
import { mediaExtension, mediaKind, isPreviewType } from '~~/lib/taxhub.mjs'
import { createLatest } from '~~/lib/paged-search.mjs'

// Médiathèque du PNC : recherche d'un taxon Taxref (autocomplétion), puis médias TaxHub de ce taxon.
const emit = defineEmits(['add'])
const api = useApi()
const apiUrl = useApiUrl()
const thumbs = useObjectUrls()
const previewUrl = useObjectUrl()
const catalog = useCatalog()
const query = ref('')
const suggestions = ref([])
const listOpen = ref(false)
const taxon = ref(null)
const medias = ref([])
const loaded = ref(false)
const importing = ref(0)
const { busy, error, run } = useAction()
const previewed = ref(null)
const previewDialog = ref(null)
const debounce = useDebounce(300)
const latest = createLatest()
const MIN_CHARS = 3
const extension = mediaExtension
const kind = mediaKind
// Les médias sont relayés par l'API : le navigateur ne contacte jamais TaxHub.
function mediaPath(media, ...end) {
  return apiPath(
    'taxhub',
    'taxa',
    taxon.value.cd_ref,
    'media',
    media.id_media,
    ...end
  )
}
async function fetchMedia(media) {
  const response = await fetch(apiUrl(mediaPath(media, 'preview')), {
    credentials: 'include'
  })
  if (!response.ok) throw new Error('Aperçu indisponible.')
  const type = (response.headers.get('content-type') || '').split(';')[0]
  if (!isPreviewType(type)) throw new Error('Aperçu indisponible.')
  return { blob: await response.blob(), type }
}
// Vignettes des images, chargées par petits groupes.
let generation = 0
async function loadThumbnails(list, mine) {
  const images = list.filter((media) => kind(media) === 'image')
  for (let i = 0; i < images.length; i += 4) {
    await Promise.all(
      images.slice(i, i + 4).map(async (media) => {
        try {
          const { blob, type } = await fetchMedia(media)
          if (generation === mine && type.startsWith('image/'))
            thumbs.set(media.id_media, blob)
        } catch {}
      })
    )
    if (generation !== mine) return
  }
}
function taxonLabel(item) {
  return item.nom_vern
    ? `${item.nom_vern.split(',')[0]} (${item.lb_nom})`
    : item.lb_nom
}
function suggest(event) {
  debounce.cancel()
  // Valeur lue sur le champ : ne dépend pas de l'ordre des écouteurs de v-model.
  const term = event.target.value.trim()
  if (term.length < MIN_CHARS) {
    suggestions.value = []
    listOpen.value = false
    return
  }
  debounce.schedule(async () => {
    const isCurrent = latest()
    try {
      const result = await api('/taxhub/taxa', { query: { q: term } })
      if (!isCurrent()) return
      suggestions.value = result.items
      listOpen.value = true
      error.value = ''
    } catch (e) {
      if (isCurrent()) error.value = e.message
    }
  })
}
async function choose(item) {
  listOpen.value = false
  suggestions.value = []
  query.value = taxonLabel(item)
  taxon.value = null
  generation++
  thumbs.clear()
  medias.value = []
  loaded.value = false
  await run(async () => {
    const [detail, list] = await Promise.all([
      api(apiPath('taxhub', 'taxa', item.cd_ref)),
      api(apiPath('taxhub', 'taxa', item.cd_ref, 'media'))
    ])
    taxon.value = detail
    medias.value = list.items
    loaded.value = true
    loadThumbnails(list.items, generation)
  })
}
const previewSource = ref('')
const previewType = ref('')
const previewError = ref('')
async function preview(media) {
  previewed.value = media
  previewSource.value = ''
  previewType.value = ''
  previewError.value = ''
  previewUrl.clear()
  previewDialog.value.showModal()
  try {
    const { blob, type } = await fetchMedia(media)
    if (previewed.value !== media) return
    previewType.value = type
    previewSource.value = previewUrl.set(blob)
  } catch (e) {
    if (previewed.value === media)
      previewError.value = 'Aperçu indisponible pour ce média.'
  }
}
function closePreview() {
  previewed.value = null
  previewSource.value = ''
  previewUrl.clear()
}
async function pick(media) {
  if (importing.value) return
  importing.value = media.id_media
  error.value = ''
  try {
    const created = await api('/taxhub/import', {
      method: 'POST',
      body: {
        cd_ref: taxon.value.cd_ref,
        id_media: media.id_media,
        fk_type_mat_id: typeIdForKind(
          kind(media),
          catalog.family('ref.type_mat')
        )
      }
    })
    emit('add', created)
  } catch (e) {
    error.value = e.message
  } finally {
    importing.value = 0
  }
}
</script>
<template>
  <div class="pnc-library">
    <p class="pnc-intro">
      Ces médias proviennent de la médiathèque centralisée des Parcs nationaux
      (TaxHub)
    </p>
    <div class="pnc-search">
      <input
        v-model="query"
        type="search"
        role="combobox"
        autocomplete="off"
        placeholder="Rechercher une espèce (nom commun ou scientifique)…"
        aria-label="Rechercher un taxon dans Taxref"
        aria-autocomplete="list"
        aria-controls="pnc-suggestions"
        :aria-expanded="listOpen"
        @input="suggest"
        @keydown.escape="listOpen = false"
      />
      <ul
        v-if="listOpen"
        id="pnc-suggestions"
        role="listbox"
        class="pnc-suggestions"
      >
        <li v-if="!suggestions.length" class="pnc-empty">
          Aucun taxon trouvé.
        </li>
        <li v-for="item in suggestions" :key="item.cd_ref" role="option">
          <button type="button" @click="choose(item)">
            <strong>{{
              item.nom_vern ? item.nom_vern.split(',')[0] : item.lb_nom
            }}</strong>
            <em v-if="item.nom_vern"> {{ item.lb_nom }}</em>
            <small v-if="item.group2_inpn"> — {{ item.group2_inpn }}</small>
          </button>
        </li>
      </ul>
    </div>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="busy" role="status">Chargement des médias…</p>
    <p v-if="taxon" class="pnc-taxon">
      <strong>{{
        taxon.nom_vern ? taxon.nom_vern.split(',')[0] : taxon.lb_nom
      }}</strong>
      <em> {{ taxon.nom_valide || taxon.lb_nom }}</em> (cd_ref
      {{ taxon.cd_ref }})
    </p>
    <p v-if="loaded && !medias.length">Aucun média pour ce taxon.</p>
    <div v-if="medias.length" class="sequence-images">
      <figure v-for="media in medias" :key="media.id_media">
        <span class="selectable-thumb">
          <span class="thumbnail-preview">
            <button
              type="button"
              :aria-label="`Aperçu de ${media.titre}`"
              @click="preview(media)"
            >
              <span
                v-if="kind(media) === 'image'"
                class="video-thumbnail thumbnail-image"
              >
                <img
                  v-if="thumbs.urls[media.id_media]"
                  :src="thumbs.urls[media.id_media]"
                  :alt="media.titre"
                />
                <FileTypeIcon v-else kind="image" />
              </span>
              <span
                v-else-if="kind(media) === 'video'"
                class="video-thumbnail thumbnail-video"
              >
                <span class="play-badge" aria-hidden="true" />
              </span>
              <span v-else :class="['file-tile', `file-tile--${kind(media)}`]">
                <FileTypeIcon :kind="kind(media)" />
                <span class="file-ext">{{
                  extension(media).toUpperCase()
                }}</span>
              </span>
            </button>
          </span>
          <button
            type="button"
            class="add-media-button"
            data-tooltip="Ajouter le média"
            :aria-label="`Ajouter le média ${media.titre}`"
            :disabled="Boolean(importing)"
            @click="pick(media)"
          >
            <ActionIcon name="add" />
          </button>
        </span>
        <figcaption>
          {{ media.titre || 'Sans titre' }}
        </figcaption>
      </figure>
    </div>
    <dialog
      ref="previewDialog"
      class="preview-dialog"
      aria-label="Aperçu du média"
      @close="closePreview"
      @click="$event.target === previewDialog && previewDialog.close()"
    >
      <div class="toolbar">
        <h2>{{ previewed?.titre || 'Aperçu du média' }}</h2>
        <PButton type="button" label="Fermer" @click="previewDialog.close()" />
      </div>
      <div v-if="previewed" class="media-preview">
        <p v-if="previewError" role="alert" class="error">
          {{ previewError }}
        </p>
        <p v-else-if="!previewSource" role="status">Préparation de l’aperçu…</p>
        <img
          v-else-if="previewType.startsWith('image/')"
          :src="previewSource"
          :alt="previewed.titre"
        />
        <video
          v-else-if="previewType.startsWith('video/')"
          :src="previewSource"
          controls
        />
        <audio
          v-else-if="previewType.startsWith('audio/')"
          :src="previewSource"
          controls
        />
        <iframe v-else :src="previewSource" title="Aperçu du document PDF" />
        <p
          v-if="previewed.auteur || previewed.source || previewed.licence"
          class="pnc-credit"
        >
          {{
            [previewed.auteur, previewed.source, previewed.licence]
              .filter(Boolean)
              .join(' - ')
          }}
        </p>
      </div>
    </dialog>
  </div>
</template>
