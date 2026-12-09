<script setup>
/**
 * Fiche d'une animation : consultation, création et modification (séquences, outils, médias), validation, réattribution, suppression et commentaires.
 */
import { useSessionStore } from '~/stores/session'
import {
  animationFields,
  newSequence,
  copySequence,
  animationPayload,
  moveSequence,
  ANIMATION_TAG_GROUPS
} from '~~/lib/forms.mjs'
import { ensureResources } from '~~/lib/resources.mjs'
import { apiPath, isAnimationId } from '~~/lib/paths.mjs'
// L'identifiant de la fiche doit avoir une forme valide, sinon la route est refusée.
definePageMeta({ validate: (route) => isAnimationId(route.params.id) })
const route = useRoute()
const api = useApi()
const session = useSessionStore()
const catalog = useCatalog()
// Vrai pour une nouvelle animation (`/animations/nouveau`).
const creating = route.params.id === 'nouveau'
// Animation enregistrée (état de départ pour une création).
const item = ref({
  titre: '',
  statut: 3,
  lieu: '',
  fk_duree_id: null,
  tags: [],
  sequences: [],
  ...Object.fromEntries(animationFields.map(([key]) => [key, '']))
})
// Commentaires de l'animation.
const comments = ref([])
// Commentaire en cours de saisie.
const comment = ref('')
// Nom du nouvel auteur saisi pour la réattribution.
const author = ref('')
// Fiches des médias utilisés, par identifiant.
const mediaItems = ref({})
// Fiches des outils facilitateurs utilisés, par identifiant.
const outilItems = ref({})
// Fenêtre de choix d'un outil.
const outilDialog = ref(null)
// Fenêtre de choix d'une séquence existante.
const sequenceDialog = ref(null)
// Séquence (index) qui recevra l'outil choisi dans la fenêtre modale.
const outilTarget = ref(null)
const { busy, error, run } = useAction({ busy: ref(true) })
// Fenêtre de réattribution à un autre auteur.
const reassignDialog = ref(null)
// Brouillon de la fiche et mode édition.
const { draft, editing, resetDraft, cancel } = useEditableDraft(
  () => item.value,
  {
    editing: creating
  }
)
// Droit de modifier : écriture permise, et création, administrateur, ou auteur d'une fiche non validée.
const canEdit = computed(
  () =>
    session.canWrite &&
    (creating ||
      session.is_admin ||
      (item.value.auteurs === session.user?.name && item.value.statut !== 1))
)
// Adresse d'API de l'animation.
const path = apiPath('animations', route.params.id)
// Animations précédente et suivante dans la dernière recherche.
const { neighbors, loadNeighbors } = useNeighbors(path, 'animation_search')
/**
 * Charge les fiches d'outils manquantes.
 *
 * @param {number[]} ids - Identifiants des outils.
 * @returns {Promise<void>} Rien ; `outilItems` est complété.
 */
const loadOutils = (ids) =>
  ensureResources(
    ids,
    outilItems.value,
    (id) => api(apiPath('outils', id)),
    'Outil indisponible'
  )
/**
 * Charge les fiches de médias manquantes.
 *
 * @param {number[]} ids - Identifiants des médias.
 * @returns {Promise<void>} Rien ; `mediaItems` est complété.
 */
const loadMedia = (ids) =>
  ensureResources(
    ids,
    mediaItems.value,
    (id) => api(`/media/${id}`),
    'Média indisponible'
  )
/**
 * Charge le thésaurus, l'animation, ses commentaires et les fiches liées, puis initialise le brouillon.
 *
 * @returns {Promise<void>} Rien ; les erreurs vont dans `error`.
 */
async function load() {
  await run(async () => {
    await catalog.load()
    if (!creating) {
      item.value = await api(path)
      comments.value = (await api(`${path}/comments`)).items
      author.value = item.value.auteurs
      await loadOutils(item.value.sequences.flatMap((seq) => seq.outils))
      await loadMedia(item.value.sequences.flatMap((seq) => seq.materiel))
    }
    resetDraft()
    if (!creating) loadNeighbors()
    // La durée est envoyée par son champ dédié ; le backend l’ajoute aux tags.
    draft.value.tags = catalog.withoutFamily(draft.value.tags, 'ref.duree')
  })
}
/**
 * Enregistre l'animation (création ou mise à jour). Les mots-clés de durée sont retirés : la durée est envoyée par son champ dédié.
 *
 * @returns {Promise<void>} Rien ; après une création, la nouvelle fiche s'ouvre.
 */
async function save() {
  await run(async () => {
    const body = animationPayload(draft.value)
    body.tags = catalog.withoutFamily(body.tags, 'ref.duree')
    const result = await api(creating ? '/animations' : path, {
      method: creating ? 'POST' : 'PUT',
      body
    })
    if (creating) {
      editing.value = false
      await navigateTo(`/animations/${result.id}`)
    } else {
      editing.value = false
      await load()
    }
  })
}
/**
 * Exécute une action sur l'animation, puis recharge la fiche.
 *
 * @param {string} suffix - Fin du chemin d'API (par exemple `/author`).
 * @param {string} method - Méthode HTTP.
 * @param {object | undefined} body - Corps de la requête.
 * @returns {Promise<void>} Rien.
 */
async function action(suffix, method, body) {
  await run(async () => {
    await api(path + suffix, { method, body })
    await load()
  })
}
const { askConfirm } = useConfirm()
/**
 * Supprime l'animation et ses commentaires après confirmation, puis revient à la liste.
 *
 * @returns {Promise<void>} Rien.
 */
async function remove() {
  if (
    !(await askConfirm(
      'Supprimer définitivement cette animation et ses commentaires ?'
    ))
  )
    return
  await run(async () => {
    await api(path, { method: 'DELETE' })
    await navigateTo('/animations')
  })
}
/**
 * Ouvre la fenêtre de choix d'un outil pour une séquence.
 *
 * @param {number} index - Position de la séquence.
 * @returns {void} Rien.
 */
function openOutilDialog(index) {
  outilTarget.value = index
  outilDialog.value.open()
}
/**
 * Ajoute l'outil choisi à la séquence visée, sans doublon, et ferme la fenêtre.
 *
 * @param {object} outil - Outil choisi.
 * @returns {void} Rien.
 */
function addOutil(outil) {
  const seq = draft.value.sequences[outilTarget.value]
  if (!seq || seq.outils.includes(outil.id)) return
  outilItems.value[outil.id] = outil
  seq.outils.push(outil.id)
  outilDialog.value.close()
}
/**
 * Ajoute une copie de la séquence choisie : l'originale n'est jamais modifiée.
 *
 * @param {object} source - Séquence à copier.
 * @returns {Promise<void>} Rien ; les fiches des outils et médias de la copie sont chargées.
 */
async function addExistingSequence(source) {
  const copy = copySequence(source)
  draft.value.sequences.push(copy)
  sequenceDialog.value.close()
  // Fiches des outils et médias de la copie, absentes si l'animation n'en utilisait pas encore.
  await Promise.all([
    loadOutils(copy.outils.filter((id) => !outilItems.value[id])),
    loadMedia(copy.materiel.filter((id) => !mediaItems.value[id]))
  ])
}
/**
 * Retire une séquence du brouillon après confirmation.
 *
 * @param {number} index - Position de la séquence.
 * @returns {Promise<void>} Rien.
 */
async function removeSequence(index) {
  if (await askConfirm('Retirer cette séquence de l’animation ?'))
    draft.value.sequences.splice(index, 1)
}
/**
 * Réattribue l'animation à l'auteur saisi et ferme la fenêtre si cela réussit.
 *
 * @returns {Promise<void>} Rien.
 */
async function reassign() {
  await action('/author', 'PUT', { auteurs: author.value })
  if (!error.value) reassignDialog.value.close()
}
/**
 * Publie le commentaire saisi et vide le champ si cela réussit.
 *
 * @returns {Promise<void>} Rien.
 */
async function publishComment() {
  await action('/comments', 'POST', { commentaire: comment.value })
  if (!error.value) comment.value = ''
}
/**
 * Supprime un commentaire après confirmation.
 *
 * @param {number} id - Identifiant du commentaire.
 * @returns {Promise<void>} Rien.
 */
async function removeComment(id) {
  if (await askConfirm('Supprimer ce commentaire ?'))
    await action(`/comments/${id}`, 'DELETE')
}
// Chargement initial de la fiche.
onMounted(load)
</script>
<template>
  <NuxtLink to="/animations">← Pédathèque</NuxtLink>
  <p v-if="error" role="alert" class="error">{{ error }}</p>
  <p v-if="busy" role="status">Chargement…</p>
  <template v-if="draft">
    <AnimationHeader
      :item="item"
      :draft="draft"
      :editing="editing"
      :creating="creating"
      :can-edit="canEdit"
      :busy="busy"
      :path="path"
      @edit="editing = true"
      @cancel="cancel"
      @validate="action('/validate', 'POST')"
      @reassign="reassignDialog.open()"
      @remove="remove"
    />
    <NeighborArrows
      v-if="neighbors && !editing"
      kind="animation"
      :neighbors="neighbors"
    />
    <form
      v-if="editing"
      id="fiche-form"
      class="fiche-layout"
      @submit.prevent="save"
    >
      <FicheAside class="edit-aside" content-id="fiche-edit-aside">
        <section class="summary card edit-summary">
          <RefSelect
            v-model="draft.fk_duree_id"
            :items="catalog.family('ref.duree')"
            label="Durée totale"
          />
          <label>Lieu<input v-model="draft.lieu" /></label>
          <TagPicker
            v-for="group in ANIMATION_TAG_GROUPS"
            :key="group"
            v-model="draft.tags"
            :items="catalog.family(group)"
            :legend="catalog.groupLabel(group, group)"
          />
        </section>
        <div class="aside-spacer" aria-hidden="true"></div>
      </FicheAside>
      <div class="fiche-main">
        <fieldset
          v-for="[key, label] in animationFields"
          :key="key"
          class="block"
          :class="`block-${key}`"
        >
          <legend>{{ label }}</legend>
          <RichEditor v-model="draft[key]" :label="label" />
        </fieldset>
        <h2>Les séquences</h2>
        <ol class="timeline">
          <SequenceEditor
            v-for="(seq, index) in draft.sequences"
            :key="seq.id || index"
            :seq="seq"
            :index="index"
            :count="draft.sequences.length"
            :outils="outilItems"
            :media="mediaItems"
            @move="moveSequence(draft.sequences, index, $event)"
            @remove="removeSequence(index)"
            @add-outil="openOutilDialog(index)"
          />
        </ol>
        <div class="add-sequence">
          <span class="tip-above tip-start"
            ><PButton
              type="button"
              class="secondary"
              label="Ajouter une séquence"
              data-tooltip="Ajoute une séquence vide à la fin de l'animation"
              @click="draft.sequences.push(newSequence())"
          /></span>
          <span class="tip-above tip-start"
            ><PButton
              type="button"
              class="secondary"
              label="Ajouter une séquence existante"
              data-tooltip="Ajoute une copie d'une séquence existante à la fin de l'animation"
              @click="sequenceDialog.open()"
          /></span>
        </div>
      </div>
    </form>
    <div v-else class="fiche-layout">
      <FicheAside content-id="fiche-view-aside">
        <AnimationSummary :item="item" />
        <SequenceToc :sequences="item.sequences" />
      </FicheAside>
      <div class="fiche-main">
        <fieldset
          v-for="[key, label] in animationFields"
          v-show="item[key]"
          :key="key"
          class="block"
          :class="`block-${key}`"
        >
          <legend>{{ label }}</legend>
          <RichText :text="item[key]" />
        </fieldset>
        <h2>Les séquences</h2>
        <ol class="timeline">
          <SequenceView
            v-for="(seq, index) in item.sequences"
            :key="seq.id"
            :seq="seq"
            :index="index"
            :outils="outilItems"
            :media="mediaItems"
          />
        </ol>
        <CommentsPanel
          v-model="comment"
          :comments="comments"
          :busy="busy"
          @publish="publishComment"
          @remove="removeComment"
        />
      </div>
    </div>
    <SequencePickerDialog
      v-if="editing"
      ref="sequenceDialog"
      @add="addExistingSequence"
    />
    <OutilPickerDialog
      v-if="editing"
      ref="outilDialog"
      :selected="draft.sequences[outilTarget ?? 0]?.outils || []"
      @add="addOutil"
    />
    <ReassignDialog
      v-if="session.is_admin"
      ref="reassignDialog"
      v-model="author"
      :busy="busy"
      @submit="reassign"
      @error="error = $event"
    />
  </template>
</template>
<style scoped src="~/assets/fiche-block.css"></style>
<style scoped>
.block-objectifs {
  --accent: var(--c-seq-intro);
}
.block-pre_anim {
  --accent: var(--c-seq-bleu);
}
.block-post_anim {
  --accent: var(--c-seq-dvp);
}
.block-public_specifique {
  --accent: #7a7167;
}
.fiche-layout {
  display: grid;
  grid-template-columns: 420px minmax(0, 1fr);
  gap: 24px;
  align-items: start;
}
.fiche-main {
  grid-column: 2;
  grid-row: 1;
  min-width: 0;
}
/* La colonne est le composant FicheAside : sa place dans la grille se règle ici. */
.fiche-aside {
  grid-column: 1;
  grid-row: 1;
  position: sticky;
  top: calc(var(--site-h, 0px) + var(--fiche-h, 0px) + 16px);
  display: grid;
  gap: 16px;
}
.fiche-aside .card {
  margin: 0;
}
.timeline {
  --seq-color: var(--c-primary);
  position: relative;
  margin: 0;
  padding: 0;
  list-style: none;
}
.edit-aside {
  max-height: calc(100vh - var(--site-h, 0px) - var(--fiche-h, 0px) - 32px);
  overflow-y: auto;
  overscroll-behavior: contain;
}
.aside-spacer {
  height: 50px;
}
.edit-summary {
  gap: 4px;
}
.edit-summary label,
.edit-summary :deep(label) {
  margin: 8px 0 0;
}
.edit-summary fieldset {
  margin: 8px 0 0;
  padding: 10px 12px;
  background: var(--c-soft);
}
.edit-summary legend {
  font-size: 0.8rem;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--c-muted);
}
@media (max-width: 900px) {
  .fiche-layout {
    grid-template-columns: minmax(0, 1fr);
  }
  .fiche-main,
  .fiche-aside {
    grid-column: 1;
    grid-row: auto;
    position: static;
  }
  .edit-aside {
    max-height: none;
    overflow: visible;
  }
  .aside-spacer {
    display: none;
  }
}
/* Tablette : colonne de gauche sur un tiers de la largeur. */
@media screen and (min-width: 761px) and (max-width: 1180px) {
  .fiche-layout {
    grid-template-columns: minmax(0, 1fr) minmax(0, 2fr);
    gap: 16px;
  }
  .fiche-main {
    grid-column: 2;
    grid-row: 1;
  }
  .fiche-aside {
    grid-column: 1;
    grid-row: 1;
  }
  /* Colonne repliée : une bande sur toute la hauteur, à gauche de la fiche. */
  .fiche-layout:has(> .fiche-aside.collapsed) {
    grid-template-columns: 44px minmax(0, 1fr);
  }
  .fiche-aside.collapsed {
    position: static;
    align-self: stretch;
    grid-template-rows: minmax(0, 1fr);
    max-height: none;
    overflow: visible;
  }
}
@media screen and (max-width: 760px) {
  .summary-hidden .summary {
    display: none;
  }
}
@media print {
  .fiche-layout {
    display: block;
  }
  .fiche-nav,
  .fiche-aside .toc {
    display: none;
  }
  .fiche-aside {
    position: static;
  }
}
</style>
