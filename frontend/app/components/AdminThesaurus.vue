<script setup>
/**
 * Administration du thésaurus : par groupe, ajout, renommage, suppression et réordonnancement des mots-clés.
 */
import { apiPath } from '~~/lib/paths.mjs'
const api = useApi()
const catalog = useCatalog()
// Groupe dans lequel une entrée est en cours d'ajout (null si aucun).
const addingGroupId = ref(null)
// Libellé de la nouvelle entrée.
const entryLabel = ref('')
const { busy, error, run } = useAction()
const { askConfirm } = useConfirm()
// Entrée en cours de renommage (null si aucune).
const editingId = ref(null)
// Nouveau libellé de l'entrée renommée.
const editedLabel = ref('')
/**
 * Passe une entrée en renommage.
 *
 * @param {{ id: number, label: string }} item - Entrée à renommer.
 * @returns {void} Rien.
 */
function edit(item) {
  editingId.value = item.id
  editedLabel.value = item.label
  error.value = ''
}
/**
 * Enregistre le libellé de l'entrée renommée, puis recharge le thésaurus.
 *
 * @returns {Promise<void>} Rien ; les erreurs vont dans `error`.
 */
async function save() {
  await run(async () => {
    await api(apiPath('thesaurus', editingId.value), {
      method: 'PUT',
      body: { label: editedLabel.value }
    })
    editingId.value = null
    await load()
  })
}
/**
 * Recharge le thésaurus depuis l'API.
 *
 * @returns {Promise<void>} Rien ; les erreurs vont dans `error`.
 */
async function load() {
  try {
    await catalog.load({ force: true })
  } catch (e) {
    error.value = e.message
  }
}
/**
 * Ouvre la saisie d'une nouvelle entrée dans un groupe.
 *
 * @param {{ id: number, code: string }} group - Groupe concerné.
 * @returns {void} Rien.
 */
function addEntry(group) {
  addingGroupId.value = group.id
  entryLabel.value = ''
  error.value = ''
}
/**
 * Crée la nouvelle entrée dans un groupe, puis recharge le thésaurus.
 *
 * @param {{ id: number, code: string }} group - Groupe concerné.
 * @returns {Promise<void>} Rien.
 */
async function createEntry(group) {
  await run(async () => {
    await api('/thesaurus', {
      method: 'POST',
      body: { label: entryLabel.value, reference: group.code }
    })
    addingGroupId.value = null
    entryLabel.value = ''
    await load()
  })
}
/**
 * Supprime une entrée après confirmation (les mots-clés encore utilisés sont conservés).
 *
 * @param {{ id: number, label: string }} item - Entrée à supprimer.
 * @returns {Promise<void>} Rien.
 */
async function remove(item) {
  if (
    !(await askConfirm(
      `Supprimer « ${item.label} » ? Les mots-clés encore utilisés seront conservés.`
    ))
  )
    return
  await run(async () => {
    await api(apiPath('thesaurus', item.id), { method: 'DELETE' })
    await load()
  })
}
/**
 * Déplace une entrée dans l'ordre de son groupe.
 *
 * @param {{ id: number }} item - Entrée à déplacer.
 * @param {string} direction - Sens du déplacement, tel qu'attendu par l'API.
 * @returns {Promise<void>} Rien.
 */
async function move(item, direction) {
  await run(async () => {
    await api(apiPath('thesaurus', item.id, 'move'), {
      method: 'PUT',
      body: { direction }
    })
    await load()
  })
}
// Chargement initial du thésaurus.
onMounted(load)
</script>
<template>
  <div>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <section v-for="group in catalog.family('')" :key="group.id" class="card">
      <div class="toolbar">
        <div class="row-actions">
          <PButton
            class="bare-icon"
            title="Monter : définit l’ordre d’affichage dans les formulaires et les listes"
            :aria-label="`Monter ${group.label}`"
            :disabled="
              busy ||
              catalog.family('').findIndex((s) => s.id === group.id) === 0
            "
            @click="move(group, 'up')"
            ><ActionIcon name="up"
          /></PButton>
          <PButton
            class="bare-icon"
            title="Descendre : définit l’ordre d’affichage dans les formulaires et les listes"
            :aria-label="`Descendre ${group.label}`"
            :disabled="
              busy ||
              catalog.family('').findIndex((s) => s.id === group.id) ===
                catalog.family('').length - 1
            "
            @click="move(group, 'down')"
            ><ActionIcon name="down"
          /></PButton>
          <PButton
            class="bare-icon"
            title="Ajouter une entrée"
            :aria-label="`Ajouter une entrée dans ${group.label}`"
            :aria-expanded="addingGroupId === group.id"
            :disabled="busy"
            @click="addEntry(group)"
            ><ActionIcon name="add"
          /></PButton>
          <PButton
            class="bare-icon"
            title="Modifier la catégorie"
            :aria-label="`Modifier la catégorie ${group.label}`"
            :disabled="busy"
            @click="edit(group)"
            ><ActionIcon name="edit"
          /></PButton>
          <PButton
            class="bare-icon danger"
            title="Supprimer la catégorie"
            :aria-label="`Supprimer la catégorie ${group.label}`"
            :disabled="busy"
            @click="remove(group)"
            ><ActionIcon name="delete"
          /></PButton>
        </div>
        <h2>{{ group.label }}</h2>
      </div>
      <form
        v-if="editingId === group.id"
        class="edit-entry inline-form"
        @submit.prevent="save"
      >
        <label
          >Libellé de la catégorie
          <input
            v-model="editedLabel"
            required
            maxlength="80"
            :disabled="busy"
          />
        </label>
        <PButton
          type="submit"
          class="bare-icon"
          title="Enregistrer"
          aria-label="Enregistrer"
          :disabled="busy"
          ><ActionIcon name="check"
        /></PButton>
        <PButton
          type="button"
          class="bare-icon"
          title="Annuler"
          aria-label="Annuler"
          :disabled="busy"
          @click="editingId = null"
          ><ActionIcon name="close"
        /></PButton>
      </form>
      <form
        v-if="addingGroupId === group.id"
        class="edit-entry"
        @submit.prevent="createEntry(group)"
      >
        <h3>Ajouter une entrée dans {{ group.label }}</h3>
        <div class="inline-form">
          <label
            >Libellé *<input
              v-model="entryLabel"
              required
              maxlength="80"
              :disabled="busy"
          /></label>
          <PButton
            type="submit"
            class="bare-icon"
            title="Ajouter"
            aria-label="Ajouter"
            :disabled="busy"
            ><ActionIcon name="check"
          /></PButton>
          <PButton
            type="button"
            class="bare-icon"
            title="Annuler"
            aria-label="Annuler"
            :disabled="busy"
            @click="addingGroupId = null"
            ><ActionIcon name="close"
          /></PButton>
        </div>
      </form>
      <ul class="thesaurus-entries">
        <li v-for="item in catalog.family(group.code)" :key="item.id">
          <form
            v-if="editingId === item.id"
            class="edit-entry inline-form"
            @submit.prevent="save"
          >
            <label
              >Libellé de l’entrée
              <input
                v-model="editedLabel"
                required
                maxlength="80"
                :disabled="busy"
              />
            </label>
            <PButton
              type="submit"
              class="bare-icon"
              title="Enregistrer"
              aria-label="Enregistrer"
              :disabled="busy"
              ><ActionIcon name="check"
            /></PButton>
            <PButton
              type="button"
              class="bare-icon"
              title="Annuler"
              aria-label="Annuler"
              :disabled="busy"
              @click="editingId = null"
              ><ActionIcon name="close"
            /></PButton>
          </form>
          <template v-else>
            <span class="row-actions">
              <PButton
                class="bare-icon"
                title="Monter : définit l’ordre d’affichage dans les formulaires et les listes"
                :aria-label="`Monter ${item.label}`"
                :disabled="
                  busy ||
                  catalog
                    .family(group.code)
                    .findIndex((s) => s.id === item.id) === 0
                "
                @click="move(item, 'up')"
                ><ActionIcon name="up"
              /></PButton>
              <PButton
                class="bare-icon"
                title="Descendre : définit l’ordre d’affichage dans les formulaires et les listes"
                :aria-label="`Descendre ${item.label}`"
                :disabled="
                  busy ||
                  catalog
                    .family(group.code)
                    .findIndex((s) => s.id === item.id) ===
                    catalog.family(group.code).length - 1
                "
                @click="move(item, 'down')"
                ><ActionIcon name="down"
              /></PButton>
              <PictoDialog :item="item" />
              <PButton
                class="bare-icon"
                title="Modifier le libellé"
                :aria-label="`Modifier ${item.label}`"
                :disabled="busy"
                @click="edit(item)"
                ><ActionIcon name="edit"
              /></PButton>
              <PButton
                class="bare-icon danger"
                title="Supprimer"
                :aria-label="`Supprimer ${item.label}`"
                :disabled="busy"
                @click="remove(item)"
                ><ActionIcon name="delete"
              /></PButton>
            </span>
            <span class="entry-label"
              ><PictoIcon :id="item.id" :size="24" /> {{ item.label }}</span
            >
          </template>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.toolbar {
  align-items: center;
  gap: 16px;
}

.toolbar h2 {
  margin: 0;
}

.edit-entry {
  margin-block: 8px;
}

.inline-form {
  display: flex;
  flex: 1;
  min-width: 0;
  flex-wrap: nowrap;
  align-items: flex-end;
  gap: 8px;
}

.inline-form label {
  flex: 1 1 0;
  max-width: 54ch;
  min-width: 0;
  margin: 0;
}

.inline-form button {
  flex: none;
  margin-bottom: 7px;
}

.row-actions {
  display: inline-flex;
  gap: 4px;
}

.thesaurus-entries {
  list-style: none;
  margin: 8px 0 0;
  padding: 0;
}

.thesaurus-entries li {
  display: flex;
  align-items: center;
  gap: 16px;
  padding-block: 2px;
  border-bottom: 1px solid var(--c-line);
}

.entry-label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
}
</style>
