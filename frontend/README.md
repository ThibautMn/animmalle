# Frontend Anim’Malle — étape 6

Interface Vue 3 / Nuxt 4 / Vite, en français, adaptative et accessible au clavier.
Elle reprend la navigation et les workflows des templates Jinja et des composants
Vue 2 historiques, sans modifier `ancien_animalle/`.

## Fonctionnalités

- Connexion, session Pinia, déconnexion et retour à la connexion sur expiration.
  ofetch transmet les cookies et le jeton CSRF, renouvelé après connexion ; aucune
  mutation ni upload n’est réessayé automatiquement.
- Pédathèque : filtres par auteur, statut et mots-clés, pertinence, pagination,
  raccourci « Mes animations », consultation et impression.
  Chaque animation occupe un encart pleine largeur par ligne, avec son titre
  et sa description complète, dont les retours à la ligne sont conservés.
- Recherche générale dans la barre de menu (à gauche du profil) : page `/search`
  avec les onglets Animations (par défaut), Outils facilitateurs et Média, extraits
  surlignés autour des mots trouvés et cases à cocher propres à chaque onglet. Les mots
  séparés par des espaces sont tous requis (ET) ; cette règle vaut aussi pour les
  recherches de la pédathèque, des outils et de la médiathèque.
- Création et remplacement complet des animations. À la création et sur un
  brouillon : boutons « Enregistrer le brouillon » et « Finaliser » (passe à
  « À valider » et prévient les administrateurs). Le menu « État » n’apparaît
  qu’en modification d’une animation « À valider » ou « Validée » ;
  séquences ordonnées, références et associations de médias. Les identifiants
  existants sont conservés et les champs calculés sont exclus des PUT.
- Validation et réattribution administrateur, suppression confirmée, commentaires.
- Médiathèque et outils : recherche par types et thèmes, import multipart,
  consultation, modification administrateur et remplacement de fichier, export
  ZIP/ODT et téléchargement authentifié. Aperçu sur demande des images usuelles,
  sons, vidéos et PDF selon les formats reconnus par le navigateur.
- Pages d’outils : HTML nettoyé par le backend, documents associés, édition Markdown
  administrateur, création d’une page absente et signalement d’un échec de mail.
- Administration des catégories et mots-clés ; refus de suppression des références
  encore utilisées géré par l’API. Statistiques cumulées et tableau mensuel.

L’API reste l’autorité pour les droits : les boutons conditionnels ne remplacent
pas les contrôles serveur. Les erreurs sont affichées sans effacer le formulaire.
Une confirmation protège les changements de route pendant l’édition. Fermer ou
recharger l’onglet ne sauvegarde pas automatiquement le travail.

Le texte des animations et des notices est affiché comme texte préservant les
retours à la ligne ; seul le HTML des pages, nettoyé côté backend, est injecté.
Les aperçus des formats bureautiques autres que PDF passent par téléchargement.
Les composants et services PrimeVue nécessitant un abonnement ne sont pas utilisés.
PrimeVue Button est utilisé en mode sans thème, avec les styles du projet.

## Versions et prérequis

Versions stables vérifiées le 5 novembre 2026 sur le registre npm officiel,
fixées dans `package.json` et verrouillées transitivement dans `package-lock.json` :

| Bibliothèque | Version |
| --- | --- |
| [Nuxt](https://registry.npmjs.org/nuxt/latest) | 4.6.4 |
| [Vue](https://registry.npmjs.org/vue/latest) | 3.5.45 |
| [Vite](https://registry.npmjs.org/vite/latest) | 8.3.6 |
| [Pinia](https://registry.npmjs.org/pinia/latest) | 4.1.0 |
| [@pinia/nuxt](https://registry.npmjs.org/@pinia%2fnuxt/latest) | 1.0.3 |
| [ofetch](https://registry.npmjs.org/ofetch/latest) | 1.5.1 |
| [yaml](https://registry.npmjs.org/yaml/latest) | 2.9.1 |
| [PrimeVue](https://registry.npmjs.org/primevue/4.5.5) | **4.5.5**, version imposée |
| [DOMPurify](https://registry.npmjs.org/dompurify/latest) | 3.5.1 |
| Playwright (tests) | 1.64.1 |
| jsdom (tests, DOM simulé pour DOMPurify) | 31.0.1 |
| Prettier (formatage) | 3.9.10 |

Nuxt exige Node `^22.22.3 || ^24.15.0 || >=26.0.0` ; validation effectuée avec
Node **24.18.0** et npm **11.16.0**. Le Node 18 fourni par défaut dans cet
espace n’est pas compatible. Sélectionner Node 24 LTS dans le PATH avant npm.

## Configuration et rendu

Choix : **CSR** (`ssr: false`), servi par le serveur Node Nitro, et non export
statique. Les appels à Flask viennent exclusivement du navigateur : aucune
propagation de cookie de session entre un rendu SSR et l’API n’est nécessaire.
Les domaines frontend et API doivent être distincts, avec des cookies compatibles
avec leur topologie (voir `backend/README.md`).

Au démarrage, le serveur Nuxt lit directement
`installation/config_principal.yaml` avec `yaml`. Il valide `public.api_url` et
expose seulement `{ apiBase: '<origine API>/api' }` dans la configuration publique.
Le YAML n’est jamais copié dans les assets. Son chemin est une valeur **privée**
de runtimeConfig, résolue à la construction. Après déplacement du dépôt,
reconstruire ou définir `NUXT_CENTRAL_CONFIG_PATH` vers le même YAML central.
Cette variable est également utilisée par les tests pour leur fichier temporaire.

Changer l’adresse API dans le YAML demande un **redémarrage Node**, sans rebuild.
Changer le code demande une reconstruction puis un redémarrage. Les clés
`nuxt.port` et `nginx.*` servent à la génération des services et du proxy ; les
modifier demande une nouvelle préparation/application du déploiement.
Ne pas définir `NUXT_PUBLIC_API_BASE` : le hook serveur impose la valeur du YAML.

La construction est indépendante des secrets et d’une base disponible. Le serveur
refuse de démarrer si le YAML est absent ou si l’origine API est invalide.
Le YAML réel existant ne contient pas encore toutes les sections applicatives :
le compléter depuis l’exemple **sans remplacer les identifiants PostgreSQL**.

## Commandes

Depuis `frontend/`, avec Node compatible :

```sh
npm ci
npm test
npm run build
npm run test:browser
npm run format
npm run dev
npm start
```

`dev` et `start` démarrent un serveur ; utiliser le YAML réel complété et les
origines/cookies adaptées. Les tests navigateur démarrent uniquement un serveur
Nuxt temporaire sur `127.0.0.1:3107`, lisent l’exemple sans secrets et interceptent
les appels API. Chromium doit être installé ; `CHROMIUM_PATH` adapte son chemin.
Aucun navigateur ni paquet système n’est téléchargé automatiquement.

`./installation/install.sh frontend` (depuis la racine) effectue `npm ci`, les
tests unitaires et la construction. La préparation et l’application Nginx/systemd
sont documentées dans `installation/README.md`.

## Validation et limites

Construction de production réussie, quatre tests unitaires dans deux fichiers,
trois parcours Chromium réussis : connexion/rotation CSRF/création et modification
avec séquence/commentaire ; import multipart/téléchargement/page outil ; droits,
erreur de validation et affichage mobile sans débordement. Aucun avertissement Vue
ni erreur JavaScript observé dans ces parcours. Captures locales produites dans
`test-results/animation.png` et `test-results/accueil-mobile.png` (ignorées par Git).

Le backend expose `Content-Disposition` en CORS pour conserver les noms et
extensions des fichiers téléchargés par le frontend.

Les 18 tests backend (SQLite temporaire) et les 12 tests installation passent.
Aucune connexion aux données PostgreSQL historiques ni modification système n’a
été nécessaire. Les tests Chromium simulent les réponses Flask : l’intégration
réseau complète avec LDAP, cookies HTTPS, fichiers réels et Nginx reste à valider
sur la configuration de déploiement. Aucun déploiement de production effectué.

`npm audit --omit=dev` signale **12 alertes transitives : six faibles et six
modérées**, sans alerte élevée/critique. Elles remontent via Nitro : deepmerge
4.3.1, glob 13.0.6 et minimatch 10.2.6. La dernière deepmerge stable est encore
4.3.1 ; les correctifs glob 14 et minimatch 11 changent de majeure. Aucun override
incompatible ni rétrogradation Nuxt automatique appliqué. Réévaluer à la prochaine
mise à jour Nitro ; ne pas présenter cet audit comme vierge.

Sur la page thésaurus, « Modifier » ouvre une édition du libellé de l’entrée
ou de la catégorie. « Enregistrer » sauvegarde via PUT ; « Annuler » abandonne
la saisie. Les boutons restent compacts et les lignes espacées.

Validation de cette modification : compilation du composant Vue réussie et
19 tests API réussis sur SQLite temporaire, dont droits, renommage, validation
et doublons. Le rendu et le parcours navigateur restent à vérifier.

Chaque catégorie propose « Ajouter une entrée » : le formulaire, limité au
libellé, s’ouvre dans son encart et rattache l’entrée à cette catégorie ;
« Annuler » le ferme. L’interface ne crée pas de catégorie et ne demande aucun
code : celui d’un nouveau type d’outil est généré par le backend.

### Médiathèque : encarts et actions

Les ressources et outils sont affichés dans des encarts pleine largeur avec les
champs de la notice. Les icônes proposent l’aperçu en modale, le téléchargement
original et l’export ZIP. La modification et la suppression sont visibles pour
les administrateurs ; la suppression demande confirmation et conserve les
fichiers. Le lien de modification ouvre directement le formulaire.

L’aperçu utilise une URL Blob authentifiée et un dialogue natif (fermeture par
bouton ou Échap). Aucun serveur de visualisation externe n’est utilisé.
Validation : construction Nuxt avec Node 24.18.0 et `npm test` réussis.
La construction échoue avec le Node 18 fourni par défaut, trop ancien.
La présentation n’a pas été vérifiée visuellement dans un navigateur.

Pédathèque : compilation du script et du template de `CatalogList.vue` réussie
avec `@vue/compiler-sfc` après le passage aux encarts par ligne et l’affichage
des descriptions complètes. Le rendu navigateur reste à vérifier.

Dans la fiche d’une animation, chaque séquence affiche d’abord les médias de
type image/photo dans une grille de quatre vignettes par ligne. Cliquer sur
une vignette ouvre l’aperçu en modale. Les médias de type son/audio/musique
suivent avec leur lecteur audio intégré. Les autres médias restent en liste à
puces avec un lien et une icône œil sans fond ouvrant l’aperçu en modale.
Le regroupement utilise le libellé du type dans le thésaurus. Les fichiers sont
chargés par requête authentifiée et leurs URL Blob libérées à la fermeture de
la fiche. Une erreur de chargement est affichée à côté du titre concerné.
Les formats non pris en charge affichent le message du composant d’aperçu existant.
Une séquence sans média affiche « Aucun média associé. »
Le lien affiche le titre du média (`nom`), chargé une fois par ressource de la
fiche. Si la notice ne peut pas être
chargée, le lien affiche « Média indisponible ».
Validation : `npm run build` et `npm test` réussis avec Node 24.18.0.
Le rendu et l’ouverture des aperçus restent à vérifier dans un navigateur.

Sous chaque vignette, le titre apparaît en petit et centré avec une icône de
téléchargement sans fond juste à droite, utilisant le fichier original et son
nom fourni par l’API. Validation : `npm run build` réussi avec Node 24.18.0 ;
le rendu navigateur reste à vérifier.

Chaque son affiche sur une même ligne le lecteur audio, le titre à sa droite,
puis une icône sans fond pour télécharger le fichier original.
Validation : `npm run build` réussi avec Node 24.18.0 ; rendu navigateur à vérifier.

## Affichage sur téléphone (760 px et moins)

Le menu principal est replié derrière un bouton ; la recherche générale reste
visible sous l’en-tête. La déconnexion se réduit à une icône. Dans la
pédathèque, les encarts de filtres s’ouvrent avec le bouton « Filtres » (la
recherche et l’auteur restent visibles). La médiathèque et les séquences d’une
animation affichent deux médias par ligne. L’affichage plus large est inchangé.

Sur la fiche d’une animation, en consultation comme en modification, un bouton
« Masquer les infos » / « Afficher les infos », avec une icône en forme d’œil,
agit sur l’encart des informations (durée, lieu, thématiques, saison,
public…). Le sommaire des séquences reste affiché.

## Affichage sur tablette (de 761 à 1180 px)

Le menu principal et la déconnexion se présentent comme sur téléphone. Dans la
pédathèque et sur la fiche d’une animation, la colonne de gauche occupe un tiers
de la largeur. Les pastilles de la fiche sont un peu plus petites. La
médiathèque et les séquences d’une animation affichent trois médias par ligne.

Sur la fiche d’une animation, en consultation comme en modification, le bouton
« Masquer » replie la colonne de gauche en une bande « Informations » ; un appui
sur cette bande la réaffiche. Le choix est conservé d’une fiche à l’autre tant que
l’application n’est pas rechargée.

## Administration

Un bouton rond avec une roue crantée, tout à droite de l’en-tête (après « Se
déconnecter »), s’élargit au survol pour afficher « Administration ». Il mène à
`/administration`, page à onglets (`?onglet=thesaurus|utilisateurs|banniere`) :
Thésaurus (ancienne page `/thesaurus`, qui redirige ici ; groupe thésaurus),
Utilisateurs (à venir) et Bannière (administrateurs). L’onglet Bannière liste les
images de l’accueil, règle la hauteur du cadrage avec un curseur (0 % haut,
100 % bas) et permet d’ajouter ou supprimer une image.

API : `GET/POST /api/banners`, `PUT/DELETE /api/banners/{nom}` (administrateurs),
`GET /api/banners/{nom}/image`, `GET /api/banners/random` (JSON `name`,
`position`). Les positions sont dans `backend/bannières/positions.json`.
Vérifié : `npm test`, `npm run build` et le test backend
`test_banners_admin_crud_and_random` ; les tests Playwright et l’affichage réel
n’ont pas été exécutés.

## Comptes et droits

Onglet « Utilisateurs » de l’administration (`AdminUsers.vue`, `AccountFields.vue`),
pages `/mot-de-passe-oublie` et `/mot-de-passe#<jeton>` accessibles sans session,
lien et contact d’accès sur la page de connexion. `session.canWrite` masque les
actions de création pour un visiteur ; le serveur contrôle les droits.

Validation du 27 novembre 2026 : construction réussie, 13 tests unitaires et les
3 tests de `tests/browser/accounts.spec.js` (API simulée) réussis. Les 3 scénarios
de `workflows.spec.js` échouent, avant comme après ces changements (libellés
attendus qui ne correspondent plus à l’interface).

## Utilitaires partagés

Les libellés de statut (`lib/status.mjs`), le repli des accents et les extraits
(`lib/text.mjs`), les groupes de mots-clés (`lib/forms.mjs`) et les recherches
dans le thésaurus (`lib/thesaurus.mjs`, exposées par `useCatalog`) sont définis
une seule fois : les réutiliser plutôt que de les recopier.

De même pour les familles de formats, la taille lisible d’un fichier et le choix
d’un type d’après le format (`lib/files.mjs`), les adresses des fiches
(`lib/paths.mjs`) et les URL absolues de l’API (composable `useApiUrl`).

La page `pages/materials/[id].vue` choisit seulement entre `OutilPage` et
`MediaPage` selon `?kind=` ; leur cycle commun est dans `useResourcePage`, la barre
d’actions dans `ResourceActions` et les fiches vides dans `lib/forms.mjs`.
Vérifié : `npm test` (54 tests) et `npm run build` réussis ; Playwright 11 sur 12
(échec connu : disposition mobile). Couverts dans le navigateur (API simulée) :
import et consultation d’un média ; consultation, flèches, modification et
suppression d’un outil. Affichage réel non vérifié.

Composables transverses (`app/composables/`) : `useAction` (occupation et message
d’erreur d’une action), `useConfirm` (fenêtre de confirmation), `useEditableDraft`
(brouillon d’une fiche et garde de navigation), `useNeighbors` (flèches précédente
et suivante), `useObjectUrl` / `useObjectUrls` (URL `blob:` révoquées
automatiquement) et `useCssSizeVar` (hauteur d’un élément en variable CSS). La
logique testable est dans `lib/` (`action`, `neighbors`, `object-urls`,
`thumbnail`).

États partagés (Pinia, `app/stores/`) : `session`, `catalog` (thésaurus mis en cache :
`load()` ne requête qu'une fois, `load({ force: true })` recharge après une modification
du thésaurus ; `version` invalide les pictogrammes), `navigation` (critères de la
dernière recherche par type) et `confirm` (fenêtre de confirmation). `useCatalog`,
`useConfirm` et `useNeighbors` restent des façades. Seul l'état d'affichage local de
`FicheAside` utilise encore `useState`.

Les mots recherchés sont surlignés par le composant `HighlightedText` (`text`,
`terms`, et `plain` pour un contenu riche), qui ne crée pas d’élément enveloppant.
Dans les templates, garder les balises collées (`><`) autour de lui : un espace
ajouté serait visible dans les textes dont les retours à la ligne sont conservés.

Validation du 2 décembre 2026 : `npm test` (33 tests) et `npm run build` réussis ;
tests Playwright et affichage réel non exécutés.

## Recherche paginée

`usePagedSearch({ endpoint, buildQuery, pageSize, … })` gère les résultats, la
page courante, l’anti-rebond de 300 ms et l’abandon des réponses obsolètes ; sa
logique testable est dans `lib/paged-search.mjs`. `buildQuery` retourne les
critères sans la pagination, ou `null` pour vider les résultats. `useDebounce`
sert seul aux saisies non paginées (autocomplétion Taxref). `PaginationNav`
calcule lui-même les numéros à partir de `page` et `page-count` ; `MediaPager`
reste sa variante compacte, au rendu distinct.

`tests/browser/search.spec.js` couvre dans le navigateur (API simulée) la
pagination et le filtrage du catalogue, de la page de recherche, des séquences
existantes et de la médiathèque.

Validation : `npm test` (53 tests) et `npm run build` réussis ; tests Playwright
10 sur 11 (échec connu : disposition mobile). Backend réel et affichage non
vérifiés.

## Catalogues

`CatalogList` sert la pédathèque, les outils facilitateurs et la médiathèque. Ce
qui distingue ces trois types (textes, adresses, familles de filtres), les
filtres initiaux, les paramètres d’API, le tri et le remplissage des bornes de
durée sont dans `lib/catalog.mjs`. Les filtres forment un seul objet `reactive`,
dont tout changement relance la recherche. Les composants `AuthorCombobox`,
`SortLinks`, `AnimationCard` et `OutilCard` en sont extraits. La page de
recherche garde ses propres cartes, dont la structure diffère (extraits, position
du statut).

## Fiche d’une animation

`pages/animations/[id].vue` orchestre le chargement, l’édition et les actions ; l’affichage est
réparti en composants : `AnimationHeader` (titre, statut, actions, menu « Autres actions »),
`FicheAside` (informations latérales), `SequenceView` (séquence en lecture), `SequenceEditor`
(séquence en édition), `ReorderTools` (monter, descendre, retirer — séquences et outils),
`CommentsPanel`, `ReassignDialog` et `NeighborArrows` (aussi utilisé par `materials/[id].vue`).
Les trois blocs de lecture (déroulement, objectifs, matériel complémentaire) sont produits depuis
`sequenceFields` ; leurs classes CSS sont désormais `block-seq-*`, comme en édition, et les styles
sont dans `assets/fiche-block.css` et `assets/fiche-sequence.css`.

Les fiches d’outils et de médias liées sont chargées par `ensureResources` (`lib/resources.mjs`) :
une fiche impossible à charger est remplacée par une entrée « indisponible ».

Validation du 7 décembre 2026 : `npm test` (62 tests) et `npm run build` réussis ; Playwright 11 sur
12 (échec connu : disposition mobile). La comparaison visuelle complète avant/après n’a pas été
terminée ; affichage réel non vérifié.

## Conventions de code (chantier 10)

- Les modules de `lib/` sont importés dans l’application par l’alias `~~/lib/…` (racine du projet) ; les tests
  `node --test` gardent des imports relatifs, car Node ne connaît pas l’alias.
- Variables JavaScript en camelCase ; le snake_case est réservé aux champs de l’API (`page_size`, `non_…`).
- `.prettierrc` : sans point-virgule, apostrophes simples, sans virgule finale. `npm run format` reformate
  `app/`, `lib/`, `server/`, `tests/` et les `*.mjs` de la racine.
- ESLint n’est pas installé : proposé, non imposé.

Validation : `npm test` (62 tests) et `npm run build` réussis ; formatage dans un commit séparé.

## Sécurité : contenus riches (sécurité frontend, chantier 1)

- `v-html` n’est utilisé que dans `components/RichText.vue` (un test `node --test` échoue s’il apparaît ailleurs).
- `lib/richtext.mjs` : `sanitizeRichHtml` passe tout HTML par DOMPurify. Profil `rich` (champs de l’éditeur) : mêmes
  balises et attributs que nh3 côté backend, `class` limitée à `pi pi-…`, `style` réduit à `color`, `text-align`,
  `font-size`, `width`, `min-width`, `rel="noopener noreferrer"` forcé, protocoles `http`, `https`, `mailto`.
  Profil `page` (pages Markdown) : images, code, titres, sans `style`, `class` ni `id`.
- `toRichHtml` nettoie désormais le HTML au lieu de le renvoyer tel quel ; le texte brut échappe aussi `"` et `'`.
- Vérifications : `npm test` (70 tests), `npm run build`, `npm run test:browser` (12 réussis ; échec existant
  de `workflows.spec.js` « disposition mobile », antérieur à ce chantier). Le scénario `xss.spec.js` vérifie qu’un
  `<img onerror>` et un lien `javascript:` ne s’exécutent pas.
- Reste à faire (chantiers suivants) : CSP, validation des paramètres de route, etc.

## Sécurité : traversée de chemin côté client (sécurité frontend, chantier 2)

- `lib/paths.mjs` : `apiPath('animations', id, 'file')` encode chaque segment variable et refuse (erreur, sans appel
  réseau) une chaîne vide, `.`, `..`, ou contenant `/`, `\` ou un caractère de contrôle, même après un à trois
  décodages (`%2e%2e`, `%252e`…) ; les nombres doivent être des entiers positifs. Tous les chemins d’API composés
  à partir de la route ou des réponses de l’API l’utilisent (pages, `useResourcePage`, `OutilPage`, `MediaPreview`,
  `PictoIcon`, `PictoDialog`, `CatalogList`, `OutilCard`, `AdminThesaurus`, `AdminUsers`, `AdminBanners`, `PncLibrary`).
- `definePageMeta({ validate })` : `animations/[id]` et `materials/[id]` n’acceptent qu’un entier ou `nouveau`
  (`isResourceId`) ; `pages/[name]` le motif du backend `[a-zA-Z0-9_-]{1,80}` (`isPageName`). Sinon : page 404, aucun appel d’API.
- La garde générale de `useApi` relève du chantier 4 (ci-dessous).
- Vérifications : `npm test` (73 réussis), `npm run build`, `npm run test:browser` (13 réussis ; seul échec : « disposition
  mobile », antérieur). `traversee.spec.js` : `/animations/..%2Fusers%2F1`, `/materials/..%2F…`, `/pages/..%2Fusers` ⇒ 404,
  aucune requête d’API. Les mocks de `workflows.spec.js` utilisent désormais l’identifiant `7` au lieu de `demo`.

## Sécurité : en-têtes de l’origine frontend (sécurité frontend, chantier 3)

Les en-têtes sont posés par Nginx (`installation/lib/deploy.py`), seule source : `/`, `/_nuxt/` et `/oidc` portent
`X-Frame-Options`, `frame-ancestors`, `X-Content-Type-Options: nosniff`, `Referrer-Policy` (`no-referrer` sur `/oidc`
où transite le code OIDC), `Permissions-Policy`, `Cross-Origin-Opener-Policy` et HSTS en HTTPS ; `server_tokens off`
existait déjà. Cache : `/_nuxt/` (fichiers à empreinte) en `immutable` un an, le reste en `no-cache`.

La CSP (`default-src 'self'`, scripts `'self'`, `object-src 'none'`, origines API et TaxHub issues de la configuration)
est émise en **`Content-Security-Policy-Report-Only`** par défaut (`nginx.csp_mode`). Le rendu Nitro contient deux scripts
en ligne (`window.__NUXT__.config=…` et la table `importmap`, vus dans `.output/server/chunks/routes/renderer.mjs`) : sans
leurs empreintes (`nginx.csp_script_hashes`), le passage en `enforce` bloquerait l’application. À faire avant `enforce` :
charger l’application en Report-Only, relever les empreintes dans la console, les déclarer, puis parcourir connexion,
édition riche, aperçus PDF/vidéo, médiathèque PNC et téléchargements sans violation.

Vérifié : `python3 -m unittest discover -s installation/tests` (29 tests OK, dont en-têtes, mode `enforce`, empreintes et
origines TaxHub). **Non vérifié** : aucun navigateur ni Nginx lancé (`nginx -t` non exécuté), aucune CSP validée en conditions réelles.

## Feuilles de style

`app/assets/main.css` ne contient que des `@import` vers les partiels de `app/assets/css/` (base, accueil,
formulaires, medias, catalogue, ajout-media, dialogues, editeur, outils, recherche, comptes, responsive,
selecteurs). L’ordre des imports reprend l’ordre d’origine du fichier unique : la cascade est inchangée,
n’en déplacez pas un sans vérifier les surcharges. Les styles des fenêtres `OutilPickerDialog` et
`SequencePickerDialog` (auparavant des `<style>` non scopés) sont dans `selecteurs.css`, chargé en dernier.
Les couleurs des outils (`--c-outil*`) et des séquences (`--c-seq-*`) sont des variables de `:root` (`base.css`).
Les règles de l’impression restent dans `formulaires.css` ; les `@media` ne sont pas fusionnés pour ne pas
modifier la cascade.

## Sécurité : garde des chemins d’API (sécurité frontend, chantier 4)

- `lib/api-guard.mjs` : `checkApiPath(path)` refuse (erreur, sans appel réseau) tout chemin qui ne commence pas par
  un unique `/`, contient `\`, `//`, un caractère de contrôle ou un segment `.`/`..` (y compris encodé, jusqu’à
  quatre décodages), ou une URL absolue/un schéma. La chaîne de requête n’est pas analysée comme chemin.
- `useApi` applique cette garde avant `ofetch` ; `useApiUrl` (utilisé par `MediaPreview`, `PictoIcon`, bannières)
  passe par `buildApiUrl`, donc le `fetch` direct de `MediaPreview` est couvert.
- `X-CSRF-Token` n’est joint qu’aux méthodes non sûres (`POST`, `PUT`, `PATCH`, `DELETE`) : `csrfHeaders`.
- Message d’erreur de l’API borné à 300 caractères et débarrassé de toute balise : `errorMessage`.
- Vérifications : `npm test`, `npm run build`, `npm run test:browser` (13 réussis ; seul échec : « disposition
  mobile », défaut antérieur connu). Tests unitaires : `tests/api-guard.test.mjs`.

## Sécurité : médias TaxHub relayés par l’API (sécurité frontend, chantier 5)

- Le navigateur ne contacte plus TaxHub : `PncLibrary.vue` charge vignettes et aperçus par la route authentifiée
  `GET /api/taxhub/taxa/<cd_ref>/media/<id_media>/preview` (`backend/animmalle/taxhub.py`, `preview_media`). Le
  backend réutilise la liste blanche d’hôtes, le contrôle des adresses, l’absence de redirection et la limite de
  taille de l’import ; il n’accepte que `image/png|jpeg|gif|webp`, `audio/*`, `video/*` et `application/pdf`
  (ni SVG ni HTML, sinon 422) et répond en `nosniff`, `Cache-Control: private, max-age=3600`.
  La route porte `cd_ref` parce que TaxHub n’est interrogé que par taxon (le média doit appartenir à la liste du taxon).
- Le frontend récupère l’aperçu par `fetch` (cookies), revérifie le type (`lib/taxhub.mjs`, `isPreviewType`) et
  l’affiche en `blob:` (image, PDF) ; les vignettes sont chargées par groupes de 4. Les vidéos n’ont plus de vignette
  distante (icône de lecture). L’`iframe` ne charge plus qu’un `blob:` déjà filtré par type.
- `mediaExtension`/`mediaKind` ne lèvent plus d’exception : URL invalide ou non http(s) ⇒ `'file'`.
- CSP (`installation/lib/deploy.py`) : les origines TaxHub (`taxhub.api_url`, `taxhub.media_hosts`) disparaissent
  de `img-src`, `media-src` et `frame-src` ; seule l’origine de l’API y figure.
- Vérifications : `npm test` (81 réussis, dont `tests/taxhub.test.mjs`), `npm run build`, `npx playwright test`
  (14 réussis ; seul échec : « disposition mobile », défaut antérieur connu) avec le nouveau
  `tests/browser/taxhub.spec.js` (URL invalide tolérée, aucune requête hors API, aperçu en `blob:`) ;
  tests backend `test_media_outils.py` (route d’aperçu, types refusés, 404) et `installation/tests/test_deploy.py`.

## Sécurité : flux OIDC (sécurité frontend, chantier 6)

- `lib/oidc.mjs` : `checkAuthorizationUrl` n’accepte l’URL d’autorisation que si elle est en `https:` (`http:` seulement si
  `allow_http` est vrai côté backend), sans identifiants, et d’origine égale à `authorization_origin`. `safeReturnPath`
  limite le retour à un chemin interne (un seul `/`, ni `\`, ni caractère de contrôle, ni `/oidc*`), sinon `/`.
- Backend : `/auth/oidc/config` renvoie en plus `authorization_origin` (origine du point d’autorisation de la découverte
  vérifiée, `null` si le fournisseur est injoignable : aucune redirection n’a alors lieu) et `allow_http`.
- `app.vue` : l’URL est contrôlée avant tout stockage ou navigation ; au retour, `code` et `state` sont lus puis retirés de
  la barre d’adresse (`history.replaceState`) avant l’échange ; toute erreur de l’échange purge `animmalle:oidc`, affiche un
  message générique et renvoie vers `/`. `state` reste à usage unique (supprimé dès la lecture).
- Vérifications exécutées : `npm test` (84 réussis), `npm run build`, `npm run test:browser` (17 réussis, 1 échec :
  « disposition mobile », antérieur et connu) dont `oidc.spec.js` (URL `javascript:` ou d’une autre origine ⇒ pas de
  navigation ; `state` différent ⇒ aucun appel `/auth/oidc/callback`, `code` absent de l’URL) ; backend : 236 tests
  réussis, `ruff check` sans remarque.

## Sécurité : contrôles d’accès de l’interface (sécurité frontend, chantier 7)

- Les droits affichés (`is_admin`, `can_edit_thesaurus`, rôle) viennent uniquement de la session renvoyée par
  `/auth/session`, jamais d’une adresse, d’un paramètre ou du `sessionStorage`. Ils ne servent qu’à l’ergonomie :
  l’API reste seule juge.
- `lib/access.mjs` (`canAdminister`, comparaison stricte à `true`) ; middleware nommé `app/middleware/admin.js`
  appliqué à `pages/administration.vue` : un utilisateur sans droit est renvoyé vers `/` (navigation interne). Au
  premier affichage, la page n’étant montée qu’après le chargement de la session, elle applique la même garde ;
  `/thesaurus` redirige vers `/administration` et subit donc la même garde.
- Écritures du frontend (méthode + chemin) et garde côté backend : comptes (`POST/PUT/DELETE /accounts…`,
  `PUT /accounts/<id>/role`, `POST /accounts/<id>/password-reset`), bannières, pages éditoriales : administrateur ;
  thésaurus et pictogrammes : groupe thésaurus ; animations, médias, outils, commentaires : rôle d’écriture et
  propriété (tests existants `test_animations`, `test_media_outils`, `test_auth_api`).
  `backend/tests/test_controle_acces.py` couvre systématiquement les routes d’administration et du thésaurus :
  403 pour un animateur et pour un visiteur, 401/403 sans session, droits non lus dans la requête.
- Vérifications exécutées : `npm test` (86 réussis), `npm run build`, `npm run test:browser` (19 réussis, 1 échec :
  « disposition mobile », antérieur et connu) dont `acces.spec.js` (utilisateur simple ⇒ redirection vers `/` sans
  appel `GET /accounts` ni `/banners` ; éditeur du thésaurus ⇒ onglet unique) ; backend : `test_controle_acces.py`
  4 réussis.

## Sécurité : chaîne d’approvisionnement (sécurité frontend, chantier 8)

- Audit du 2026-12-08 (`npm audit` et `npm audit --omit=dev` donnent le même résultat : toutes les dépendances de
  premier niveau sont nécessaires à la production ou au build). Départ : 14 vulnérabilités (1 critique, 2 hautes).
  Après `npm audit fix` (cross-spawn, ws, terser, node-forge, glob), mise à jour de Nuxt 4.6.4 → **4.7.1** (exact) et
  surcharge `overrides.tar = 8.1.5` (`tar` n’est tiré que par `@mapbox/node-pre-gyp`, outil de build Nitro ; aucune API
  utilisée n’a cassé) : **0 critique, 0 haute, 9 modérées**.
- Restant non corrigeable : `minimatch` 7–11.0.x (deux avis, aucune version corrigée publiée) via `readdir-glob` →
  `archiver` → `nitropack`, donc `nuxt`. Outil de build uniquement (compression des fichiers publics), jamais exécuté
  avec des motifs fournis par un utilisateur ; `npm audit fix --force` proposerait à tort de rétrograder Nuxt. À
  réévaluer à chaque mise à jour de Nuxt.
- PrimeVue reste en 4.5.5. Les autres versions sont inchangées (voir `package.json`, toutes exactes et verrouillées).
- `installation/install.sh` : `npm ci --ignore-scripts` (jamais `npm install`), puis tests, build et
  `npm run test:postbuild`. Le build et les tests passent sans scripts d’installation (seul `esbuild` en avait un,
  inutile : binaire fourni par ses paquets de plateforme) ; aucune exception à autoriser.
- `npm run test:postbuild` (`tests/postbuild.mjs`, après `npm run build`) échoue si `.output/public` contient une
  sourcemap, un YAML, un `.env`, `config_principal*`, un fichier de test, ou une valeur secrète (clés `*secret*`,
  `*password*`, `*token*`, `*private*`, `*api_key*`) de `config_principal.example.yaml` ou du YAML réel s’il existe.
- Procédure de mise à jour périodique (mensuelle, ou dès un avis critique) :
  1. `npm outdated` ; `npm audit` ; lire les notes de version de Nuxt, Vue, Tiptap, DOMPurify, ofetch, Pinia.
  2. Monter les versions exactes dans `package.json` (`npm install --save-exact paquet@x.y.z`), jamais PrimeVue.
  3. Retirer une surcharge `overrides` dès que la dépendance amont la rend inutile.
  4. `npm test`, `npm run build`, `npm run test:postbuild`, `npm run test:browser` ; consigner résultats ici.
- Vérifications exécutées : `npm test` (86 réussis), `npm run build`, `npm run test:browser` (19 réussis, 1 échec antérieur « disposition mobile »), `npm run test:postbuild` (48 fichiers, 6 valeurs
  recherchées ; échec confirmé avec une fausse sourcemap), `npm ci --ignore-scripts` + build + tests sur une copie
  propre (réussis), `bash -n installation/install.sh`.
