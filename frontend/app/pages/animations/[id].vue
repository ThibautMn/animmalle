<script setup>
import { useSessionStore } from '~/stores/session'
import {
  animationFields,
  sequenceFields,
  sequenceRefs,
  newSequence,
  copySequence,
  formatMinutes,
  animationPayload,
  moveSequence,
} from '../../../lib/forms.mjs'
const window = globalThis.window
const route = useRoute()
// Colonne de gauche repliable sur tablette ; le choix est conservé d'une fiche à l'autre.
const asideHidden = useState('fiche-aside-hidden', () => false)
// Sur téléphone, c'est l'encart des informations clés qui peut être masqué.
const summaryHidden = useState('fiche-summary-hidden', () => false)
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
  ...Object.fromEntries(animationFields.map(([key]) => [key, ''])),
})
const draft = ref(null)
const comments = ref([])
const comment = ref('')
const author = ref('')
const suggestions = ref([])
const mediaItems = ref({})
// Fiches complètes des outils facilitateurs, par identifiant.
const outilItems = ref({})
const outilDialog = ref(null)
const sequenceDialog = ref(null)
// Séquence (index) qui recevra l'outil choisi dans la fenêtre modale.
const outilTarget = ref(null)
const error = ref('')
const neighbors = ref(null)
const animationSearch = useState('animation_search', () => null)
const busy = ref(true)
const reassignDialog = ref(null)
const menu = ref(null)
const editing = ref(creating)
const canEdit = computed(
  () =>
    session.canWrite &&
    (creating ||
      session.is_admin ||
      (item.value.auteurs === session.user?.name && item.value.statut !== 1)),
)
const path = `/animations/${route.params.id}`
// État enregistré de la fiche : il détermine les actions proposées en édition.
const isDraft = computed(() => item.value.statut === 3)
const hasStateChoice = computed(() => [1, 2].includes(item.value.statut))
async function load() {
  error.value = ''
  busy.value = true
  try {
    await catalog.load()
    if (!creating) {
      item.value = await api(path)
      comments.value = (await api(`${path}/comments`)).items
      author.value = item.value.auteurs
      const outilIds = [
        ...new Set(item.value.sequences.flatMap((seq) => seq.outils)),
      ]
      await Promise.all(
        outilIds.map(async (id) => {
          try {
            outilItems.value[id] = await api(`/outils/${id}`)
          } catch {
            outilItems.value[id] = { id, nom: 'Outil indisponible' }
          }
        }),
      )
      const mediaIds = [
        ...new Set(item.value.sequences.flatMap((seq) => seq.materiel)),
      ]
      await Promise.all(
        mediaIds.map(async (id) => {
          try {
            const media = await api(`/media/${id}`)
            mediaItems.value[id] = media
          } catch {
            mediaItems.value[id] = { id, nom: 'Média indisponible' }
          }
        }),
      )
    }
    draft.value = structuredClone(toRaw(item.value))
    if (!creating) loadNeighbors()
    // La durée est envoyée par son champ dédié ; le backend l’ajoute aux tags.
    const durationIds = new Set(
      catalog.family('ref.duree').map((tag) => tag.id),
    )
    draft.value.tags = draft.value.tags.filter((id) => !durationIds.has(id))
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
async function loadNeighbors() {
  try {
    const fetchNeighbors = (query) =>
      api(`${path}/neighbors`, { query, retry: 0 })
    let result = await fetchNeighbors(animationSearch.value || {})
    // Fiche absente de la dernière recherche : on revient à la liste complète
    if (!result.found && animationSearch.value) {
      animationSearch.value = null
      result = await fetchNeighbors({})
    }
    neighbors.value = result.found ? result : null
  } catch {
    neighbors.value = null
  }
}
async function save() {
  busy.value = true
  error.value = ''
  try {
    const body = animationPayload(draft.value)
    const durationIds = new Set(
      catalog.family('ref.duree').map((tag) => tag.id),
    )
    body.tags = body.tags.filter((id) => !durationIds.has(id))
    const result = await api(creating ? '/animations' : path, {
      method: creating ? 'POST' : 'PUT',
      body,
    })
    if (creating) {
      editing.value = false
      await navigateTo(`/animations/${result.id}`)
    } else {
      editing.value = false
      await load()
    }
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
async function action(suffix, method, body) {
  busy.value = true
  error.value = ''
  try {
    await api(path + suffix, { method, body })
    await load()
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
const { confirmDelete } = useConfirmDelete()
async function remove() {
  if (
    !(await confirmDelete(
      'Supprimer définitivement cette animation et ses commentaires ?',
    ))
  )
    return
  busy.value = true
  error.value = ''
  try {
    await api(path, { method: 'DELETE' })
    await navigateTo('/animations')
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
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
    ...copy.outils
      .filter((id) => !outilItems.value[id])
      .map(async (id) => {
        try {
          outilItems.value[id] = await api(`/outils/${id}`)
        } catch {
          outilItems.value[id] = { id, nom: 'Outil indisponible' }
        }
      }),
    ...copy.materiel
      .filter((id) => !mediaItems.value[id])
      .map(async (id) => {
        try {
          mediaItems.value[id] = await api(`/media/${id}`)
        } catch {
          mediaItems.value[id] = { id, nom: 'Média indisponible' }
        }
      }),
  ])
}
function removeOutil(seq, index) {
  seq.outils.splice(index, 1)
}
function removeSequence(index) {
  if (window.confirm('Retirer cette séquence de l’animation ?'))
    draft.value.sequences.splice(index, 1)
}
async function searchUsers() {
  try {
    suggestions.value = (
      await api('/users', { query: { q: author.value } })
    ).items
  } catch (e) {
    error.value = e.message
  }
}
async function reassign() {
  await action('/author', 'PUT', { auteurs: author.value })
  if (!error.value) reassignDialog.value.close()
}
function openReassign() {
  menu.value.open = false
  reassignDialog.value.showModal()
}
function removeFromMenu() {
  menu.value.open = false
  remove()
}
async function publishComment() {
  await action('/comments', 'POST', { commentaire: comment.value })
  if (!error.value) comment.value = ''
}
function removeComment(id) {
  if (window.confirm('Supprimer ce commentaire ?'))
    action(`/comments/${id}`, 'DELETE')
}
function cancel() {
  draft.value = structuredClone(toRaw(item.value))
  editing.value = false
}
onBeforeRouteLeave(
  () =>
    !editing.value ||
    window.confirm('Quitter sans enregistrer les modifications ?'),
)
let headObserver
const headEl = ref(null)
watch(headEl, (el) => {
  headObserver?.disconnect()
  if (!el || typeof ResizeObserver === 'undefined') return
  headObserver = new ResizeObserver(() => {
    document.documentElement.style.setProperty(
      '--fiche-h',
      `${el.offsetHeight}px`
    )
  })
  headObserver.observe(el)
})
onBeforeUnmount(() => {
  headObserver?.disconnect()
  document.documentElement.style.removeProperty('--fiche-h')
})
onMounted(load)
</script>
<template>
  <NuxtLink to="/animations">← Pédathèque</NuxtLink>
  <p v-if="error" role="alert" class="error">{{ error }}</p>
  <p v-if="busy" role="status">Chargement…</p>
  <template v-if="draft">
    <header ref="headEl" class="fiche-head">
      <div class="fiche-title">
        <template v-if="editing">
          <input
            v-model="draft.titre"
            form="fiche-form"
            class="title-input"
            aria-label="Titre *"
            placeholder="Titre de l’animation *"
            required
            maxlength="100"
          />
        </template>
        <template v-else>
          <h1>{{ item.titre }}</h1>
          <span class="badge" :class="`statut-${item.statut}`">{{
            { 1: 'Validée', 2: 'À valider', 3: 'Brouillon', 4: 'Archivée' }[item.statut]
          }}</span>
        </template>
      </div>
      <p v-if="editing" class="muted">
        {{ creating ? 'Création d’une animation' : 'Modification' }} · le titre
        et les références des séquences sont obligatoires.
      </p>
      <p v-else class="muted">
        {{ item.auteurs }} · modifiée le {{ item.date_modif }}
      </p>
      <div v-if="editing" class="actions edit-actions tip-below tip-start">
        <template v-if="isDraft">
          <PButton
            type="submit"
            form="fiche-form"
            class="secondary"
            label="Enregistrer le brouillon"
            data-tooltip="Enregistre votre travail sans prévenir les administrateurs : vous pourrez le compléter plus tard"
            :disabled="busy"
            @click="draft.statut = 3"
          />
          <PButton
            type="submit"
            form="fiche-form"
            label="Finaliser"
            data-tooltip="Enregistre la version finale et prévient les administrateurs pour qu'ils valident l'animation"
            :disabled="busy"
            @click="draft.statut = 2"
          />
        </template>
        <PButton
          v-else
          type="submit"
          form="fiche-form"
          label="Enregistrer"
          data-tooltip="Enregistre les modifications de l'animation"
          :disabled="busy"
        />
        <PButton
          v-if="!creating"
          type="button"
          class="secondary"
          label="Annuler"
          data-tooltip="Abandonne les modifications et revient à la fiche"
          @click="cancel"
        />
        <label v-if="hasStateChoice" class="state-field"
          >État<select v-model="draft.statut" form="fiche-form">
            <option :value="3">Brouillon</option>
            <option :value="2">Complète, à valider</option>
            <option v-if="session.is_admin" :value="1">Validée</option>
            <option v-if="session.is_admin" :value="4">Archivée</option>
          </select></label
        >
      </div>
      <div v-else class="actions tip-below tip-start">
        <PButton
          v-if="canEdit"
          label="Modifier"
          data-tooltip="Passe la fiche en mode modification"
          :disabled="busy"
          @click="editing = true"
        /><PButton
          v-if="session.is_admin && item.statut !== 1"
          label="Valider"
          data-tooltip="Marque l'animation comme validée (réservé aux administrateurs)"
          :disabled="busy"
          @click="action('/validate', 'POST')"
        /><DownloadButton
          :path="`${path}/download`"
          :filename="`${item.titre}.zip`"
          label="Télécharger le kit"
          data-tooltip="Télécharge l'animation et ses médias dans une archive ZIP"
          icon="pi-box"
          show-label
        /><PButton
          class="icon-button"
          aria-label="Imprimer"
          data-tooltip="Ouvre la fenêtre d'impression de la fiche"
          @click="window.print()"
          ><ActionIcon name="print"
        /></PButton>
        <details v-if="canEdit || session.is_admin" ref="menu" class="more">
          <summary
            class="icon-button"
            aria-label="Autres actions"
            data-tooltip="Réattribuer ou supprimer l'animation"
          >
            <ActionIcon name="more" />
          </summary>
          <ul>
            <li v-if="session.is_admin">
              <button type="button" :disabled="busy" @click="openReassign">
                Réattribuer la fiche…
              </button>
            </li>
            <li v-if="canEdit">
              <button
                type="button"
                class="danger-item"
                :disabled="busy"
                @click="removeFromMenu"
              >
                Supprimer l’animation
              </button>
            </li>
          </ul>
        </details>
      </div>
    </header>
      <nav v-if="neighbors && !editing" class="fiche-nav" aria-label="Animations voisines">
        <NuxtLink
          v-if="neighbors.previous"
          class="nav-arrow nav-prev"
          :to="`/animations/${neighbors.previous.id}`"
          :aria-label="`Animation précédente : ${neighbors.previous.titre}`"
          :data-tooltip="`Passe à l'animation précédente : ${neighbors.previous.titre}`"
          >‹</NuxtLink
        >
        <NuxtLink
          v-if="neighbors.next"
          class="nav-arrow nav-next"
          :to="`/animations/${neighbors.next.id}`"
          :aria-label="`Animation suivante : ${neighbors.next.titre}`"
          :data-tooltip="`Passe à l'animation suivante : ${neighbors.next.titre}`"
          >›</NuxtLink
        >
      </nav>
      <form
        v-if="editing"
        id="fiche-form"
        class="fiche-layout"
        @submit.prevent="save"
      >
        <aside
          class="fiche-aside edit-aside"
          :class="{ collapsed: asideHidden, 'summary-hidden': summaryHidden }"
        >
          <button
            type="button"
            class="aside-toggle"
            aria-controls="fiche-edit-aside"
            :aria-expanded="!asideHidden"
            :aria-label="
              asideHidden
                ? 'Afficher la colonne de gauche'
                : 'Masquer la colonne de gauche'
            "
            @click="asideHidden = !asideHidden"
          >
            <span>
              <i
                :class="[
                  'pi',
                  asideHidden ? 'pi-angle-double-right' : 'pi-angle-double-left',
                ]"
                aria-hidden="true"
              />
              {{ asideHidden ? 'Informations' : 'Masquer' }}
            </span>
          </button>
          <div id="fiche-edit-aside" class="aside-content">
            <button
              type="button"
              class="summary-toggle"
              :aria-expanded="!summaryHidden"
              @click="summaryHidden = !summaryHidden"
            >
              <i
                :class="['pi', summaryHidden ? 'pi-eye' : 'pi-eye-slash']"
                aria-hidden="true"
              />
              {{ summaryHidden ? 'Afficher les infos' : 'Masquer les infos' }}
            </button>
            <section class="summary card edit-summary">
              <RefSelect
                v-model="draft.fk_duree_id"
                :items="catalog.family('ref.duree')"
                label="Durée totale"
              />
              <label>Lieu<input v-model="draft.lieu" /></label>
              <TagPicker
                v-for="group in [
                  'ref.thematiques',
                  'ref.lieux',
                  'ref.saison',
                  'ref.public',
                ]"
                :key="group"
                v-model="draft.tags"
                :items="catalog.family(group)"
                :legend="
                  catalog.items.value.find((tag) => tag.code === group)?.label ||
                  group
                "
              />
            </section>
            <div class="aside-spacer" aria-hidden="true"></div>
          </div>
        </aside>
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
            <li
              v-for="(seq, index) in draft.sequences"
              :key="seq.id || index"
              class="sequence"
              :class="catalog.sequenceKind(seq)"
            >
              <div class="rail" aria-hidden="true">
                <span class="rail-label">{{
                  catalog.label(seq.fk_type_seq_id)
                }}</span>
              </div>
              <span class="step" aria-hidden="true">{{ index + 1 }}</span>
              <article class="card">
                <header class="seq-edit-head">
                  <input
                    v-model="seq.titre"
                    class="seq-title-input"
                    aria-label="Titre de la séquence *"
                    :title="`Séquence ${index + 1}`"
                    placeholder="Titre de la séquence *"
                    required
                    maxlength="100"
                  />
                  <div class="seq-tools tip-above">
                    <PButton
                      type="button"
                      class="icon-button secondary"
                      aria-label="Monter la séquence"
                      data-tooltip="Monte la séquence d'un cran"
                      :disabled="index === 0"
                      @click="moveSequence(draft.sequences, index, -1)"
                      ><ActionIcon name="up"
                    /></PButton>
                    <PButton
                      type="button"
                      class="icon-button secondary"
                      aria-label="Descendre la séquence"
                      data-tooltip="Descend la séquence d'un cran"
                      :disabled="index === draft.sequences.length - 1"
                      @click="moveSequence(draft.sequences, index, 1)"
                      ><ActionIcon name="down"
                    /></PButton>
                    <PButton
                      type="button"
                      class="icon-button secondary danger-icon"
                      aria-label="Retirer la séquence"
                      data-tooltip="Retire la séquence de l'animation"
                      @click="removeSequence(index)"
                      ><ActionIcon name="delete"
                    /></PButton>
                  </div>
                </header>
                <div class="grid seq-refs">
                  <RefSelect
                    v-for="[key, family, label] in sequenceRefs"
                    :key="key"
                    v-model="seq[key]"
                    :items="catalog.family(family)"
                    :label="label + ' *'"
                    required
                  />
                  <div>
                    <label :for="`seq-duree-${index}`">Durée (minutes) *</label>
                    <DurationStepper
                      :id="`seq-duree-${index}`"
                      v-model="seq.duree_minutes"
                      :min="1"
                      :step-floor="5"
                      :max="1440"
                      required
                    />
                  </div>
                </div>
                <fieldset
                  v-for="[key, label] in sequenceFields"
                  :key="key"
                  class="block block-sequence"
                  :class="`block-seq-${key}`"
                >
                  <legend>{{ label }}</legend>
                  <RichEditor v-model="seq[key]" :label="label" />
                </fieldset>
                <div class="seq-outils">
                  <div
                    v-for="(id, outilIndex) in seq.outils"
                    :key="id"
                    class="animation-outil"
                  >
                    <div class="seq-tools tip-above">
                      <PButton
                        type="button"
                        class="icon-button secondary"
                        aria-label="Monter l'outil"
                        data-tooltip="Monte l'outil d'un cran"
                        :disabled="outilIndex === 0"
                        @click="moveSequence(seq.outils, outilIndex, -1)"
                        ><ActionIcon name="up"
                      /></PButton>
                      <PButton
                        type="button"
                        class="icon-button secondary"
                        aria-label="Descendre l'outil"
                        data-tooltip="Descend l'outil d'un cran"
                        :disabled="outilIndex === seq.outils.length - 1"
                        @click="moveSequence(seq.outils, outilIndex, 1)"
                        ><ActionIcon name="down"
                      /></PButton>
                      <PButton
                        type="button"
                        class="icon-button secondary danger-icon"
                        aria-label="Retirer l'outil"
                        data-tooltip="Retire l'outil de la séquence"
                        @click="removeOutil(seq, outilIndex)"
                        ><ActionIcon name="delete"
                      /></PButton>
                    </div>
                    <OutilSheet
                      v-if="outilItems[id]"
                      :item="outilItems[id]"
                      embedded
                    />
                  </div>
                  <div class="tip-above tip-start">
                    <PButton
                      type="button"
                      class="secondary"
                      label="Ajouter un outil facilitateur"
                      data-tooltip="Choisit un outil facilitateur à ajouter à cette séquence"
                      @click="openOutilDialog(index)"
                    />
                  </div>
                </div>
                <MediaEditor v-model="seq.materiel" :media="mediaItems" />
              </article>
            </li>
          </ol>
          <div class="add-sequence">
            <span class="tip-above tip-start"><PButton
              type="button"
              class="secondary"
              label="Ajouter une séquence"
              data-tooltip="Ajoute une séquence vide à la fin de l'animation"
              @click="draft.sequences.push(newSequence())"
            /></span>
            <span class="tip-above tip-start"><PButton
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
        <aside
          class="fiche-aside"
          :class="{ collapsed: asideHidden, 'summary-hidden': summaryHidden }"
        >
          <button
            type="button"
            class="aside-toggle"
            aria-controls="fiche-view-aside"
            :aria-expanded="!asideHidden"
            :aria-label="
              asideHidden
                ? 'Afficher la colonne de gauche'
                : 'Masquer la colonne de gauche'
            "
            @click="asideHidden = !asideHidden"
          >
            <span>
              <i
                :class="[
                  'pi',
                  asideHidden ? 'pi-angle-double-right' : 'pi-angle-double-left',
                ]"
                aria-hidden="true"
              />
              {{ asideHidden ? 'Informations' : 'Masquer' }}
            </span>
          </button>
          <div id="fiche-view-aside" class="aside-content">
            <button
              type="button"
              class="summary-toggle"
              :aria-expanded="!summaryHidden"
              @click="summaryHidden = !summaryHidden"
            >
              <i
                :class="['pi', summaryHidden ? 'pi-eye' : 'pi-eye-slash']"
                aria-hidden="true"
              />
              {{ summaryHidden ? 'Afficher les infos' : 'Masquer les infos' }}
            </button>
            <AnimationSummary :item="item" />
            <SequenceToc :sequences="item.sequences" />
          </div>
        </aside>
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
            <li
              v-for="(seq, index) in item.sequences"
              :id="`seq-${index + 1}`"
              :key="seq.id"
              class="sequence"
              :class="catalog.sequenceKind(seq)"
            >
              <div class="rail">
                <span class="rail-label">{{
                  catalog.label(seq.fk_type_seq_id)
                }}</span>
              </div>
              <span class="step" aria-hidden="true">{{ index + 1 }}</span>
              <article class="card">
                <header>
                  <h3>{{ seq.titre }}</h3>
                  <ul class="chips" aria-label="Caractéristiques">
                    <li
                      v-for="[key, , label] in sequenceRefs.slice(1)"
                      v-show="seq[key]"
                      :key="key"
                      :title="label"
                    >
                      {{ catalog.label(seq[key]) }}
                    </li>
                    <li
                      v-show="formatMinutes(seq.duree_minutes)"
                      class="chip-duration"
                      title="Durée"
                    >
                      {{ formatMinutes(seq.duree_minutes) }}
                    </li>
                  </ul>
                </header>
                <fieldset
                  v-show="seq.description"
                  class="block block-sequence block-deroulement"
                >
                  <legend>Déroulement</legend>
                  <RichText :text="seq.description" />
                </fieldset>
                <fieldset
                  v-show="seq.objectifs"
                  class="block block-sequence block-objectifs"
                >
                  <legend>Objectifs</legend>
                  <RichText :text="seq.objectifs" />
                </fieldset>
                <fieldset
                  v-show="seq.materiel_div"
                  class="block block-sequence block-materiel"
                >
                  <legend>Matériel complémentaire</legend>
                  <RichText :text="seq.materiel_div" />
                </fieldset>
                <div v-if="seq.outils.length" class="seq-outils">
                  <OutilSheet
                    v-for="id in seq.outils"
                    :key="id"
                    :item="outilItems[id] || { id }"
                    embedded
                  />
                </div>
                <div v-if="seq.materiel.length">
                  <h4>Médias</h4>
                  <SequenceMedia
                    :items="seq.materiel.map((id) => mediaItems[id])"
                  />
                </div>
              </article>
            </li>
          </ol>
          <details class="comments card">
            <summary>
              <h2>Commentaires ({{ comments.length }})</h2>
            </summary>
            <article v-for="entry in comments" :key="entry.id" class="comment">
              <header>
                <strong>{{ entry.auteur }}</strong>
                <span class="muted">{{ entry.date }}</span>
                <PButton
                  v-if="
                    session.canWrite &&
                    (session.is_admin || entry.auteur === session.user.name)
                  "
                  class="icon-button comment-delete"
                  aria-label="Supprimer le commentaire"
                  title="Supprimer le commentaire"
                  :disabled="busy"
                  @click="removeComment(entry.id)"
                  ><ActionIcon name="delete"
                /></PButton>
              </header>
              <p class="prose">{{ entry.commentaire }}</p>
            </article>
            <p v-if="!comments.length" class="muted">Aucun commentaire.</p>
            <form v-if="session.canWrite" @submit.prevent="publishComment">
              <label
                >Votre commentaire<textarea
                  v-model="comment"
                  required
                  maxlength="100000"
                /></label
              ><PButton type="submit" label="Publier" :disabled="busy" />
            </form>
          </details>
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
    <dialog v-if="session.is_admin" ref="reassignDialog" class="reassign">
      <form @submit.prevent="reassign">
        <h2>Réattribuer la fiche</h2>
        <label
          >Auteur<input
            v-model="author"
            list="users"
            required
            maxlength="200"
            @input="author.trim().length >= 2 && searchUsers()"
        /></label>
        <datalist id="users">
          <option v-for="name in suggestions" :key="name" :value="name" />
        </datalist>
        <div class="actions">
          <PButton type="submit" label="Réattribuer" :disabled="busy" />
          <PButton
            type="button"
            class="secondary"
            label="Annuler"
            @click="reassignDialog.close()"
          />
        </div>
      </form>
    </dialog>
  </template>
</template>
<style scoped>
.fiche-head {
  margin: 12px 0 20px;
}
.fiche-head {
  position: sticky;
  top: var(--site-h, 0px);
  z-index: 15;
  margin: 0 0 20px;
  padding: 12px 0 8px;
  border-bottom: 1px solid var(--c-line);
  background: var(--c-bg);
}
.fiche-main header {
  position: static;
  z-index: auto;
}
.fiche-title {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}
.fiche-title h1 {
  margin: 0;
}
.fiche-head p {
  margin: 4px 0 12px;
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
.aside-toggle,
.summary-toggle {
  display: none;
}
.aside-content {
  display: contents;
}
.timeline {
  position: relative;
  margin: 0;
  padding: 0;
  list-style: none;
}
.timeline {
  --seq-color: var(--c-primary);
}
.rail {
  position: absolute;
  top: 12px;
  bottom: -16px;
  left: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 36px;
  padding: 46px 0 8px;
  border-radius: 18px 18px 0 0;
  background: color-mix(in srgb, var(--seq-color) 18%, white);
}
.sequence:last-child .rail {
  bottom: 0;
  border-radius: 18px;
}
/* Reste visible sous l'en-tête pendant le défilement d'une longue séquence. */
.rail-label {
  position: sticky;
  top: calc(var(--site-h, 0px) + var(--fiche-h, 0px) + 16px);
  max-height: 124px;
  writing-mode: vertical-rl;
  transform: rotate(180deg);
  text-align: right;
  font-size: 0.75rem;
  font-weight: 700;
  line-height: 1.15;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: color-mix(in srgb, var(--seq-color) 70%, black);
}
.sequence {
  position: relative;
  padding-left: 52px;
  scroll-margin-top: max(120px, 30vh);
}
.step {
  position: absolute;
  top: 12px;
  left: 0;
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  background: var(--seq-color);
  color: #fff;
  font-weight: 700;
  box-shadow: 0 0 0 4px var(--c-bg);
}
.sequence > .card {
  /* Hauteur nécessaire au nom de la partie écrit dans la bande. */
  min-height: 190px;
  border-color: color-mix(in srgb, var(--seq-color) 35%, var(--c-line));
}
.sequence h3 {
  margin: 0 0 8px;
}
.sequence h4 {
  margin: 14px 0 4px;
  font-size: 0.8rem;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--c-muted);
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.chips li {
  padding: 2px 10px;
  border-radius: 20px;
  background: var(--c-primary-soft);
  color: var(--c-primary-dark);
  font-size: 0.85rem;
}
.chips .chip-duration {
  background: var(--c-primary-mid);
  font-weight: 600;
}
@media (max-width: 600px) {
  .sequence {
    padding-left: 44px;
  }
  .step {
    width: 30px;
    height: 30px;
  }
  .rail {
    width: 30px;
  }
  .rail-label {
    font-size: 0.68rem;
  }
}
.block {
  --accent: var(--c-primary);
  min-width: 0;
  margin: 0 0 18px;
  padding: 8px 20px 14px 22px;
  border: 1.5px solid color-mix(in srgb, var(--accent) 45%, white);
  border-radius: var(--radius);
  background: color-mix(in srgb, var(--accent) 7%, white);
}
.block legend {
  padding: 0 10px;
  font-size: 0.98rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: color-mix(in srgb, var(--accent) 75%, black);
}
.block-sequence {
  margin: 14px 0 0;
  padding: 4px 16px 10px 18px;
}
.block-deroulement {
  background: var(--c-surface);
}
.block-materiel {
  --accent: #b07a1a;
}
.block .prose {
  margin: 0;
}
.block-objectifs {
  --accent: #1f8a70;
}
.block-pre_anim {
  --accent: #3a6fc4;
}
.block-post_anim {
  --accent: #8a4fc0;
}
.block-public_specifique {
  --accent: #7a7167;
}
.block-seq-description {
  background: var(--c-surface);
}
.block-seq-objectifs {
  --accent: #1f8a70;
}
.block-seq-materiel_div {
  --accent: #b07a1a;
}
.block .rich {
  margin-top: 0;
  border-color: color-mix(in srgb, var(--accent) 30%, white);
}
.title-input {
  flex: 1;
  min-width: min(100%, 320px);
  margin: 0;
  font-size: 1.5rem;
  font-weight: 500;
}
.state-field {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: 0;
}
.state-field select {
  width: auto;
  margin: 0;
}
.edit-aside {
  max-height: calc(
    100vh - var(--site-h, 0px) - var(--fiche-h, 0px) - 32px
  );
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
.seq-outils {
  display: grid;
  gap: 16px;
  margin-top: 14px;
}
.animation-outil {
  display: grid;
  gap: 6px;
}
.animation-outil .seq-tools {
  justify-self: end;
}
.seq-edit-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.seq-title-input {
  flex: 1;
  margin: 0;
  font-size: 1.17rem;
  font-weight: 600;
}
.seq-tools {
  display: flex;
  gap: 4px;
}
.seq-tools :deep(.icon-button) {
  min-width: 36px;
  min-height: 36px;
  margin: 0;
  padding: 6px;
}
.seq-tools :deep(.danger-icon) {
  color: var(--c-danger);
}
.seq-refs {
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 0 12px;
  margin-top: 4px;
}
.sequence :deep(details) {
  margin-top: 14px;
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
/* Tablette : colonne de gauche sur un tiers de la largeur, pastilles réduites. */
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
  .chips li {
    padding: 1px 8px;
    font-size: 0.75rem;
  }
  .aside-toggle {
    display: flex;
    justify-content: center;
    padding: 6px 10px;
    background: var(--c-primary-soft);
    color: var(--c-primary-dark);
    font-size: 0.9rem;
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
  .collapsed .aside-toggle {
    align-items: flex-start;
    min-height: 190px;
    padding: 12px 0;
  }
  /* Le libellé reste visible pendant le défilement. */
  .collapsed .aside-toggle span {
    position: sticky;
    top: calc(var(--site-h, 0px) + var(--fiche-h, 0px) + 16px);
    display: flex;
    align-items: center;
    gap: 8px;
    writing-mode: vertical-rl;
  }
  .collapsed .aside-content {
    display: none;
  }
}
/* Téléphone : petit bouton qui masque l'encart des informations clés. */
@media screen and (max-width: 760px) {
  .summary-toggle {
    display: inline-flex;
    justify-self: end;
    min-height: 40px;
    margin: 0 0 -8px;
    padding: 6px 12px;
    font-size: 0.9rem;
    background: var(--c-primary-soft);
    color: var(--c-primary-dark);
  }
  .summary-hidden .summary {
    display: none;
  }
}
@media print {
  .fiche-layout {
    display: block;
  }
}
.fiche-head :deep(.icon-button) {
  min-width: 40px;
  min-height: 40px;
  padding: 8px;
  background: var(--c-primary-soft);
  color: var(--c-primary-dark);
}
.fiche-head :deep(.icon-button.danger) {
  background: var(--c-primary-soft);
  color: var(--c-danger);
}
.fiche-head .actions {
  align-items: center;
  gap: 8px;
}
/* Téléphone : les info-bulles d'édition s'alignent sur la barre pour rester à l'écran. */
@media screen and (max-width: 600px) {
  .edit-actions :deep([data-tooltip]) {
    position: static;
  }
}
.more {
  position: relative;
}
.more summary {
  display: grid;
  place-items: center;
  list-style: none;
  cursor: pointer;
  border-radius: var(--radius);
}
.more summary::-webkit-details-marker {
  display: none;
}
.more ul {
  position: absolute;
  right: 0;
  z-index: 10;
  min-width: 220px;
  margin: 4px 0 0;
  padding: 4px;
  list-style: none;
  background: var(--c-surface);
  border: 1px solid var(--c-line);
  border-radius: var(--radius);
  box-shadow: var(--shadow-hover);
}
.more li button {
  width: 100%;
  padding: 8px 12px;
  border: 0;
  background: transparent;
  color: var(--c-text);
  font: inherit;
  text-align: left;
  cursor: pointer;
  border-radius: var(--radius);
}
.more li button:hover:not(:disabled) {
  background: var(--c-primary-soft);
}
.more .danger-item {
  color: var(--c-danger);
}
.reassign {
  width: min(440px, 92vw);
  padding: 24px;
  border: 1px solid var(--c-line);
  border-radius: var(--radius);
}
.reassign h2 {
  margin-top: 0;
}
.reassign .actions {
  margin-top: 16px;
}
.comments > summary {
  cursor: pointer;
  list-style: none;
}
.comments > summary::-webkit-details-marker {
  display: none;
}
.comments > summary h2 {
  display: inline;
  margin: 0;
  font-size: 1.1rem;
}
.comments > summary::before {
  content: '▸ ';
}
.comments[open] > summary::before {
  content: '▾ ';
}
.comment {
  padding: 12px 0;
  border-bottom: 1px solid var(--c-line);
}
.comment header {
  display: flex;
  align-items: center;
  gap: 10px;
}
.comment .prose {
  margin: 6px 0 0;
}
.comment-delete {
  margin-left: auto;
  min-width: 32px;
  min-height: 32px;
  padding: 4px;
  background: transparent;
  color: var(--c-danger);
}
@media print {
  .fiche-nav {
    display: none;
  }
  .fiche-aside {
    position: static;
  }
  .fiche-aside .toc,
  .comments,
  .more,
  .reassign {
    display: none;
  }
  .sequence {
    break-inside: avoid;
  }
}
.nav-arrow {
  position: fixed;
  top: 50%;
  z-index: 20;
  display: grid;
  place-items: center;
  width: 48px;
  height: 76px;
  transform: translateY(-50%);
  border-radius: var(--radius);
  background: var(--c-primary-mid);
  color: var(--c-primary-dark);
  font-size: 2.4rem;
  line-height: 1;
  text-decoration: none;
  box-shadow: 0 2px 8px rgb(180 100 0 / 20%);
  opacity: 0.85;
  transition: opacity 0.15s;
}
.nav-arrow:hover,
.nav-arrow:focus-visible {
  background: var(--c-primary);
  color: var(--c-on-primary);
  opacity: 1;
}
.nav-prev {
  left: 6px;
}
.nav-next {
  right: 6px;
}
@media (max-width: 900px) {
  .nav-arrow {
    width: 30px;
    height: 48px;
  }
}
</style>
