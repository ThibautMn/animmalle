<script setup>
/**
 * Demande d'un lien de réinitialisation du mot de passe, envoyé par mail ; accessible sans session.
 */
const api = useApi()
// Adresse saisie.
const email = ref('')
const { busy, error, run } = useAction()
// Réponse de l'API une fois la demande envoyée.
const sent = ref(null)
/**
 * Envoie la demande de lien de réinitialisation.
 *
 * @returns {Promise<void>} Rien ; les erreurs vont dans `error`.
 */
async function submit() {
  await run(async () => {
    sent.value = await api('/auth/password/forgot', {
      method: 'POST',
      body: { email: email.value.trim() }
    })
  })
}
</script>
<template>
  <section class="login card">
    <h1>Mot de passe oublié</h1>
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <template v-if="sent">
      <p v-if="sent.mail_enabled" role="status">
        Si un compte extérieur correspond à cette adresse, un message contenant
        un lien vient de lui être envoyé. Pensez à vérifier les indésirables.
      </p>
      <p v-else role="alert" class="error">
        L’envoi de messages n’est pas disponible. Contactez Éléonore Solier.
      </p>
    </template>
    <form v-else @submit.prevent="submit">
      <label
        >Adresse mail<input
          v-model="email"
          type="email"
          autocomplete="email"
          maxlength="254"
          required /></label
      ><PButton type="submit" label="Recevoir un lien" :disabled="busy" />
    </form>
    <p class="muted">
      Agents du PNC : votre mot de passe est celui de votre compte
      professionnel, il ne se modifie pas ici.
    </p>
    <p><NuxtLink to="/">Retour à la connexion</NuxtLink></p>
  </section>
</template>
