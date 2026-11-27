<script setup>
// Champs d'un compte extérieur, avec contrôle de l'adresse pendant la saisie.
import { ROLES, isEmail } from '../../lib/accounts.mjs'
const props = defineProps({
  // Compte modifié ; absent à la création.
  accountId: { type: Number, default: null },
  // Un administrateur ne change pas ses propres droits.
  lockRole: Boolean,
})
const draft = defineModel({ type: Object, required: true })
const valid = defineModel('valid', { type: Boolean, default: false })
const api = useApi()
const problem = ref('')
const checking = ref(false)
let timer = null
let latest = 0
watch(
  () => draft.value.email,
  (email) => {
    clearTimeout(timer)
    const request = ++latest
    valid.value = false
    problem.value = ''
    checking.value = false
    if (!email.trim()) return
    if (!isEmail(email)) {
      // Pas de message pendant la frappe d'une adresse encore incomplète.
      timer = setTimeout(() => (problem.value = 'Adresse mail invalide.'), 800)
      return
    }
    checking.value = true
    timer = setTimeout(async () => {
      try {
        const result = await api('/accounts/check-email', {
          query: {
            email: email.trim(),
            ...(props.accountId ? { id: props.accountId } : {}),
          },
        })
        if (request !== latest) return
        valid.value = result.available
        problem.value = result.message
      } catch (e) {
        if (request === latest) problem.value = e.message
      } finally {
        if (request === latest) checking.value = false
      }
    }, 350)
  },
  { immediate: true },
)
onBeforeUnmount(() => {
  clearTimeout(timer)
  latest++
})
</script>
<template>
  <label
    >Prénom et nom<input
      v-model="draft.nom"
      maxlength="100"
      autocomplete="off"
      required /></label
  ><label
    >Adresse mail (identifiant de connexion)<input
      v-model="draft.email"
      type="email"
      maxlength="254"
      autocomplete="off"
      required
      :class="{ 'field-invalid': problem }"
      :aria-invalid="problem ? 'true' : 'false'"
      aria-describedby="account-email-status"
  /></label>
  <p id="account-email-status" role="status" class="field-status">
    <span v-if="problem" class="field-problem">{{ problem }}</span>
    <span v-else-if="checking" class="muted">Vérification de l’adresse…</span>
  </p>
  <label
    >Droits<select v-model="draft.role" :disabled="lockRole">
      <option v-for="[value, label] in ROLES" :key="value" :value="value">
        {{ label }}
      </option>
    </select></label
  >
</template>
