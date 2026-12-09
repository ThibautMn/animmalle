<script setup>
/**
 * Définition d'un nouveau mot de passe à l'aide du jeton reçu par mail ; accessible sans session.
 */
const api = useApi()
const route = useRoute()
// Jeton reçu par mail, placé dans le fragment de l'adresse.
const token = computed(() => route.hash.slice(1))
// Nouveau mot de passe saisi.
const password = ref('')
// Confirmation du mot de passe.
const confirmation = ref('')
const { busy, error, run } = useAction()
// Vrai quand le mot de passe a été changé.
const done = ref(false)
/**
 * Vérifie la confirmation puis envoie le nouveau mot de passe avec le jeton.
 *
 * @returns {Promise<void>} Rien ; les erreurs vont dans `error`.
 */
async function submit() {
  error.value = ''
  if (password.value !== confirmation.value) {
    error.value = 'Les deux mots de passe sont différents.'
    return
  }
  await run(async () => {
    await api('/auth/password/reset', {
      method: 'POST',
      body: { token: token.value, password: password.value }
    })
    done.value = true
    password.value = confirmation.value = ''
  })
}
/**
 * Revient à la page de connexion par un chargement complet : la session ouverte avec l'ancien mot de passe n'est plus valable.
 *
 * @returns {void} Rien.
 */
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
