<script setup>
const api = useApi()
const route = useRoute()
// Jeton reçu par mail, placé dans le fragment de l'adresse.
const token = computed(() => route.hash.slice(1))
const password = ref('')
const confirmation = ref('')
const busy = ref(false)
const error = ref('')
const done = ref(false)
async function submit() {
  error.value = ''
  if (password.value !== confirmation.value) {
    error.value = 'Les deux mots de passe sont différents.'
    return
  }
  busy.value = true
  try {
    await api('/auth/password/reset', {
      method: 'POST',
      body: { token: token.value, password: password.value },
    })
    done.value = true
    password.value = confirmation.value = ''
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
// La session ouverte avec l'ancien mot de passe n'est plus valable : repartir d'une page neuve.
const goToLogin = () => window.location.assign('/')
</script>
<template>
  <section class="login card">
    <h1>Choisir un mot de passe</h1>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <template v-if="done">
      <p role="status">Votre mot de passe est enregistré.</p>
      <PButton type="button" label="Se connecter" @click="goToLogin" />
    </template>
    <p v-else-if="!token" role="alert" class="error">
      Lien incomplet : ouvrez le lien reçu par mail.
    </p>
    <form v-else @submit.prevent="submit">
      <label
        >Nouveau mot de passe (10 caractères minimum)<input
          v-model="password"
          type="password"
          autocomplete="new-password"
          minlength="10"
          maxlength="128"
          required /></label
      ><label
        >Confirmer le mot de passe<input
          v-model="confirmation"
          type="password"
          autocomplete="new-password"
          minlength="10"
          maxlength="128"
          required /></label
      ><PButton type="submit" label="Enregistrer" :disabled="busy" />
    </form>
    <p v-if="!done">
      <NuxtLink to="/mot-de-passe-oublie">Demander un nouveau lien</NuxtLink>
    </p>
  </section>
</template>
