<script setup>
import { apiPath } from '~~/lib/paths.mjs'
import { ROLES, roleLabel, mailNotice } from '~~/lib/accounts.mjs'
const api = useApi()
const route = useRoute()
const items = ref([])
const mailEnabled = ref(true)
const { busy, error, run } = useAction()
const notice = ref(null)
const creating = computed(() => route.query.nouveau === '1')
const listLink = { path: '/administration', query: { onglet: 'utilisateurs' } }
const emptyAccount = () => ({ nom: '', email: '', role: 'visiteur' })

async function load() {
  try {
    const result = await api('/accounts')
    items.value = result.items
    mailEnabled.value = result.mail_enabled
  } catch (e) {
    error.value = e.message
  }
}
// Exécute une écriture puis relit la liste ; renvoie false en cas d'échec.
async function write(action) {
  notice.value = null
  const done = await run(async () => {
    try {
      await action()
      return true
    } finally {
      await load()
    }
  })
  return Boolean(done)
}

const created = ref(emptyAccount())
const createdValid = ref(false)
watch(creating, (open) => {
  if (!open) return
  created.value = emptyAccount()
  error.value = ''
  notice.value = null
})
async function create() {
  if (!createdValid.value) return
  let message = null
  const done = await write(async () => {
    const result = await api('/accounts', {
      method: 'POST',
      body: created.value
    })
    message = mailNotice(result.mail, result.email)
  })
  if (!done) return
  await navigateTo(listLink)
  notice.value = message
}

const dialog = ref(null)
const edited = ref(null)
const draft = ref(emptyAccount())
const draftValid = ref(false)
const { error: dialogError, run: runDialog } = useAction({ busy })
const dialogNotice = ref(null)
async function openEdit(item) {
  edited.value = item
  draft.value = { nom: item.nom, email: item.email, role: item.role }
  dialogError.value = ''
  dialogNotice.value = null
  await nextTick()
  dialog.value.showModal()
}
function closeEdit() {
  dialog.value?.close()
  edited.value = null
}
async function save() {
  if (!draftValid.value) return
  await runDialog(async () => {
    await api(apiPath('accounts', edited.value.id), {
      method: 'PUT',
      body: draft.value
    })
    closeEdit()
    await load()
  })
}
async function resetPassword() {
  dialogNotice.value = null
  await runDialog(async () => {
    const result = await api(
      apiPath('accounts', edited.value.id, 'password-reset'),
      {
        method: 'POST'
      }
    )
    // Envoi à l'adresse enregistrée, pas à une saisie non validée.
    dialogNotice.value = mailNotice(result.mail, edited.value.email)
  })
}
const { askConfirm } = useConfirm()
async function remove(item) {
  if (!(await askConfirm(`Supprimer le compte de ${item.nom} ?`))) return
  await write(() => api(apiPath('accounts', item.id), { method: 'DELETE' }))
}
const changeRole = (item, role) =>
  write(() =>
    api(apiPath('accounts', item.id, 'role'), { method: 'PUT', body: { role } })
  )
onMounted(load)
</script>
<template>
  <div>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p
      v-if="notice"
      :role="notice.ok ? 'status' : 'alert'"
      :class="notice.ok ? 'success' : 'error'"
    >
      {{ notice.text }}
    </p>
    <p v-if="!mailEnabled" role="alert" class="error">
      L’envoi de mails est désactivé (section « mail » de la configuration) :
      les comptes extérieurs ne peuvent pas recevoir leur mot de passe.
    </p>

    <form v-if="creating" class="card account-form" @submit.prevent="create">
      <h2>Ajouter un compte</h2>
      <AccountFields v-model="created" v-model:valid="createdValid" />
      <p class="muted">
        Organisme : Extérieur. Un mail sera envoyé à cette adresse pour choisir
        le mot de passe.
      </p>
      <div class="actions">
        <PButton
          type="submit"
          label="Valider"
          :disabled="busy || !createdValid || !created.nom.trim()"
        />
        <NuxtLink class="button secondary" :to="listLink">Annuler</NuxtLink>
      </div>
    </form>

    <template v-else>
      <div class="actions account-toolbar">
        <NuxtLink
          class="button"
          :to="{
            path: '/administration',
            query: { onglet: 'utilisateurs', nouveau: '1' }
          }"
          >Ajouter un compte</NuxtLink
        >
      </div>
      <div class="table-wrap">
        <table class="account-table">
          <thead>
            <tr>
              <th><span class="visually-hidden">Actions</span></th>
              <th>Identifiant</th>
              <th>Nom</th>
              <th>Adresse mail</th>
              <th>Droits</th>
              <th>Organisme</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in items" :key="item.id">
              <td class="account-actions">
                <template v-if="item.externe">
                  <PButton
                    type="button"
                    class="icon-button"
                    :aria-label="`Modifier le compte de ${item.nom}`"
                    title="Modifier"
                    :disabled="busy"
                    @click="openEdit(item)"
                    ><ActionIcon name="edit"
                  /></PButton>
                  <PButton
                    v-if="!item.soi"
                    type="button"
                    class="danger icon-button"
                    :aria-label="`Supprimer le compte de ${item.nom}`"
                    title="Supprimer"
                    :disabled="busy"
                    @click="remove(item)"
                    ><ActionIcon name="delete"
                  /></PButton>
                </template>
              </td>
              <td>{{ item.identifiant }}</td>
              <td>
                {{ item.nom }}
                <small v-if="!item.actif" class="muted"
                  >(mot de passe non défini)</small
                >
              </td>
              <td>{{ item.email || '—' }}</td>
              <td>
                <span v-if="item.externe">{{ roleLabel(item.role) }}</span>
                <template v-else>
                  <select
                    :value="item.role"
                    :aria-label="`Droits de ${item.nom}`"
                    :disabled="busy || item.soi || item.role_impose"
                    @change="changeRole(item, $event.target.value)"
                  >
                    <option
                      v-for="[value, label] in ROLES"
                      :key="value"
                      :value="value"
                    >
                      {{ label }}
                    </option>
                  </select>
                  <small v-if="item.role_impose" class="muted"
                    >Donné par un groupe LDAP</small
                  >
                </template>
              </td>
              <td>{{ item.organisme }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="muted">
        Les agents du PNC apparaissent après leur première connexion, avec les
        droits d’animateur.
      </p>
    </template>

    <dialog
      ref="dialog"
      class="account-dialog"
      aria-labelledby="account-dialog-title"
      @cancel.prevent="closeEdit"
    >
      <form v-if="edited" @submit.prevent="save">
        <h2 id="account-dialog-title">Modifier le compte</h2>
        <p v-if="dialogError" role="alert" class="error">{{ dialogError }}</p>
        <AccountFields
          :key="edited.id"
          v-model="draft"
          v-model:valid="draftValid"
          :account-id="edited.id"
          :lock-role="edited.soi"
        />
        <p class="muted">Organisme : Extérieur</p>
        <fieldset>
          <legend>Mot de passe</legend>
          <PButton
            type="button"
            class="secondary"
            label="Réinitialiser le mot de passe"
            :disabled="busy"
            @click="resetPassword"
          />
          <p
            v-if="dialogNotice"
            :role="dialogNotice.ok ? 'status' : 'alert'"
            :class="dialogNotice.ok ? 'success' : 'error'"
          >
            {{ dialogNotice.text }}
          </p>
        </fieldset>
        <div class="actions">
          <PButton
            type="submit"
            label="Valider"
            :disabled="busy || !draftValid || !draft.nom.trim()"
          />
          <PButton
            type="button"
            class="secondary"
            label="Annuler"
            @click="closeEdit"
          />
        </div>
      </form>
    </dialog>
  </div>
</template>
