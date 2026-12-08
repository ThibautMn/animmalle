<script setup>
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
definePageMeta({ validate: (route) => isAnimationId(route.params.id) })
const route = useRoute()
const api = useApi()
const session = useSessionStore()
const catalog = useCatalog()
const creating = route.params.id === 'nouveau'
const item = ref({
  titre: '',
  statut: 3,
  lieu: '',
  fk_duree_id: null,
  tags: [],
  sequences: [],
  ...Object.fromEntries(animationFields.map(([key]) => [key, '']))
})
const comments = ref([])
const comment = ref('')
const author = ref('')
// Fiches des médias et des outils facilitateurs, par identifiant.
const mediaItems = ref({})
const outilItems = ref({})
const outilDialog = ref(null)
const sequenceDialog = ref(null)
// Séquence (index) qui recevra l'outil choisi dans la fenêtre modale.
const outilTarget = ref(null)
const { busy, error, run } = useAction({ busy: ref(true) })
const reassignDialog = ref(null)
const { draft, editing, resetDraft, cancel } = useEditableDraft(
  () => item.value,
  {
    editing: creating
  }
)
const canEdit = computed(
  () =>
    session.canWrite &&
    (creating ||
      session.is_admin ||
      (item.value.auteurs === session.user?.name && item.value.statut !== 1))
)
const path = apiPath('animations', route.params.id)
const { neighbors, loadNeighbors } = useNeighbors(path, 'animation_search')
const loadOutils = (ids) =>
  ensureResources(
    ids,
    outilItems.value,
    (id) => api(apiPath('outils', id)),
    'Outil indisponible'
  )
const loadMedia = (ids) =>
  ensureResources(
    ids,
    mediaItems.value,
    (id) => api(`/media/${id}`),
    'Média indisponible'
  )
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
async function action(suffix, method, body) {
  await run(async () => {
    await api(path + suffix, { method, body })
    await load()
  })
}
const { askConfirm } = useConfirm()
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
function openOutilDialog(index) {
  outilTarget.value = index
  outilDialog.value.open()
}
function addOutil(outil) {
  const seq = draft.value.sequences[outilTarget.value]
  if (!seq || seq.outils.includes(outil.id)) return
  outilItems.value[outil.id] = outil
  seq.outils.push(outil.id)
  outilDialog.value.close()
}
// Ajoute une copie de la séquence choisie : l'originale n'est jamais modifiée.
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
async function removeSequence(index) {
  if (await askConfirm('Retirer cette séquence de l’animation ?'))
    draft.value.sequences.splice(index, 1)
}
async function reassign() {
  await action('/author', 'PUT', { auteurs: author.value })
  if (!error.value) reassignDialog.value.close()
}
async function publishComment() {
  await action('/comments', 'POST', { commentaire: comment.value })
  if (!error.value) comment.value = ''
}
async function removeComment(id) {
  if (await askConfirm('Supprimer ce commentaire ?'))
    await action(`/comments/${id}`, 'DELETE')
}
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
