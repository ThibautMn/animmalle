<script setup>
/**
 * Médiathèque du PNC : recherche d'un taxon Taxref (autocomplétion), puis médias TaxHub de ce taxon, avec aperçu et import.
 * Les médias sont relayés par l'API : le navigateur ne contacte jamais TaxHub.
 *
 * @emits add - Média importé dans Anim’Malle (objet média).
 */
import { apiPath } from '~~/lib/paths.mjs'
import { typeIdForKind } from '~~/lib/files.mjs'
import { mediaExtension, mediaKind, isPreviewType } from '~~/lib/taxhub.mjs'
import { createLatest } from '~~/lib/paged-search.mjs'

const emit = defineEmits(['add'])
const api = useApi()
const apiUrl = useApiUrl()
// Vignettes « blob: » des images, par identifiant de média.
const thumbs = useObjectUrls()
// URL « blob: » de l'aperçu ouvert.
const previewUrl = useObjectUrl()
const catalog = useCatalog()
// Texte saisi dans le champ de recherche du taxon.
const query = ref('')
// Taxons proposés pendant la saisie.
const suggestions = ref([])
// Liste de propositions ouverte ?
const listOpen = ref(false)
// Taxon choisi (null tant qu'aucun).
const taxon = ref(null)
// Médias TaxHub du taxon choisi.
const medias = ref([])
// Vrai quand les médias du taxon sont chargés.
const loaded = ref(false)
// Identifiant du média en cours d'import (0 si aucun).
const importing = ref(0)
const { busy, error, run } = useAction()
// Média dont l'aperçu est ouvert.
const previewed = ref(null)
// Fenêtre d'aperçu.
const previewDialog = ref(null)
// Anti-rebond de la recherche de taxon.
const debounce = useDebounce(300)
// Suivi de la dernière recherche, pour ignorer les réponses obsolètes.
const latest = createLatest()
// Nombre minimal de caractères avant de chercher un taxon.
const MIN_CHARS = 3
// Extension d'un média TaxHub (voir `mediaExtension`).
const extension = mediaExtension
// Famille d'un média TaxHub (voir `mediaKind`).
const kind = mediaKind
/**
 * Construit le chemin d'API d'un média du taxon choisi.
 *
 * @param {{ id_media: number }} media - Média TaxHub.
 * @param {string[]} ...end - Segments supplémentaires (par exemple 'preview').
 * @returns {string} Chemin d'API.
 */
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
/**
 * Télécharge l'aperçu d'un média, refusé si son type n'est pas affichable.
 *
 * @param {{ id_media: number }} media - Média TaxHub.
 * @returns {Promise<{ blob: Blob, type: string }>} Contenu et type MIME.
 */
async function fetchMedia(media) {
  const response = await fetch(apiUrl(mediaPath(media, 'preview')), {
    credentials: 'include'
  })
  if (!response.ok) throw new Error('Aperçu indisponible.')
  const type = (response.headers.get('content-type') || '').split(';')[0]
  if (!isPreviewType(type)) throw new Error('Aperçu indisponible.')
  return { blob: await response.blob(), type }
}
// Numéro de la sélection de taxon en cours ; il invalide les chargements de vignettes précédents.
let generation = 0
/**
 * Charge les vignettes (images, puis vidéos) par groupes de 4, et s'arrête si un autre taxon a été choisi entre-temps.
 *
 * @param {Array} list - Médias du taxon.
 * @param {number} mine - Génération de la recherche qui a lancé le chargement.
 * @returns {Promise<void>} Rien ; `thumbs` se remplit.
 */
async function loadThumbnails(list, mine) {
  // Les images d'abord : les vidéos sont plus lourdes à télécharger.
  const images = [
    ...list.filter((media) => kind(media) === 'image'),
    ...list.filter((media) => kind(media) === 'video')
  ]
  for (let i = 0; i < images.length; i += 4) {
    await Promise.all(
      images.slice(i, i + 4).map(async (media) => {
        try {
          const { blob, type } = await fetchMedia(media)
          if (
            generation === mine &&
            (type.startsWith('image/') || type.startsWith('video/'))
          )
            thumbs.set(media.id_media, blob)
        } catch {}
      })
    )
    if (generation !== mine) return
  }
}
/**
 * Construit le libellé d'un taxon : nom vernaculaire (premier nom) suivi du nom latin.
 *
 * @param {{ nom_vern?: string, lb_nom: string }} item - Taxon Taxref.
 * @returns {string} Libellé affiché.
 */
function taxonLabel(item) {
  return item.nom_vern
    ? `${item.nom_vern.split(',')[0]} (${item.lb_nom})`
    : item.lb_nom
}
/**
 * Propose des taxons d'après la saisie, après un court délai et à partir de 3 caractères.
 *
 * @param {Event} event - Événement de saisie du champ.
 * @returns {void} Rien ; `suggestions` est mis à jour.
 */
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
/**
 * Choisit un taxon : charge son détail et ses médias, puis ses vignettes.
 *
 * @param {{ cd_ref: number }} item - Taxon choisi.
 * @returns {Promise<void>} Rien.
 */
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
// Adresse « blob: » du média affiché dans l'aperçu.
const previewSource = ref('')
// Type MIME du média de l'aperçu.
const previewType = ref('')
// Message d'erreur de l'aperçu.
const previewError = ref('')
/**
 * Ouvre l'aperçu d'un média.
 *
 * @param {{ id_media: number }} media - Média TaxHub.
 * @returns {Promise<void>} Rien.
 */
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
/**
 * Ferme l'aperçu et libère le contenu chargé.
 *
 * @returns {void} Rien.
 */
function closePreview() {
  previewed.value = null
  previewSource.value = ''
  previewUrl.clear()
}
/**
 * Importe un média dans Anim’Malle, avec le type le plus proche de son format.
 *
 * @param {{ id_media: number }} media - Média TaxHub à importer.
 * @returns {Promise<void>} Rien ; émet `add`.
 */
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
                <!-- Première image de la vidéo, lue depuis le média relayé par l'API. -->
                <video
                  v-if="thumbs.urls[media.id_media]"
                  :src="`${thumbs.urls[media.id_media]}#t=0.1`"
                  :aria-label="media.titre"
                  preload="metadata"
                  muted
                  playsinline
                  tabindex="-1"
                />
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
