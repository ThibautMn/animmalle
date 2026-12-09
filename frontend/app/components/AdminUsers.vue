<script setup>
/**
 * Administration des comptes : liste, création, modification (nom, adresse, rôle), envoi d'un lien de mot de passe et suppression.
 */
import { apiPath } from '~~/lib/paths.mjs'
import { ROLES, roleLabel, mailNotice } from '~~/lib/accounts.mjs'
const api = useApi()
const route = useRoute()
// Comptes existants.
const items = ref([])
// Vrai si le serveur peut envoyer des mails.
const mailEnabled = ref(true)
const { busy, error, run } = useAction()
// Message de résultat affiché sous la liste.
const notice = ref(null)
// Vrai si le formulaire de création est ouvert (`?nouveau=1`).
const creating = computed(() => route.query.nouveau === '1')
// Adresse de l'onglet des utilisateurs.
const listLink = { path: '/administration', query: { onglet: 'utilisateurs' } }
/**
 * Crée un compte vide pour les formulaires.
 *
 * @returns {{ nom: string, email: string, role: string }} Compte sans nom ni adresse, rôle visiteur.
 */
const emptyAccount = () => ({ nom: '', email: '', role: 'visiteur' })

/**
 * Charge la liste des comptes.
 *
 * @returns {Promise<void>} Rien ; les erreurs vont dans `error`.
 */
async function load() {
  try {
    const result = await api('/accounts')
    items.value = result.items
    mailEnabled.value = result.mail_enabled
  } catch (e) {
    error.value = e.message
  }
}
/**
 * Exécute une écriture puis relit la liste.
 *
 * @param {() => Promise} action - Appel d'écriture à exécuter.
 * @returns {Promise<boolean>} Faux en cas d'échec.
 */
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

// Brouillon du compte à créer.
const created = ref(emptyAccount())
// Vrai si l'adresse du compte à créer convient.
const createdValid = ref(false)
// À l'ouverture du formulaire de création : repart d'un compte vide.
watch(creating, (open) => {
  if (!open) return
  created.value = emptyAccount()
  error.value = ''
  notice.value = null
})
/**
 * Crée le compte, revient à la liste et affiche le résultat de l'envoi du mail.
 *
 * @returns {Promise<void>} Rien.
 */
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

// Fenêtre modale de modification.
const dialog = ref(null)
// Compte en cours de modification.
const edited = ref(null)
// Brouillon du compte modifié.
const draft = ref(emptyAccount())
// Vrai si l'adresse du compte modifié convient.
const draftValid = ref(false)
// Occupation partagée ; erreur propre à la fenêtre.
const { error: dialogError, run: runDialog } = useAction({ busy })
// Message de résultat affiché dans la fenêtre.
const dialogNotice = ref(null)
/**
 * Ouvre la fenêtre de modification d'un compte.
 *
 * @param {object} item - Compte à modifier.
 * @returns {Promise<void>} Rien.
 */
async function openEdit(item) {
  edited.value = item
  draft.value = { nom: item.nom, email: item.email, role: item.role }
  dialogError.value = ''
  dialogNotice.value = null
  await nextTick()
  dialog.value.showModal()
}
/**
 * Ferme la fenêtre de modification.
 *
 * @returns {void} Rien.
 */
function closeEdit() {
  dialog.value?.close()
  edited.value = null
}
/**
 * Enregistre le compte modifié, ferme la fenêtre et recharge la liste.
 *
 * @returns {Promise<void>} Rien.
 */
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
/**
 * Envoie un lien de réinitialisation du mot de passe au compte modifié.
 *
 * @returns {Promise<void>} Rien ; le résultat est affiché dans la fenêtre.
 */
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
/**
 * Supprime un compte après confirmation.
 *
 * @param {object} item - Compte à supprimer.
 * @returns {Promise<void>} Rien.
 */
async function remove(item) {
  if (!(await askConfirm(`Supprimer le compte de ${item.nom} ?`))) return
  await write(() => api(apiPath('accounts', item.id), { method: 'DELETE' }))
}
/**
 * Change le rôle d'un compte.
 *
 * @param {object} item - Compte concerné.
 * @param {string} role - Nouveau rôle.
 * @returns {Promise<boolean>} Faux en cas d'échec.
 */
const changeRole = (item, role) =>
  write(() =>
    api(apiPath('accounts', item.id, 'role'), { method: 'PUT', body: { role } })
  )
// Chargement initial de la liste.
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
