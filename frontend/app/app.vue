<script setup>
/**
 * Racine de l'application : en-tête, menu, recherche générale, connexion (mot de passe ou OpenID Connect, PKCE) et déconnexion, puis affichage de la page.
 */
import { useSessionStore } from '~/stores/session'
import { firstName, initials } from '~~/lib/user.mjs'
import { checkAuthorizationUrl, safeReturnPath } from '~~/lib/oidc.mjs'
// Session de l'utilisateur (droits, jeton CSRF).
const session = useSessionStore()
const api = useApi()
const route = useRoute()
const { busy, error, run } = useAction({ busy: ref(true) })
// Identifiant saisi dans le formulaire de connexion.
const login = ref('')
// Mot de passe saisi.
const password = ref('')
// Routeur. `route` n'est mis à jour que par une page affichée : les deux contrôles qui décident de l'afficher lisent donc l'adresse courante du routeur.
const router = useRouter()
const current = router.currentRoute
const isPublic = computed(() => current.value.path.startsWith('/mot-de-passe'))
const externalForm = ref(false)
// Vrai si la page de création est demandée par un visiteur (sans droit d'écriture).
const forbidden = computed(
  () => current.value.params.id === 'nouveau' && !session.canWrite
)
/**
 * Connecte l'utilisateur par identifiant et mot de passe.
 *
 * @returns {Promise<void>} Rien ; la session est mise à jour, les erreurs vont dans `error`.
 */
async function connect() {
  await run(async () => {
    if (!session.csrf_token) session.apply(await api('/auth/session'))
    session.apply(
      await api('/auth/login', {
        method: 'POST',
        body: { login: login.value, password: password.value }
      })
    )
    password.value = ''
    remember(TRIED, null)
  })
}
// Configuration OpenID Connect annoncée par le backend.
const oidc = ref({
  enabled: false,
  provider: '',
  only: false,
  authorization_origin: null,
  allow_http: false
})
// Clé du sessionStorage où l'on garde l'état du flux OpenID Connect (state, verifier, retour).
const KEY = 'animmalle:oidc'
/**
 * Encode des octets en base64 « url-safe » (sans remplissage).
 *
 * @param {Uint8Array} bytes - Octets à encoder.
 * @returns {string} Texte encodé.
 */
const base64url = (bytes) =>
  btoa(String.fromCharCode(...bytes))
    .replace(/\+/g, '-')
    .replace(/\//g, '_')
    .replace(/=+$/, '')
// Clé du sessionStorage qui note qu'une connexion silencieuse a été tentée dans cet onglet.
// PKCE : le fournisseur ne reçoit que l'empreinte du code_verifier, conservé dans l'onglet.
const TRIED = 'animmalle:oidc_tried'
/**
 * Écrit ou supprime une valeur du sessionStorage, sans échec si le stockage est indisponible.
 *
 * @param {string} key - Clé.
 * @param {string | null} value - Valeur ; null pour supprimer.
 * @returns {void} Rien.
 */
const remember = (key, value) => {
  try {
    if (value === null) sessionStorage.removeItem(key)
    else sessionStorage.setItem(key, value)
  } catch {
    // sans stockage, la connexion silencieuse n'est pas tentée
  }
}
/**
 * Tente une connexion sans interaction d'un visiteur déjà connecté chez le fournisseur : une seule tentative par onglet entre deux connexions, donc jamais de boucle de redirections.
 *
 * @returns {Promise<boolean>} Vrai si la redirection vers le fournisseur est lancée.
 */
async function trySilentOidc() {
  try {
    if (sessionStorage.getItem(TRIED)) return false
    remember(TRIED, '1')
    if (sessionStorage.getItem(TRIED) !== '1') return false
  } catch {
    return false
  }
  return connectOidc(true)
}
/**
 * Lance la connexion OpenID Connect : prépare le state et le code PKCE, contrôle l'adresse d'autorisation, puis redirige vers le fournisseur.
 *
 * @param {boolean} silent - Vrai pour une tentative silencieuse (aucune erreur affichée).
 * @returns {Promise<boolean>} Vrai si la redirection est lancée.
 */
async function connectOidc(silent = false) {
  error.value = ''
  try {
    const state = base64url(crypto.getRandomValues(new Uint8Array(16)))
    const verifier = base64url(crypto.getRandomValues(new Uint8Array(32)))
    const digest = await crypto.subtle.digest(
      'SHA-256',
      new TextEncoder().encode(verifier)
    )
    const { url: authorizationUrl } = await api('/auth/oidc/authorize', {
      query: {
        state,
        code_challenge: base64url(new Uint8Array(digest)),
        ...(silent ? { silent: 1 } : {})
      }
    })
    // avant tout stockage ou navigation : schéma et origine contrôlés
    const url = checkAuthorizationUrl(authorizationUrl, oidc.value)
    sessionStorage.setItem(
      KEY,
      JSON.stringify({ state, verifier, back: current.value.fullPath, silent })
    )
    window.location.assign(url)
    return true
  } catch (e) {
    if (!silent) error.value = e.message
    return false
  }
}
/**
 * Termine la connexion au retour du fournisseur sur `/oidc?code=…&state=…` (ou `?error=…`) : contrôle l'état, échange le code contre une session et revient à la page d'origine.
 *
 * @returns {Promise<void>} Rien ; en cas d'échec, un message est affiché et l'accueil s'ouvre.
 */
async function finishOidc() {
  let saved = null
  try {
    saved = JSON.parse(sessionStorage.getItem(KEY))
    sessionStorage.removeItem(KEY)
  } catch {
    saved = null
  }
  // le code et l'état quittent l'adresse (historique, Referer) avant tout échange
  const { code, state } = route.query
  window.history.replaceState(window.history.state, '', '/oidc')
  // connexion silencieuse sans succès (pas connecté chez le fournisseur) : page de connexion, sans erreur
  if (saved?.silent && saved.state === state && typeof code !== 'string') {
    return navigateTo('/', { replace: true })
  }
  if (!saved || saved.state !== state || typeof code !== 'string') {
    error.value = 'La connexion a été refusée ou a expiré. Réessayez.'
    return navigateTo('/', { replace: true })
  }
  try {
    if (!session.csrf_token) session.apply(await api('/auth/session'))
    const data = await api('/auth/oidc/callback', {
      method: 'POST',
      body: { code, code_verifier: saved.verifier }
    })
    await navigateTo(safeReturnPath(saved.back), { replace: true })
    remember(TRIED, null) // une future perte de session pourra être rattrapée
    session.apply(data)
  } catch {
    remember(KEY, null)
    error.value = 'La connexion a échoué. Réessayez.'
    await navigateTo('/', { replace: true })
  }
}
/**
 * Déconnecte l'utilisateur et recharge la configuration OpenID Connect.
 *
 * @returns {Promise<void>} Rien.
 */
async function logout() {
  error.value = ''
  try {
    await api('/auth/logout', { method: 'POST' })
    remember(TRIED, '1') // déconnexion voulue : pas de reconnexion silencieuse dans cet onglet
    session.clear()
    // arrivé connecté, la config OpenID n'a pas encore été chargée : sans elle, pas de bouton
    oidc.value = await api('/auth/oidc/config').catch(() => oidc.value)
    await navigateTo('/')
  } catch (e) {
    error.value = e.message
  }
}
// Menu principal replié derrière un bouton sur téléphone ; refermé à chaque navigation.
const menuOpen = ref(false)
// Referme le menu à chaque changement d'adresse.
watch(
  () => current.value.fullPath,
  () => (menuOpen.value = false)
)
// Recherche générale : la saisie reste affichée sur la page des résultats.
const searchText = ref('')
// Recopie la recherche de l'adresse dans le champ de l'en-tête.
watch(
  () => [route.path, route.query.q],
  ([path, q]) => {
    if (path === '/search') searchText.value = typeof q === 'string' ? q : ''
  },
  { immediate: true }
)
/**
 * Ouvre la page des résultats pour la recherche saisie (rien si elle est vide).
 *
 * @returns {Promise<void>} Rien.
 */
async function submitSearch() {
  const q = searchText.value.trim()
  if (q) await navigateTo({ path: '/search', query: { q } })
}
// En-tête du site, dont la hauteur est publiée dans `--site-h`.
const siteHeader = ref(null)
useCssSizeVar(siteHeader, '--site-h')
// Au démarrage : termine la connexion OpenID au retour du fournisseur, sinon charge la session ; sans session, charge la configuration OpenID et tente la connexion silencieuse.
onMounted(async () => {
  await run(async () => {
    const returning = route.path === '/oidc'
    if (returning) await finishOidc()
    else session.apply(await api('/auth/session'))
    if (!session.user) {
      oidc.value = await api('/auth/oidc/config').catch(() => oidc.value)
      // le navigateur part chez le fournisseur : on garde l'écran de chargement
      if (
        oidc.value.enabled &&
        !returning &&
        !isPublic.value &&
        (await trySilentOidc())
      )
        return
    }
  })
})
</script>
<template>
  <a class="skip" href="#content">Aller au contenu</a>
  <header ref="siteHeader">
    <NuxtLink class="brand" to="/"
      ><span
        >Anim’Malle <small>Parc national des Cévennes</small></span
      ></NuxtLink
    >
    <nav
      v-if="session.user"
      id="main-menu"
      :class="['topnav', menuOpen && 'open']"
      aria-label="Navigation principale"
      @click="menuOpen = false"
      @keydown.esc="menuOpen = false"
    >
      <NuxtLink to="/">Accueil</NuxtLink>
      <NuxtLink to="/animations">Pédathèque</NuxtLink>
      <NuxtLink to="/materials">Médiathèque</NuxtLink>
      <NuxtLink to="/outils">Outils facilitateurs</NuxtLink>
      <NuxtLink to="/stats">Statistiques</NuxtLink>
    </nav>
    <form
      v-if="session.user"
      class="site-search"
      role="search"
      @submit.prevent="submitSearch"
    >
      <input
        v-model="searchText"
        type="search"
        maxlength="200"
        placeholder="Rechercher partout…"
        aria-label="Recherche générale : pédathèque, outils facilitateurs et médiathèque"
      />
      <button type="submit" aria-label="Lancer la recherche">
        <i class="pi pi-search" aria-hidden="true" />
      </button>
    </form>
    <div v-if="session.user" class="userbox">
      <span class="avatar" aria-hidden="true">{{
        initials(session.user.name)
      }}</span>
      <span class="name">{{ firstName(session.user.name) }}</span>
      <PButton
        class="linkbtn logout"
        aria-label="Se déconnecter"
        title="Se déconnecter"
        @click="logout"
        ><i class="pi pi-sign-out" aria-hidden="true" /><span
          >Se déconnecter</span
        ></PButton
      >
      <NuxtLink
        v-if="session.is_admin || session.can_edit_thesaurus"
        class="admin-link"
        to="/administration"
        aria-label="Administration"
        ><i class="pi pi-cog" aria-hidden="true" /><span
          >Administration</span
        ></NuxtLink
      >
    </div>
    <button
      v-if="session.user"
      type="button"
      class="menu-toggle"
      aria-controls="main-menu"
      :aria-expanded="menuOpen"
      aria-label="Menu principal"
      @click="menuOpen = !menuOpen"
      @keydown.esc="menuOpen = false"
    >
      <i
        :class="['pi', menuOpen ? 'pi-times' : 'pi-bars']"
        aria-hidden="true"
      />
    </button>
  </header>
  <main id="content">
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-if="busy" role="status">Chargement de la session…</p>
    <NuxtPage v-else-if="isPublic" :key="route.path" />
    <section v-else-if="!session.user" class="login card">
      <p class="eyebrow">Bienvenue dans la malle pédagogique</p>
      <h1>Content de vous revoir.</h1>
      <p class="muted">
        Connectez-vous pour consulter et enrichir les ressources de l’équipe.
      </p>
      <PButton
        v-if="oidc.enabled"
        class="oidc-button"
        type="button"
        :label="`Connexion via &quot;${oidc.provider}&quot;`"
        @click="connectOidc()"
      />
      <p v-if="oidc.enabled && !oidc.only" class="muted">ou</p>
      <button
        v-if="oidc.only && !externalForm"
        type="button"
        class="linkbtn"
        @click="externalForm = true"
      >
        Se connecter avec un compte extérieur
      </button>
      <form v-if="!oidc.only || externalForm" @submit.prevent="connect">
        <label
          >{{ oidc.only ? 'Adresse mail' : 'Identifiant ou adresse mail'
          }}<input v-model="login" autocomplete="username" required /></label
        ><label
          >Mot de passe<input
            v-model="password"
            type="password"
            autocomplete="current-password"
            required /></label
        ><PButton type="submit" label="Se connecter" :disabled="busy" />
      </form>
      <p>
        <NuxtLink to="/mot-de-passe-oublie">Mot de passe oublié ?</NuxtLink>
      </p>
      <p class="muted access-request">
        Pour demander un accès, contactez Éléonore Solier :
        <a href="mailto:eleonore.solier@cevennes-parcnational.fr"
          >eleonore.solier@cevennes-parcnational.fr</a
        >
      </p>
    </section>
    <p v-else-if="forbidden" role="alert" class="error">
      Votre compte permet uniquement de consulter et de télécharger.
    </p>
    <NuxtPage v-else :key="route.path" />
  </main>
  <ConfirmDialog />
  <footer>
    <span>Anim’Malle · Les ressources pédagogiques des Cévennes</span
    ><span>Bonne animation !</span>
  </footer>
</template>
