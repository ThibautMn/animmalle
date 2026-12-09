<script setup>
/**
 * Aperçu d'un média ou d'un outil dans une fenêtre modale (image, son, vidéo, PDF), avec flèches vers les voisins de la liste et, en option, ses informations modifiables.
 * Méthode exposée : `preview()`.
 *
 * @prop {number | string} id - Identifiant de la ressource.
 * @prop {string} base - Ressource de l'API : '/media' ou '/outils'.
 * @prop {boolean} icon - Affiche un bouton à icône.
 * @prop {boolean} details - Affiche à droite du média ses informations, modifiables par un administrateur ou son créateur.
 * @prop {object | null} query - Critères de la liste affichée : active les flèches précédent/suivant.
 * @emits updated - Média modifié (objet média).
 * @emits deleted - Média supprimé (son identifiant).
 */
import { apiPath } from '~~/lib/paths.mjs'
import { useSessionStore } from '~/stores/session'
import { mediaFields, mediaPayload } from '~~/lib/forms.mjs'
const props = defineProps({
  id: [String, Number],
  // Ressource de l'API : '/media' ou '/outils'.
  base: { type: String, default: '/media' },
  icon: Boolean,
  // Affiche à droite du média ses informations, modifiables par un administrateur ou son créateur.
  details: Boolean,
  // Critères de la liste affichée : active les flèches précédent/suivant.
  query: { type: Object, default: null }
})
const emit = defineEmits(['updated', 'deleted'])
const api = useApi()
const apiUrl = useApiUrl()
const session = useSessionStore()
const catalog = useCatalog()
// Identifiant du média actuellement affiché.
const current = ref(props.id)
// Médias précédent et suivant de la liste, ou null.
const neighbors = ref(null)
// Brouillon des informations modifiables.
const draft = ref(null)
// Vrai après un enregistrement réussi.
const saved = ref(false)
const { busy: saving, error: formError, run: runSave } = useAction()
/**
 * Charge les informations modifiables du média affiché.
 *
 * @returns {Promise<void>} Rien ; les erreurs vont dans `formError`.
 */
async function loadDetails() {
  if (!props.details) return
  try {
    await catalog.load()
    draft.value = structuredClone(
      toRaw(await api(apiPath('media', current.value)))
    )
  } catch (e) {
    formError.value = e.message
  }
}
/**
 * Enregistre les informations modifiées.
 *
 * @returns {Promise<void>} Rien ; émet `updated`.
 */
async function save() {
  saved.value = false
  await runSave(async () => {
    draft.value = structuredClone(
      toRaw(
        await api(apiPath('media', current.value), {
          method: 'PUT',
          body: mediaPayload(draft.value)
        })
      )
    )
    saved.value = true
    emit('updated', draft.value)
  })
}
const { askConfirm } = useConfirm()
/**
 * Supprime le média après confirmation et ferme la fenêtre.
 *
 * @returns {Promise<void>} Rien ; émet `deleted`.
 */
async function remove() {
  if (!(await askConfirm('Supprimer ce média et détacher ses associations ?')))
    return
  try {
    await api(apiPath('media', current.value), { method: 'DELETE' })
    dialog.value.close()
    emit('deleted', current.value)
  } catch (e) {
    error.value = e.message
  }
}
// Élément <dialog> natif.
const dialog = ref(null)
// Adresse du média à afficher (URL de flux ou « blob: »).
const source = ref('')
// Type MIME du média affiché.
const mime = ref('')
const { busy, error, run } = useAction()
// Copie locale du média affiché ; en lecture en flux, `source` est l'adresse de l'API.
const blobUrl = useObjectUrl()
// Vrai si une copie convertie a déjà été demandée au serveur.
const converted = ref(false)
/**
 * Cherche les médias voisins dans la liste affichée.
 *
 * @returns {Promise<void>} Rien ; `neighbors` est mis à jour (réponse ignorée si le média a changé entre-temps).
 */
async function loadNeighbors() {
  neighbors.value = null
  if (!props.query) return
  const asked = current.value
  try {
    const result = await api(apiPath('media', asked, 'neighbors'), {
      query: props.query,
      retry: 0
    })
    if (asked === current.value) neighbors.value = result.found ? result : null
  } catch {}
}
/**
 * Affiche un autre média de la liste.
 *
 * @param {number | undefined} id - Identifiant du média voisin.
 * @returns {Promise<void>} Rien.
 */
async function show(id) {
  if (!id) return
  current.value = id
  source.value = ''
  await openCurrent()
}
/**
 * Ouvre l'aperçu du média demandé par la propriété `id`.
 *
 * @returns {Promise<void>} Rien.
 */
async function preview() {
  current.value = props.id
  await openCurrent()
}
/**
 * Ouvre la fenêtre sur le média courant et charge ses informations, ses voisins et son contenu.
 *
 * @returns {Promise<void>} Rien.
 */
async function openCurrent() {
  converted.value = false
  dialog.value.showModal()
  // Évite que le premier bouton (et son infobulle) prenne le focus à l'ouverture.
  dialog.value.focus()
  saved.value = false
  formError.value = ''
  loadDetails()
  loadNeighbors()
  await load(false)
}
/**
 * Gère les flèches gauche et droite du clavier pour passer au média voisin (sauf pendant une saisie).
 *
 * @param {KeyboardEvent} event - Événement clavier.
 * @returns {void} Rien.
 */
function onKey(event) {
  if (event.target.closest?.('input, textarea, select, [contenteditable]'))
    return
  if (event.key === 'ArrowLeft') show(neighbors.value?.previous)
  else if (event.key === 'ArrowRight') show(neighbors.value?.next)
}
/**
 * Charge le contenu à afficher. Essaie d'abord la lecture native (aucune conversion côté serveur) ; si le navigateur ne sait pas lire le média, on redemande une copie convertie.
 *
 * @param {boolean} convert - Vrai pour demander la copie convertie.
 * @returns {Promise<void>} Rien ; `source` et `mime` sont mis à jour.
 */
async function load(convert) {
  await run(async () => {
    const url = apiUrl(
      `${props.base}/${current.value}/preview${convert ? '' : '?natif=1'}`
    )
    const controller = new AbortController()
    const response = await fetch(url, {
      credentials: 'include',
      signal: controller.signal
    })
    if (!response.ok) {
      let detail = null
      try {
        detail = (await response.json()).error?.message
      } catch {}
      throw new Error(detail || 'Le service est inaccessible. Réessayez.')
    }
    const type = (response.headers.get('content-type') || '').split(';')[0]
    if (!dialog.value?.open) return controller.abort()
    if (
      !/^(image\/(png|jpeg|gif|webp)|audio\/|video\/|application\/pdf)/.test(
        type
      )
    )
      throw new Error(
        'Aperçu indisponible pour ce format. Utilisez le téléchargement.'
      )
    mime.value = type
    if (/^(audio|video)\//.test(type)) {
      // Lecture en flux : le navigateur demande seulement les octets utiles.
      controller.abort()
      blobUrl.clear()
      source.value = url
    } else {
      source.value = blobUrl.set(await response.blob())
    }
  })
}
/**
 * Réagit à un échec de lecture : redemande une copie convertie, une seule fois, sinon affiche une erreur.
 *
 * @param {string} kind - Nature du média, pour le message (par exemple « cette vidéo »).
 * @returns {Promise<void> | undefined} La nouvelle demande de chargement, le cas échéant.
 */
function playbackFailed(kind) {
  if (!converted.value) {
    converted.value = true
    source.value = ''
    return load(true)
  }
  error.value = `Ce navigateur ne peut pas lire ${kind}. Utilisez le téléchargement.`
}
defineExpose({ preview })
/**
 * Libère le contenu chargé à la fermeture de la fenêtre.
 *
 * @returns {void} Rien.
 */
function close() {
  blobUrl.clear()
  source.value = ''
  neighbors.value = null
}
</script>
<template>
  <span>
    <PButton
      type="button"
      :label="icon ? undefined : 'Aperçu de la pièce jointe'"
      aria-label="Aperçu de la pièce jointe"
      title="Aperçu de la pièce jointe"
      :class="{ 'icon-button': icon }"
      :disabled="busy"
      @click="preview()"
      ><slot><ActionIcon v-if="icon" name="preview" /></slot
    ></PButton>
    <dialog
      ref="dialog"
      tabindex="-1"
      class="preview-dialog"
      aria-label="Aperçu de la pièce jointe"
      @close="close"
      @keydown="onKey"
      @click="$event.target === dialog && dialog.close()"
    >
      <div class="toolbar">
        <h2>Aperçu de la pièce jointe</h2>
        <div class="dialog-actions">
          <DownloadButton
            :path="`${base}/${current}/file`"
            icon="download"
            label="Télécharger le média"
            data-tooltip="Télécharger le média"
          />
          <PButton
            v-if="details && session.is_admin"
            type="button"
            class="danger icon-button"
            aria-label="Supprimer le média"
            data-tooltip="Supprimer le média"
            @click="remove"
            ><ActionIcon name="delete"
          /></PButton>
        </div>
        <div class="dialog-actions">
          <PButton
            type="button"
            class="icon-button close-button"
            aria-label="Fermer"
            data-tooltip="Fermer"
            @click="dialog.close()"
            ><ActionIcon name="close"
          /></PButton>
        </div>
      </div>
      <template v-if="query">
        <button
          v-if="!neighbors || neighbors.previous"
          type="button"
          class="preview-arrow preview-prev"
          aria-label="Média précédent"
          title="Média précédent"
          :disabled="!neighbors"
          @click="show(neighbors.previous)"
        >
          <ActionIcon name="prev" />
        </button>
        <button
          v-if="!neighbors || neighbors.next"
          type="button"
          class="preview-arrow preview-next"
          aria-label="Média suivant"
          title="Média suivant"
          :disabled="!neighbors"
          @click="show(neighbors.next)"
        >
          <ActionIcon name="next" />
        </button>
      </template>
      <p v-if="busy" role="status">Préparation de l’aperçu…</p>
      <p v-if="error" role="alert" class="error">{{ error }}</p>
      <div :class="{ 'preview-layout': details }">
        <div v-if="source" class="media-preview">
          <img
            v-if="mime.startsWith('image/')"
            :src="source"
            alt="Pièce jointe de la ressource"
          />
          <audio
            v-else-if="mime.startsWith('audio/')"
            :src="source"
            controls
            @error="
              playbackFailed('ce fichier audio (format non pris en charge)')
            "
          />
          <video
            v-else-if="mime.startsWith('video/')"
            :src="source"
            controls
            @error="
              playbackFailed('cette vidéo (format ou codec non pris en charge)')
            "
          />
          <iframe v-else :src="source" title="Aperçu du document PDF" />
        </div>
        <form
          v-if="details && draft"
          class="media-details"
          @submit.prevent="save"
        >
          <h3>Informations sur le média</h3>
          <p v-if="formError" role="alert" class="error">{{ formError }}</p>
          <p v-if="saved" role="status">Modifications enregistrées.</p>
          <fieldset :disabled="saving || !(session.is_admin || draft.can_edit)">
            <label
              >Nom *<input v-model="draft.nom" required maxlength="100"
            /></label>
            <RefSelect
              v-model="draft.fk_type_mat_id"
              :items="catalog.family('ref.type_mat')"
              label="Type *"
              required
            />
            <TextFields v-model="draft" :fields="mediaFields" />
            <TagPicker
              v-model="draft.thematiques"
              :items="catalog.family('ref.thematiques')"
              legend="Thématiques"
            />
            <PButton
              v-if="session.is_admin || draft.can_edit"
              type="submit"
              label="Modifier"
              :disabled="saving"
            />
          </fieldset>
        </form>
      </div>
    </dialog>
  </span>
</template>
