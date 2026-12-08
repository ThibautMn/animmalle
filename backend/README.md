# Backend Flask

L’étape 5 fournit une API JSON Flask, les validations et sérialisations Marshmallow,
les services SQLAlchemy, les sessions authentifiées et un point d’entrée Gunicorn.
Les neuf tables et la migration `0001_initial` restent inchangées. Les données
restaurées aux étapes précédentes sont conservées. Le frontend est implémenté à l’étape 6 (voir `frontend/README.md`).

Organisation : `animmalle/models.py` définit les modèles, `constants.py` les constantes
métier (`Statut`, familles `REF_*` du thésaurus, événements d’usage), `schemas.py` les contrats
JSON, le paquet `services/` les règles et écritures métier (`droits`, `animations`, `catalogue`, `thesaurus`, `commentaires`, `serialization`, `common` ; sans commit, les routes valident la transaction), le paquet `api/` les routes (un blueprint par domaine : `system`, `auth`,
`banners`, `animations`, `media`, `outils`, `search`, `thesaurus`, `pages`, `stats`, `taxhub`, plus `account_routes.py` ;
`api/delivery.py` envoie les fichiers d’une fiche (`send_preview`, `send_thumbnail`, `send_original`, `send_kit`, communs aux médias, outils et animations ; seuls outils et animations suivent le téléchargement) ; `api/params.py` regroupe les aides de lecture de requête (pagination `page_args`/`paginate_query`/`count_rows`, filtres `filter_reference`/`statut_args`, voisins `neighbors`) ;
`search.py` fournit aussi `like` et `term_patterns` (critères SQL des mots recherchés) ; `api/__init__.py` les enregistre tous sous `/api`), `auth.py`
l’authentification, le paquet `files/` les fichiers (`storage` : téléversements et `atomic_write` ; `pictograms` ; `pages` ; `office` ; `previews` : vignettes et aperçus ; `tools` : `run_tool`), le paquet `kit/` les exports (`styles` : couleurs et styles ODF ; `images` : `OdtBuilder`, vignettes, bande des séquences, tuiles audio ; `odf` : conversion du texte riche et `build_odt` ; `fiches` : données des fiches ; `archive` : `export_kit`, conversions PDF/DOCX), `notifications.py` les mails,
`errors.py` les réponses d’erreur JSON, `headers.py` les en-têtes communs (CORS, `no-store`,
`nosniff`), `db.py` le moteur et la session par requête,
et `__init__.py` la fabrique `create_app()`. Aucun import ne se connecte à la base.
Aucun démarrage applicatif ne crée de table : seul Alembic gère le schéma.
L’étude du schéma historique reste dans [reprise_historique.md](docs/reprise_historique.md).

## Configuration et lancement

Python **3.11 minimum** ; dépendances fixées dans `requirements.txt`. Versions
stables vérifiées sur les métadonnées PyPI le 5 novembre 2026 :
[Flask 3.1.3](https://pypi.org/project/Flask/3.1.3/),
[Marshmallow 4.4.0](https://pypi.org/project/marshmallow/4.4.0/),
[Gunicorn 26.2.0](https://pypi.org/project/gunicorn/26.2.0/),
[ldap3 2.9.1](https://pypi.org/project/ldap3/2.9.1/),
[Markdown 3.11.2](https://pypi.org/project/Markdown/3.11.2/) et
[nh3 0.3.7](https://pypi.org/project/nh3/0.3.7/).
Les quatre dépendances modèles/migrations déjà fixées sont conservées.
nh3 remplace Bleach pour nettoyer le HTML après rendu Markdown ;
[Bleach annonce la fin de sa maintenance](https://pypi.org/project/bleach/).

Compléter **le YAML réel existant**, en préservant sa section PostgreSQL, avec les
sections de `installation/config_principal.example.yaml`. Le backend les valide
au démarrage. Le fichier réel n’a pas été modifié à cette étape : les adresses
publiques et les paramètres LDAP doivent correspondre au déploiement réel.
Ne pas recopier les valeurs d’exemple telles quelles, ni écraser le mot de passe
PostgreSQL restauré. Le YAML reste privé avec des permissions 600.

- `backend` : secret aléatoire (32 caractères minimum), cookies, durée de session,
  taille maximale des requêtes et extensions autorisées.
- `public` : origines frontend/API, sans chemin ; CORS autorise uniquement le
  frontend déclaré, avec credentials. Les API sont sous `/api`.
- `auth` : LDAP par défaut, groupes administrateurs ; alternative locale explicite
  avec hachages Werkzeug, sans compte ni mot de passe fourni par défaut. Utiliser
  les noms historiques exacts pour conserver les droits d’auteur. Les cookies
  contiennent des données signées, pas de mot de passe. Les groupes sont figés
  jusqu’à la prochaine connexion ou l’expiration de session.
- `auth.ldap` : LDAPS, StartTLS ou LDAP sans chiffrement selon les clés suivantes.
  Avec `ssl: false`, `start_tls: false` permet explicitement LDAP sans chiffrement
  (port 389) ; les mots de passe transitent alors en clair. Sans cette clé,
  StartTLS reste actif. Avec `ssl: true`, LDAPS est utilisé indépendamment de
  `start_tls`. La CA doit être reconnue pour les modes TLS.
  `service_bind_dn` et `service_password`
  permettent l’autocomplétion des utilisateurs de l’annuaire ; sinon les auteurs
  déjà présents servent de suggestions. Aucune requête LDAP anonyme.
- `auth.oidc` : connexion OpenID Connect facultative (code + PKCE), désactivée si
  `discovery_url` ou `client_id` est vide. `redirect_uri` vaut par défaut
  `<public.frontend_url>/oidc` et doit être déclarée à l’identique chez le
  fournisseur. Le compte est cherché par la claim `login_claim` (défaut `preferred_username`, sans repli, jamais l'e-mail)
  dans `auth.users` ou l’annuaire LDAP (qui exige alors `service_bind_dn` et
  `service_password`) ; aucun compte n’est créé. `only_oidc_connexion: true`
  masque le formulaire et fait refuser `POST /auth/login` (403) ; sans effet si
  OpenID est désactivé. Routes : `GET /auth/oidc/config`, `GET /auth/oidc/authorize`
  (`state`, `code_challenge`, `silent=1` pour `prompt=none`), `POST /auth/oidc/callback` (`code`, `code_verifier`).
  Connexion silencieuse : un visiteur non connecté est envoyé une seule fois par onglet
  chez le fournisseur avec `prompt=none` ; sans session là-bas, il revient sans erreur
  sur le formulaire. Une déconnexion volontaire la suspend dans l’onglet ; la
  déconnexion chez le fournisseur n’est pas reprise de l’intranet.
- `paths` : chemins relatifs à la racine du dépôt ou absolus. Les nouveaux fichiers
  et pages sont écrits hors de l’historique, dans des dossiers ignorés par Git.
  `paths.banners` (facultatif, défaut `backend/bannières`) est le dossier des bannières de la page d’accueil,
  modifiées par les administrateurs via l’API : il est refusé dans `ancien_animalle/`, ignoré par Git et à
  sauvegarder. Le jeu initial est versionné dans `installation/bannieres_initiales/` et copié par
  `deploy.py prepare|apply` (donc `install.sh prepare`, `deploy` ou `all`) seulement si ce dossier est vide ou absent.
- `taxhub` : facultatif. `taxhub.api_url` (HTTP ou HTTPS, barre finale ignorée) active l’import de médias TaxHub ;
  absente ou vide, les routes `/api/taxhub/*` répondent 503 (« TaxHub n’est pas configuré. ») et
  `GET /api/files/config` renvoie `taxhub_enabled: false` (clé ajoutée, `true` sinon). Aucune adresse par défaut dans le code.
- `proxy` : nombres exacts de relais de confiance par en-tête, zéro par défaut.
  Gunicorn doit être isolé derrière Nginx avant d’augmenter ces valeurs.
- `gunicorn` : bind, workers et timeout ; lecture directe du YAML.
- `mail` : liens de mot de passe des comptes extérieurs, animations à valider,
  nouveaux commentaires et notification des éditions de pages (destinataires explicites), désactivé par défaut.
  Lorsqu’une animation est créée « À valider » ou passe de « Brouillon » à « À valider »,
  tous les comptes administrateurs ayant une adresse connue reçoivent son titre, le
  nom de son créateur, sa
  description et un bouton « Consulter la fiche »
  vers `public.frontend_url`. La version HTML reprend la mise en forme de la
  description par des styles en ligne (`richmail.py`), les icônes étant remplacées
  par des émojis ; la version
  texte est limitée à 5000 caractères. L’envoi a lieu après l’enregistrement, hors requête ; un
  échec est seulement journalisé.
  Tout nouveau commentaire est signalé au créateur de l’animation (comptes portant
  le nom de l’auteur et ayant une adresse connue), sauf s’il en est l’auteur : titre,
  nom du commentateur, texte du commentaire et lien vers la fiche, envoyés hors requête.
  Chiffrement : `starttls: true` (souvent port 587), ou `use_ssl: true` avec
  `starttls: false` pour TLS dès la connexion (port 465). `use_ssl` est facultatif
  (`false` par défaut) ; activer les deux est refusé au démarrage. Une panne SMTP ne fait pas perdre l’édition et la
  réponse indique `notification: failed`.

Pour des domaines de sites différents, configurer `cookie_samesite: 'None'` et
`cookie_secure: true` avec HTTPS. Pour du développement HTTP local, désactiver
explicitement `cookie_secure`. Le cookie reste HttpOnly. Les changements YAML
nécessitent un redémarrage des workers.

Outil de développement facultatif : ruff 0.17.6 (version stable vérifiée le 2026-12-07), verrouillé dans
`backend/requirements-dev.txt` et configuré par `backend/ruff.toml` (lignes de 120 caractères, règles `E,F,W,I,B,UP`,
migrations livrées exclues). Contrôle sans modification, depuis la racine :
`.venv/bin/pip install -r backend/requirements-dev.txt && .venv/bin/ruff check backend`.
Le formatage global a été appliqué (`ruff format`, apostrophes simples, `backend/ruff.toml`) ; `E501` est exempté pour
`kit/styles.py` et `notifications.py` (gabarits XML et HTML). Contrôle : `cd backend && ../.venv/bin/ruff check . && ../.venv/bin/ruff format --check .`.

Commandes depuis la racine, une fois le YAML complété :

```sh
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/gunicorn -c backend/gunicorn.conf.py
```

La deuxième commande démarre un serveur : elle est fournie pour l’exploitation,
**elle n’a pas été exécutée**. Aucun service système ni Nginx n’a été installé ou
rechargé à l’étape 5 ; le déploiement complet attend les choix Nuxt de l’étape 6.

## Comptes et droits

Migration `0014_utilisateurs` : tables `utilisateur` (comptes) et `proprietaire`
(créateur d’un média ou d’un outil facilitateur). Elles sont propres à la nouvelle
application et ignorées par la reprise du dump. Mise à jour d’une installation :
sauvegarder la base, lancer `./installation/install.sh schema`, puis redémarrer le
backend (`./installation/install.sh deploy` le fait). Les sessions ouvertes avant
la mise à jour sont refusées : chacun se reconnecte.

| Droit | Possibilités |
|---|---|
| Administrateur | Tout, dont le thésaurus et la gestion des comptes. |
| Animateur | Créer animations, médias, outils facilitateurs et commentaires ; modifier ses créations. |
| Visiteur | Consulter et télécharger. Toute écriture est refusée (403), hors déconnexion. |

- Une personne authentifiée par LDAP ou OpenID (« Échange ») est enregistrée à sa
  première connexion comme **animateur** (organisme « PNC »). Les membres de
  `auth.admin_groups` sont administrateurs, droit non modifiable dans l’application :
  c’est ainsi qu’on désigne le premier administrateur. `thesaurus_groups` reste
  appliqué aux personnes qui ne sont pas désignées administrateur dans l’application.
- Les droits sont relus à chaque requête. L’appartenance aux groupes LDAP reste celle
  de la dernière connexion.
- Un animateur modifie ses animations tant qu’elles ne sont pas validées (règle
  antérieure). Il modifie les médias et outils qu’il a créés **depuis cette mise à
  jour** ; les anciens n’ont pas de créateur connu. La suppression d’un média ou
  d’un outil reste réservée aux administrateurs.
- Comptes extérieurs (organisme « Extérieur ») : identifiant = adresse mail, unique.
  La création et le changement d’adresse sont refusés si l’adresse existe dans
  l’annuaire (attribut `auth.ldap.mail_attribute`, `mail` par défaut, tout objet sous
  `base_dn`). Ce contrôle exige `service_bind_dn` et `service_password` ; sans réponse
  de l’annuaire, rien n’est créé. Les alias de messagerie ne sont pas examinés.
  Le nom doit aussi être unique, car les animations sont attribuées par le nom.
  Si la personne rejoint ensuite l’annuaire avec la même adresse, son compte devient
  un compte « PNC » à sa première connexion.
- Aucun administrateur ne saisit de mot de passe. Un lien à usage unique est envoyé
  (72 h à la création, 2 h pour une réinitialisation) ; seule son empreinte est
  stockée. Changer le mot de passe ferme les sessions du compte. « Mot de passe
  oublié » répond de la même façon que le compte existe ou non, et n’envoie pas
  plus d’un message toutes les deux minutes.
- **L’envoi des liens exige `mail.enabled: true`** et un SMTP fonctionnel.
  `mail.recipients` ne concerne que les notifications de pages et peut rester vide.
- Avec `only_oidc_connexion: true`, les comptes extérieurs gardent la connexion par
  mot de passe.
- Aucun blocage après des échecs répétés n’est implémenté pour les comptes
  extérieurs : prévoir au besoin une limitation sur `/api/auth/` dans Nginx.

Routes : `GET|POST /accounts`, `GET /accounts/check-email`, `PUT|DELETE /accounts/<id>`,
`PUT /accounts/<id>/role`, `POST /accounts/<id>/password-reset` (administrateurs) ;
`POST /auth/password/forgot` et `/auth/password/reset` (sans session). La session
expose `role` ; médias et outils exposent `can_edit`.

Validation du 27 novembre 2026 : 55 tests backend et 25 tests d’installation réussis ;
migration `0014` appliquée, annulée puis réappliquée sur un PostgreSQL 17 temporaire,
sans écart avec les modèles. LDAP et SMTP simulés : un essai avec l’annuaire et le
relais réels reste à faire. La base applicative n’a pas été migrée.

## Certificat LDAP interne

Pour un annuaire sans TLS, configurer `ssl: false`, `start_tls: false`,
`port: 389` dans `auth.ldap`, puis redémarrer Flask. Ces paramètres s’appliquent
à la connexion utilisateur et à l’autocomplétion. Le YAML privé a été ajusté
sur ces trois clés uniquement, en préservant les autres valeurs.
Validation : 22 tests backend réussis, dont l’authentification et la recherche
LDAP sans négociation TLS (annuaire simulé) et la validation du nouveau booléen.
La connexion avec un compte réel reste à vérifier après redémarrage.

Si la connexion échoue avec `CERTIFICATE_VERIFY_FAILED` et
`unable to get local issuer certificate`, fournir la chaîne d’autorités PEM
approuvée par l’administrateur de l’annuaire dans `auth.ldap.ca_certs_file` du
YAML central. Le chemin peut être absolu ou relatif à la racine du dépôt.
Cette clé est facultative ; absente ou vide, elle conserve la confiance système.
Ne fournir aucune clé privée et conserver ce fichier local hors Git. La validation
du certificat et du nom du serveur reste obligatoire. Redémarrer Flask après
modification du YAML ; le débogueur utilise `--no-reload`.

Diagnostic du 5 novembre 2026 : connexion TCP à l’annuaire configuré réussie,
échec StartTLS avant authentification faute d’autorité locale reconnue. Aucun
identifiant envoyé. L’authentification réelle reste à vérifier après fourniture
du certificat d’autorité. La fermeture d’une connexion TLS en échec ne masque
plus la réponse 503 si le socket est déjà fermé.
Validation : les 20 tests backend passent avec
`PYTHONPATH=backend .venv/bin/python -m unittest discover -s backend/tests -v`,
dont les cas de fermeture après échec TLS et d’autorité personnalisée avec
validation obligatoire du certificat. `git diff --check` sans erreur.

## Contrat API

Les corps sont des objets JSON, sauf uploads multipart. Champs inconnus refusés,
erreurs JSON `{ "error": { "code": "…", "message": "…", "fields": {} } }`
(`fields` seulement pour la validation). Codes : 401 sans session, 403 sans droit
ou CSRF, 404 absent, 409 conflit de contrainte, 413 trop volumineux, 422 validation,
503 base/annuaire indisponible. Aucun chemin de stockage ni secret n’est sérialisé.

Avant connexion : `GET /api/auth/session` crée le cookie et renvoie `csrf_token`.
Envoyer ce token dans `X-CSRF-Token` pour **toute** mutation, connexion comprise,
avec le cookie (`credentials: 'include'` côté navigateur). `POST /api/auth/login`
attend `{ "login": "…", "password": "…" }` et renvoie un nouveau token ; remplacer
l’ancien dans le client. `POST /api/auth/logout` ferme la session.

| Routes sous `/api` | Comportement |
| --- | --- |
| `GET /health` | Disponibilité PostgreSQL, sans information de connexion |
| `GET /auth/session`, `POST /auth/login`, `POST /auth/logout` | Session et CSRF |
| `GET, POST /animations` | Recherche et création |
| `GET, PUT, DELETE /animations/{id}` | Consultation, remplacement complet, suppression |
| `POST /animations/{id}/validate` | Validation administrateur |
| `PUT /animations/{id}/author` | Réattribution administrateur, corps `{ "auteurs": "…" }` |
| `GET, POST /animations/{id}/comments` | Commentaires, auteur/date calculés côté serveur |
| `DELETE /animations/{id}/comments/{comment_id}` | Auteur du commentaire ou administrateur |
| `GET /animations/{id}/download` | Archive ZIP : fiche ODT, DOCX et PDF (conversions LibreOffice, omises en cas d’échec) et médias disponibles |
| `GET, POST /media` | Médias (médiathèque) |
| `GET, PUT, DELETE /media/{id}` | Consultation ; modification/suppression administrateur |
| `POST /media/{id}/file` | Ajout/remplacement de pièce jointe administrateur |
| `GET /media/{id}/file` | Pièce jointe en téléchargement authentifié |
| `GET /media/{id}/download` | Fiche ODT et pièce jointe en ZIP |
| `GET, POST /outils` | Outils facilitateurs |
| `GET, PUT, DELETE /outils/{id}` | Consultation ; modification/suppression administrateur |
| `POST, GET /outils/{id}/file` | Pièce jointe (ajout administrateur / téléchargement) |
| `GET /outils/{id}/download` | Fiche ODT et pièce jointe en ZIP |
| `GET, POST /thesaurus`, `PUT, DELETE /thesaurus/{id}` | Lecture ; administration des mots-clés |
| `GET /thesaurus/{id}/pictogram` | PNG du terme (thématiques, lieux, saisons), si présent |
| `PUT /thesaurus/{id}/pictogram` | Administrateur : ajoute ou remplace le PNG (champ multipart `file`, 1 Mo max). Le fichier est `<libellé>.png` ; renommer le terme renomme le fichier |
| `DELETE /thesaurus/{id}/pictogram` | Administrateur : retire le PNG (supprimer le terme le retire aussi) |
| `GET, PUT /pages/{name}` | Markdown, HTML nettoyé, documents ; édition administrateur |
| `GET /authors?q=…`, `GET /users?q=…` | Suggestions d’auteurs et utilisateurs (2 caractères pour users) |
| `GET /search?q=…&kind=animations\|outils\|media` | Recherche générale : extraits, compteurs par onglet, filtres de l’onglet demandé |
| `GET /stats` | Séries cumulées historiques selon la dernière date de modification |

Les listes animations/media/outils acceptent `page` (défaut 1), `page_size` (1–200,
défaut 50), `tag` répété. Elles renvoient `items`, `total`, `page`, `page_size` et
une pertinence numérique `{matched, requested}` ; au moins un tag doit correspondre.
Animations : `auteur`, `statut` (1 validée, 2 complète à valider, 3 brouillon, 4 archivée).
Materials : `kind=media|outil`, `type` répété. Thésaurus : filtre `reference`,
valeur vide pour les catégories.

`POST /thesaurus` : une entrée `ref.type_outil` envoyée sans `code` en reçoit un,
tiré du libellé et unique (`debats_echanges`, puis `debats_echanges_2`). Il nomme
la page `/pages/<code>` et ne change pas au renommage. La création d’une catégorie
reste possible par l’API, avec `code` obligatoire.

Recherche texte (`q`, listes et `/search`) : chaque mot, séparé par un ou plusieurs
espaces, est un critère obligatoire (ET), sans ordre ni adjacence imposés ; plusieurs
paramètres `q` s’additionnent (10 mots au plus, 100 caractères par mot). `/search`
cherche dans les informations générales des animations, leurs séquences, les outils
et les médias rattachés ; `items[].extraits` donne la provenance et quelques mots
autour du premier terme trouvé. `counts` ne tient compte que de la recherche texte
(sans filtres) ; `total` applique les filtres de l’onglet (`kind`).

Les noms de champs correspondent aux colonnes SQLAlchemy avec les suffixes `_id`
pour les FK. Consulter `schemas.py` pour le contrat complet. Exemple de création :

```json
{
  "titre": "Découverte du milieu", "statut": 3,
  "fk_duree_id": null, "tags": [], "sequences": []
}
```

`PUT /animations/{id}` remplace la fiche et la liste ordonnée des séquences.
Une séquence existante conserve son `id`, une nouvelle l’omet. Une séquence retirée
est supprimée si elle n’a plus d’autre animation. Les séquences partagées ne sont
pas modifiables directement ; les références à une autre animation sont refusées.
`materiel` est une liste d’identifiants de matériaux. Les familles attendues sont
`ref.duree` pour l’animation ; `ref.modalites`, `ref.approches` et
`ref.type_seq` pour les séquences. La durée de l’animation est ajoutée à ses tags. La durée d’une séquence est `duree_minutes`, un entier de 1 à 1440.
Toute la modification se fait dans une transaction, annulée au premier échec.

Un auteur peut créer, modifier et supprimer ses fiches non validées ; seul un
administrateur peut valider ou modifier une fiche validée. Les brouillons restent
visibles à leur auteur et aux administrateurs, y compris par URL directe. Cela
corrige les accès insuffisamment contrôlés et les mutations par GET de l’historique.
La suppression d’une fiche supprime ses commentaires et associations ; celle d’un
matériau détache ses associations, en conservant le fichier physique. Les mots-clés
encore référencés ne sont pas supprimables.

Création d’un média avec fichier : `POST /media` multipart, champ `data` contenant
l’objet JSON (`nom`, `fk_type_mat_id`, `thematiques`…), champ `file` facultatif.
C’est accessible à tout utilisateur connecté, sans permettre de remplacer le
fichier d’une notice existante. Les fichiers sont nommés par SHA-256 et nom sécurisé,
sans écrasement. Les doublons de contenu/nom partagent le fichier ; si la transaction
SQL échoue après stockage, un fichier non référencé peut rester, sans perte de données.
Les outils utilisent `fk_type_mat_id` de famille `ref.type_outil`, avec difficulté,
variante, matériel et type de pièce jointe facultatifs.

## Reprise des fichiers et différences d’export

Les pages et leurs éditions sont conservées dans `backend/pages`,
avec une révision horodatée du contenu précédent et remplacement atomique du
Markdown courant. Le HTML est toujours recalculé et nettoyé avant réponse. Les
révisions historiques sont conservées avec les pages dans `backend/pages`.

Les ressources historiques ont été déplacées dans `backend/` : médias dans
`uploads/`, pages et révisions dans `pages/`, pictogrammes dans
`pictograms/`. Les clés YAML `uploads`, `pages` et `pictograms`
pointent désormais vers ces dossiers, exclus de Git et à sauvegarder avec les
nouveaux uploads et pages. Leur lecture ne dépend plus de `ancien_animalle/`.

Les médias ne sont pas dans le dump SQL. Le backend lit leur nom de fichier
uniquement dans le dossier uploads configuré ; un chemin arbitraire du
dump ne peut pas servir de fichier. Un fichier absent donne 404 ; les ZIP listent
les identifiants absents dans `fichiers_absents.json`.

Les exports produisent un ODT ODF 1.2 éditable et un `donnees.json` complet, avec
les pièces jointes disponibles. Ils sont générés en mémoire, avec échappement XML,
sans fichier temporaire partagé entre téléchargements. La mise en page py3o et
les pictogrammes incorporés dans l’ancien modèle ne sont pas reproduits : le
Markdown source est conservé dans l’ODT, et les pictogrammes restent accessibles
via l’API. Cette différence de présentation n’affecte pas les données métier.

## Validation exécutée

Depuis la racine, dans le venv du projet :

```sh
PYTHONPATH=backend .venv/bin/python -m unittest discover -s backend/tests -v
.venv/bin/python -m unittest discover -s installation/tests -v
.venv/bin/python -m pip check
bash -n installation/install.sh
git diff --check
```

Les tests API ordinaires utilisent une base SQLite jetable avec les FK actives,
les migrations sont aussi contrôlées hors ligne. Pour la validation PostgreSQL :

```sh
ANIMMALLE_TEST_POSTGRES=1 PYTHONPATH=backend .venv/bin/python -m unittest discover -s backend/tests -p 'test_*.py' -v
```

Organisation des tests (`backend/tests/`) : `base.py` fournit `ApiTestCase` (application jetable, YAML
temporaire, SQLite ou schéma PostgreSQL isolé, connexion, jeton CSRF, `fetch` qui ferme les réponses de
fichiers). Les tests de workflow HTTP en dérivent, un fichier par domaine : `test_auth_api.py`,
`test_animations.py`, `test_media_outils.py`, `test_fichiers_api.py`, `test_pages_banners.py`,
`test_thesaurus.py`, `test_export.py`, `test_recherche_api.py`, `test_notifications.py`,
`test_configuration_api.py`. Les autres fichiers sont des tests unitaires sans base (`test_search.py`,
`test_kit.py`, `test_params.py`, `test_config.py`, …). Pour détecter les fichiers laissés ouverts :
`PYTHONPATH=backend .venv/bin/python -W error::ResourceWarning -m unittest discover -s backend/tests`.

Cette commande lit la connexion du YAML, crée un schéma aléatoire par test dans
une transaction, y applique la migration initiale, puis annule schéma et données.
Les commits des routes utilisent des savepoints. Aucun test n’écrit dans `public` ;
une empreinte des neuf tables restaurées et l’inventaire des schémas temporaires
sont comparés avant/après. Le rôle doit pouvoir créer un schéma dans la base.
Les tests fichiers utilisent des dossiers temporaires. LDAP et SMTP sont simulés :
aucun annuaire réel ni envoi de mail n’a été testé. ldap3 émet deux avertissements
de dépréciation pyasn1, sans échec ; 2.9.1 est sa dernière version stable PyPI.

Résultats de l’étape : 18 tests backend locaux, 14 workflows sur PostgreSQL et neuf
tests installation réussis ; `pip check`, syntaxe Bash et diff sans erreur.
Les accès PostgreSQL et PyPI ont nécessité une autorisation hors sandbox.
La validation HTTP passe par le client Flask, sans serveur réseau.

Restent à vérifier en environnement : configuration réelle des origines et cookies,
connexion LDAP/CA, SMTP si activé, disponibilité des médias, ouverture des ODT dans
la suite bureautique cible, puis intégration frontend et déploiement Nginx/Nuxt.


## Adaptation pour le frontend — étape 6

Le CORS expose `Content-Disposition` à l’origine frontend autorisée afin que les
uploads téléchargés via ofetch conservent leur nom et leur extension. Aucun droit,
schéma ou contenu métier modifié. Le test session/CSRF/CORS vérifie cet en-tête.
Les 18 tests backend SQLite ont été relancés avec succès à l’étape 6 ; pas de
nouvel accès PostgreSQL. La configuration réelle et le déploiement restent à valider.

## Déplacement des ressources historiques — 5 novembre 2026

Les trois dossiers ont été déplacés sans écrasement : 448 entrées pour les
médias, 60 pour les pages et révisions, 17 pour les pictogrammes. Les inodes,
tailles et dates de modification ont été comparés avant et après déplacement
sur le même système de fichiers : aucune différence. Les chemins des deux YAML
et les exclusions Git ont été vérifiés. Les 14 tests API SQLite ont réussi avec
`PYTHONPATH=backend .venv/bin/python -m unittest discover -s backend/tests -p test_api.py -v` ;
`git diff --check` est sans erreur. Aucune base ni aucun serveur n’a été modifié.
La correspondance exhaustive entre les médias et les références en base reste
à vérifier avant la suppression complète du code historique.

Les dossiers médias et pages sont désormais unifiés dans `backend/uploads/` et
`backend/pages/`. Les clés et la logique de lecture de secours `legacy_*` ont été
supprimées. Les 448 entrées médias et 60 entrées pages ont été déplacées sans
écrasement, avec contrôle des inodes et tailles. Les révisions restent conservées.
Validation après unification : 18 tests backend réussis avec
`PYTHONPATH=backend .venv/bin/python -m unittest discover -s backend/tests -v`,
contrôle des trois chemins des deux YAML et `git diff --check` sans erreur.

Modification du thésaurus : `PUT /api/thesaurus/{id}` accepte uniquement le
`label` (1 à 80 caractères), pour un administrateur authentifié avec CSRF.
Les identifiants, codes et références sont conservés.

### Aperçus de pièces jointes

`GET /api/media/<id>/preview` renvoie les images PNG/JPEG/GIF/WebP,
les PDF, les médias audio et vidéo, ou convertit les documents ODT/ODS/ODP,
DOC/DOCX, XLS/XLSX, PPT/PPTX et RTF en PDF. La route suit l’authentification
existante et n’expose pas les chemins des fichiers.

La conversion nécessite l’exécutable système `libreoffice` ou `soffice` dans
le PATH du service backend, avec les modules Writer/Calc/Impress correspondants.
Aucune bibliothèque Python UNO supplémentaire n’est nécessaire.
Chaque conversion utilise un répertoire et un profil temporaires distincts,
avec les macros désactivées et un délai maximal de 60 secondes. Les originaux
sont conservés ; les aperçus ne sont pas mis en cache. Un format non pris en
charge renvoie 415, un LibreOffice absent 503 et une conversion impossible 422.
Référence : https://help.libreoffice.org/latest/en-US/text/shared/guide/pdf_params.html

### Lecture des vidéos

L’aperçu (`/media/<id>/preview`) convertit en MP4 H.264/AAC (720p max) les vidéos que les navigateurs ne lisent
pas : conteneurs AVI, WMV, MPEG, MKV…, et MP4/MOV dont le codec n’est pas H.264/VP8/VP9/AV1 (par exemple HEVC) ou dont le débit dépasse 40 Mbit/s (décodeur bloqué sur la
première image ; `MAX_NATIVE_BIT_RATE`).
La copie est mise en cache dans `<paths.thumbnails>/lecture`, l’original n’est pas modifié. La conversion attend
40 s ; si elle est plus longue, elle continue en arrière-plan (processus détaché) et l’API répond 503
« conversion en cours » jusqu’à ce qu’elle soit terminée (timeout Gunicorn : 60 s). Les fichiers audio WMA (et RA, AMR) sont convertis de la même façon en M4A/AAC 128 kbit/s. Sans `ffmpeg` : 503.
Vérifié : un AVI historique de 28 Mo converti en 5 s, une vidéo HEVC de 215 Mo en moins de 40 s, un MP4 H.264
servi sans conversion ; test unitaire avec `ffmpeg` simulé. Les téléchargements restent les originaux.

### Vignettes des médias

`GET /api/media/<id>/thumbnail` renvoie une vignette JPEG (480×360 max, qualité 70) pour les images et les
vidéos, la première page (480 px de large) des PDF via `pdftoppm` (paquet `poppler-utils`, 503 s’il est absent) la première diapositive ou page des présentations et documents `.ppt/.pptx/.odp/.doc/.docx/.odt/.rtf` (LibreOffice vers PDF, puis `pdftoppm`) ; elle est générée au premier appel puis mise en cache dans `paths.thumbnails` (facultatif, par défaut le
dossier `uploads` suffixé par `_vignettes`, ignoré par Git et régénérable). Les originaux ne sont jamais modifiés.
Les images utilisent Pillow (`requirements.txt`) ; les vidéos nécessitent l’exécutable système `ffmpeg`
(503 s’il est absent, 422 en cas d’échec, 415 pour un autre format). La réponse porte `Cache-Control: private,
max-age=86400`. Vérifié : tests unitaires `cd backend && ../.venv/bin/python -m unittest tests.test_api tests.test_schema`
(28 tests OK, `ffmpeg` simulé) et, sur les médias historiques, 31 Mo → 22 Ko, 20 Mo → 34 Ko, 16 Mo → 17 Ko
(0,3 s au premier appel) ; PDF historiques : 0,05 à 4 s selon le fichier ; 8 présentations historiques (0,4 à 212 Mo) : 2 à 20 s au premier appel. Les matériaux exposent aussi `extension`
(suffixe seul, jamais le chemin) pour que le frontend choisisse l’icône du format. Vignettes vidéo vérifiées avec `ffmpeg` sur des vidéos historiques de 300 à 360 Mo (3 à 21 Ko, 0,3 à 1 s) ; l’image est prise à 0,1 s, puis à 1, 3 et 10 s si elle est quasi noire.

Validation : 24 tests backend réussis via
`PYTHONPATH=backend .venv/bin/python -m unittest discover -s backend/tests -v`,
dont aperçu PDF natif, conversion simulée et erreurs de conversion/disponibilité.
Une conversion réelle ODT vers PDF avec LibreOffice a également réussi sur un
document temporaire, hors du bac à sable qui empêchait son démarrage.

## Performance de la recherche — 27 novembre 2026

Constat (base locale : 108 animations, 578 séquences, 444 médias) : `/api/search` prenait 0,3 à 1,4 s.
Les index trigrammes 0002, 0006 et 0009 portaient sur les colonnes brutes, alors que la recherche filtre
sur `lower(translate(…))` : inutilisables, avec `translate` recalculé sur chaque ligne (≈ 0,3 ms par
séquence). Les compteurs des onglets chargeaient et sérialisaient tous les outils et médias, avec une
requête par média pour ses thématiques (jusqu’à 438 requêtes SQL par recherche).

Changements :
- migration `0013_index_recherche_replie` : colonnes générées stockées `recherche` (animation, séquence,
  outil facilitateur, média) et `animation.recherche_liste` (titre, description, objectifs : recherche des
  listes), contenant le texte replié des champs séparés par une espace, chacune avec un index GIN
  trigramme ; suppression des 9 index sur colonnes brutes. Les requêtes comparent le motif à ces colonnes
  (`search.contains`) au lieu de replier chaque champ. Les libellés du thésaurus et l’extension des
  fichiers restent repliés à la volée (textes courts).
- l’expression est définie une fois (`search.searchable`) ; le test du schéma vérifie que le SQL figé de
  la migration reste identique à celui des modèles. Modifier les champs recherchés ou `fold` exige une
  nouvelle migration.
- compteurs de `/search` en `SELECT count(*)` ; thématiques des médias préchargées (`selectinload`) ;
  seule la page demandée est sérialisée (`paginate(items, dump)`) pour `/media`, `/outils` et `/search`.
- SQLite (tests) : `search.install(engine)` doit précéder `create_all`, les colonnes générées utilisant `fold`.

Validation : 47 tests backend et 25 tests d’installation réussis (le test
`test_frozen_migration_matches_models`, en échec avant ce changement, passe). Mesure sur la base locale
avec la migration appliquée dans une transaction annulée : 30 à 86 ms par recherche (6 à 12 requêtes),
contre 310 à 1 420 ms avant, totaux identiques. Migration : environ 0,5 s.
Migration appliquée sur la base locale le 27 novembre 2026 (`alembic upgrade head`, colonnes remplies et
index présents, recherches mesurées entre 31 et 95 ms). Reste à faire : l’appliquer en production.

## Autocomplétion de la médiathèque du PNC — 27 novembre 2026

Constat : « bla » et « blair » proposaient le blaireau, mais pas « blai ». `taxref/allnamebylist` cherche
aussi dans les noms d’auteurs (*Blainville*, *Blair*) sans trier par pertinence. La limite de 100
candidats coupait donc le blaireau (176e résultat sur 590 pour « blai »). Ensuite, seuls les candidats
illustrés étaient gardés, et chacun était vérifié par un appel `tmedias/bycdref`.

Changements (`animmalle/taxhub.py`) :
- tous les résultats Taxref sont demandés (`MAX_CANDIDATES` = 20 000 ; environ 2 Mo pour « bla ») ;
- on écarte les taxons dont ni le nom vernaculaire ni `lb_nom` ne contient la saisie (correspondance sur
  l’auteur seul) ;
- les taxons illustrés viennent de la liste globale `tmedias/` (environ 5 Mo, 5 600 taxons), gardée en
  mémoire 24 heures (`_ILLUSTRATED_SECONDS`), avec les taxons déjà enregistrés dans `taxon_media` ;
- si cette liste n’a jamais pu être lue, on revient à l’ancienne vérification taxon par taxon, limitée
  aux 100 premiers candidats triés ;
- au plus 50 suggestions (`MAX_RESULTS`), après le tri existant.

Validation : 48 tests backend réussis, dont le nouveau `test_taxhub_search_uses_media_list`. Appel réel à
TaxHub hors Flask (base simulée) : « blai » et « blair » renvoient le blaireau (0,2 à 0,3 s), « bla »
50 suggestions dont le blaireau (1,4 s avec le premier téléchargement de `tmedias/`).

## Autocomplétion TaxHub simplifiée — 7 décembre 2026

TaxHub accepte `have_media=true` (tiret bas : avec un tiret, le paramètre est ignoré sans erreur) (seuls les taxons ayant au moins un média) et `id_list=50003` (taxons du
parc national). `taxhub.search_taxa` les envoie désormais à `taxref/allnamebylist` ; il reste le filtre
sur le nom (écarte les correspondances par auteur), le regroupement par `cd_ref` et le tri.

Supprimés : la liste `tmedias/` en mémoire, la vérification taxon par taxon, le modèle `TaxonMedia` et la
table `taxon_media` (migration `0015_suppression_taxon_media`, réversible). Les paragraphes ci-dessus sur
ce cache sont donc périmés. À faire en production : `alembic upgrade head`.

Validation : 137 tests backend réussis, `ruff check` sans erreur. Aucun appel réel à TaxHub n’a été fait.

## Sécurité — chantier 1 : XSS stocké (8 décembre 2026)

Constat : le HTML n’était nettoyé qu’à l’entrée ; les champs riches déjà en base (dump historique, insertion
hors API) étaient renvoyés bruts et injectés par le frontend avec `v-html`.

Changements :
- `schemas.sanitize_rich` nettoie un champ riche stocké ; `RichText._serialize` l’applique à toute sortie
  (animations, séquences, médias, outils). Critère identique à `toRichHtml` du frontend (`HTML_TAG`) : sans
  balise reconnue, le texte est du texte brut que le frontend échappe lui-même, il reste donc inchangé (pas de
  double échappement) ; avec balise, nh3 réduit le HTML. La fonction est idempotente.
  Si le frontend change sa détection de balises, `HTML_TAG` doit suivre.
- Commande de nettoyage des données existantes, **non lancée automatiquement** :
  `PYTHONPATH=backend .venv/bin/python -m animmalle.cleanup` (simulation : compte les lignes concernées par
  table), puis `… -m animmalle.cleanup --apply` après sauvegarde de la base. Avant/après : relancer la
  simulation, elle doit afficher 0 partout. Les colonnes `recherche*` se recalculent seules.
- `commentaire` et `lieu` restent du texte brut, affichés par interpolation `{{ }}` (vérifié) : aucun nettoyage.

À signaler au frontend (non modifié) : `toRichHtml` devrait aussi nettoyer côté client (défense en profondeur).

Validation : `tests/test_sanitization.py` (lignes piégées insérées en base : `<script>`, `onerror`,
`javascript:`, `style` interdit ; `/api/animations/<id>`, `/api/sequences`, `/api/media/<id>`,
`/api/outils/<id>` ; texte brut inchangé ; commande en simulation puis appliquée, sur base de test) ;
le test échoue sans le correctif. 140 tests backend réussis (SQLite jetable), `ruff check` et
`ruff format --check` sans erreur. Aucune commande de nettoyage lancée sur une base réelle.

## Sécurité — chantier 2 : déni de service par conversions lourdes (8 décembre 2026)

Constat : aperçus bureautiques reconvertis par LibreOffice à chaque requête, export ZIP construit en mémoire avec
lecture intégrale des médias, délais d’outils supérieurs au délai Gunicorn, transcodages et conversions sans
plafond de concurrence.

Changements (`files/limits.py`, `files/tools.py`, `files/previews.py`, `kit/archive.py`) :
- **Cache des aperçus** : le PDF d’un document bureautique est converti une fois puis relu depuis
  `<vignettes>/apercus/` (clé : nom + taille + mtime, comme les vignettes).
- **Concurrence** : chaque outil externe (LibreOffice, ffmpeg, ffprobe, pdftoppm) prend l’un des
  `backend.max_conversions` créneaux (`flock` sur `<vignettes>/verrous/`, partagés entre processus Gunicorn, libérés
  par le système en cas de mort du processus). Après 2 s d’attente, 503 « réessayez ». Transcodages en arrière-plan
  limités à `backend.max_transcodes` (fichiers `.part` non périmés).
- **Délais** : chaque outil est plafonné par `backend.conversion_timeout` (strictement inférieur à
  `gunicorn.timeout`, contrôlé au chargement ; défaut `min(45, gunicorn.timeout - 5)`), et chaque requête dispose d’un
  budget global de 80 % de `gunicorn.timeout` pour ses outils (`before_request`). `odt_to_pdf(120)` n’est plus
  possible : tous les délais passent par `run_tool`.
- **Export** : ZIP écrit dans un `SpooledTemporaryFile` (disque au-delà de 8 Mio, fermé à l’envoi), empreintes SHA-1
  lues par blocs, plafond `backend.max_export_mb` sur la taille des médias (422 « Kit trop volumineux »). Les
  vignettes, facultatives, ne consomment que la moitié du budget de temps : le reste est réservé au PDF/DOCX.
- **Caches** : purge LRU (mtime, rafraîchi à chaque lecture) au-delà de `backend.cache_max_mb`.

Nouveaux paramètres YAML (tous facultatifs, valeurs par défaut ci-dessus, ajoutés à l’exemple) :
`conversion_timeout`, `max_conversions` (2), `max_transcodes` (2), `max_export_mb` (512), `cache_max_mb` (2048).
Aucune migration ni action d’exploitation autre que l’ajustement éventuel du YAML.

Non fait : la limitation du débit par utilisateur des routes coûteuses (point 6) dépend du limiteur du
chantier 4 ; elle y sera branchée. Les requêtes qui chargent toutes les lignes (`/stats`, `/search`, voisins) n’ont
pas été modifiées.

Validation : `tests/test_limites.py` (12 tests : validation de la configuration, plafond de délai, budget de
requête, aperçu servi du cache au 2ᵉ appel sans relancer LibreOffice, créneaux saturés → 503 sans lancer l’outil,
transcodages limités, purge LRU, export en fichier temporaire, dédoublonnage, plafond d’export, PDF sous le délai
Gunicorn). 152 tests backend réussis avec `-W error::ResourceWarning`, 25 tests installation réussis,
`ruff check` et `ruff format` sans erreur. Outils externes simulés ; LibreOffice et ffmpeg réels non exercés.

## Sécurité — chantier 3 : traitement de fichiers non fiables (8 décembre 2026)

Constat : les fichiers téléversés par tout utilisateur authentifié étaient passés à ffmpeg, ffprobe, LibreOffice et
pdftoppm avec les droits du backend (qui lit le YAML : mots de passe, `secret_key`), et seule l’extension était
contrôlée. ffmpeg détecte le format par le contenu : une playlist HLS/concat nommée `.mp4` pouvait lire des fichiers
locaux ou ouvrir des connexions réseau.

Changements :
- **Contrôle du contenu à l’upload** (`files/storage.py:content_matches`, appelé par `store_upload`, donc aussi pour
  les médias importés de TaxHub) : PDF (`%PDF-`), images (Pillow décode et le format correspond à l’extension),
  OOXML/ODF/ZIP (structure d’archive), OLE (`doc`/`xls`/`ppt`), RTF, MP4/M4V/MOV (boîte `ftyp`…), AVI (`RIFF…AVI `),
  WMA/WMV (en-tête ASF), MP3. Incohérence → 422 « Le contenu du fichier ne correspond pas à son extension. »
  Une extension sans règle (ajoutée au YAML) n’est pas contrôlée. Le fichier temporaire est supprimé.
- **ffmpeg/ffprobe** (`files/previews.py:ffmpeg_input`) : `-protocol_whitelist file` et
  `-format_whitelist <démultiplexeurs de l’extension>` (ex. `avi`, `asf`, `mov,mp4,m4a,3gp,3g2,mj2`) ; liste par
  défaut sans `hls` ni `concat`. Mêmes options dans les scripts de transcodage. Options vérifiées avec
  ffmpeg 5.1.9 (Debian 12), où elles existent bien (`ffmpeg -h full`).
- **Bac à sable** (`files/sandbox.py`, appliqué par `run_tool` et par le transcodage en arrière-plan) : si `bwrap`
  (bubblewrap) est installé, chaque outil s’exécute sans réseau (`--unshare-all`), avec un environnement vide, un
  système de fichiers réduit à `/usr`, aux liens `/bin`/`/lib*` et à quelques fichiers de `/etc` (polices,
  `ld.so.cache`, `passwd`…), le fichier source en lecture seule et **un seul dossier de travail en écriture**.
  Le YAML, les uploads et le reste du disque ne sont pas visibles. En plus, avec ou sans `bwrap` : `RLIMIT_CPU`
  (délai de l’outil), `RLIMIT_AS` (`backend.sandbox_memory_mb`), `RLIMIT_FSIZE` (2 Gio) et pas de fichier `core`.
- Aucun utilisateur système dédié n’est exigé : le bac à sable le remplace pour l’accès au YAML.

Nouveaux paramètres YAML (exemple mis à jour) : `backend.sandbox` (`auto` par défaut : `bwrap` s’il est présent,
sinon avertissement unique dans le journal et exécution sans isolation ; `bwrap` : obligatoire, les conversions
échouent sinon ; `none`), `backend.sandbox_memory_mb` (4096).

**Actions d’exploitation** :
- installer `bubblewrap` sur le serveur de production (`apt install bubblewrap`) et mettre `sandbox: bwrap` pour
  refuser tout traitement non isolé ; vérifier que les espaces de noms utilisateur non privilégiés sont autorisés
  (`sysctl kernel.unprivileged_userns_clone`, AppArmor sur Ubuntu ≥ 23.10) ;
- `installation/config_principal.yaml` en 600, propriétaire du seul compte du backend ; les outils ne tournent
  jamais sous un autre compte, mais ne voient pas ce fichier dans le bac à sable ;
- LibreOffice a besoin d’un profil inscriptible : il est créé dans le dossier de travail temporaire de chaque
  conversion, jamais dans le `HOME` du compte.

Limites connues : sans `bwrap` (mode `none` ou absent), seule la liste blanche ffmpeg et les limites de ressources
protègent ; les liens externes d’un document bureautique ne sont bloqués que par l’absence de réseau du bac à sable.
`RLIMIT_AS` est un plafond par processus, pas par groupe ; `preexec_fn` est utilisé (Gunicorn en workers synchrones,
sans fil d’exécution concurrent dans le worker).

Validation : `tests/test_isolation.py` (19 tests : playlist `#EXTM3U` déguisée en `.mp4`/`.avi`/`.wma`/`.mp3`
refusée, incohérences extension/contenu refusées, fichiers valides acceptés, options de liste blanche présentes dans
ffprobe et les scripts de transcodage, commande `bwrap` sans réseau ni YAML, repli `auto` et échec `bwrap`
obligatoire, limites de ressources, paramètres invalides ; et, exécutés réellement : `bwrap` masque le YAML, le
fichier source est en lecture seule, le réseau de l’hôte est inaccessible, ffprobe refuse une playlist locale sans
en divulguer le contenu). Vérification manuelle réelle sous `bwrap` avec les limites : ffmpeg (vignette), ffprobe,
LibreOffice (conversion en PDF) et pdftoppm fonctionnent. 171 tests backend réussis, `ruff check` et `ruff format`
sans erreur. Les tests existants envoient désormais des contenus valides (`tests/base.py:sample`).

## Sécurité — chantier 4 : limitation des tentatives de connexion (8 décembre 2026)

Constat : `POST /api/auth/login` n'avait aucun plafond (force brute des mots de passe locaux ; verrouillage de comptes
AD par un tiers en mode LDAP), et rien ne bornait les requêtes coûteuses d'un même compte.

Changements :
- **Limiteur applicatif** (`animmalle/ratelimit.py`), partagé entre les workers Gunicorn via la nouvelle table
  `tentative_connexion` (migration `0016_tentative_connexion`, ajoutée à `APPLICATION_TABLES`). Fenêtre glissante :
  chaque échec est enregistré pour l'**IP cliente** et pour le **login normalisé** (espaces, casse ; seule une
  empreinte SHA-256 tronquée est stockée). Au-delà du seuil : **429** avec `Retry-After`, avant toute vérification du
  mot de passe (le bon mot de passe est donc aussi refusé pendant le blocage) ; message identique que le login existe
  ou non, et réponse 401 identique pour login inconnu / mot de passe faux. Une connexion réussie remet à zéro le
  compteur du login (pas celui de l'IP). Les lignes périmées sont purgées à chaque échec.
- **Journal** : `Échec de connexion (ip …, login <8 car. de l'empreinte>)` ; ni login ni mot de passe.
- **OIDC** : `/api/auth/oidc/callback` vérifie le quota de l'IP et compte les refus (jeton invalide, aucun compte).
- **Routes coûteuses** (aperçus convertis `…/preview`, kits ZIP `…/download`) : `throttle_heavy()`, quota par compte et
  par minute. Les vignettes (en cache, ouvertes en rafale par les galeries) et les téléchargements simples ne sont
  pas limités.
- **Nginx** (`installation/lib/deploy.py`, généré, non déployé) : zone `limit_req_zone … animmalle_auth` (60 r/min par
  adresse du pair direct) et `location /api/auth/` avec `limit_req burst=10 nodelay` renvoyant 429.

Nouveaux paramètres YAML (`backend`, exemple mis à jour) : `login_attempts_per_login` (5), `login_attempts_per_ip`
(20), `login_window_minutes` (15), `heavy_requests_per_minute` (30).

**Actions d'exploitation** :
- appliquer la migration (`0016`) avant de redémarrer le backend ;
- **mettre `proxy.x_for: 1` derrière Nginx** : sinon l'IP vue par Flask est celle de Nginx, et les 20 échecs par IP
  bloquent tous les utilisateurs ensemble ; avec un proxy amont supplémentaire, compter ses relais ;
- derrière un proxy institutionnel unique, Nginx voit une seule adresse : la zone `animmalle_auth` est volontairement
  large, la limitation fine reste celle du backend ; relever `login_attempts_per_ip` si un réseau partagé (NAT) pose problème ;
- régénérer puis recharger la configuration Nginx pour activer la zone.

Limites connues : le compteur par login permet à un tiers de bloquer temporairement la connexion d'un agent en
échouant 5 fois (compromis assumé, durée bornée par la fenêtre) ; les routes `password/forgot` et `password/reset`
ne sont pas comptées (jetons de 256 bits, envoi de mail déjà espacé).

Validation : `tests/test_ratelimit.py` (15 tests : blocage après 5 échecs avec `Retry-After`, compteurs indépendants
par login, normalisation du login, quota par IP, reprise après expiration de la fenêtre, remise à zéro après succès,
réponses indiscernables login inconnu / mot de passe faux, journal sans secret, clés sans login en clair, purge,
comptes extérieurs, callback OIDC, routes coûteuses par compte, validation et valeurs par défaut des paramètres) ;
`installation/tests/test_deploy.py` contrôle la zone Nginx. 186 tests backend et 27 tests installation réussis,
`ruff check` et `ruff format` sans erreur. Non exercé : PostgreSQL réel (migration `0016` non appliquée) et Nginx réel.

## Sécurité — chantier 5 : droits fondés sur le compte et non sur le nom (8 décembre 2026)

Constat : la propriété d'une animation et d'un commentaire reposait sur `auteurs == g.user['name']` ; le nom
(`cn` LDAP) n'est pas unique et peut changer, d'où des droits partagés entre homonymes ou perdus après un renommage.

Adaptation au code actuel : la session porte déjà l'identifiant du compte (`utilisateur.id`, table de la migration
`0014`) ; c'est donc cette clé étrangère qui sert d'identifiant stable, plutôt qu'un `auteur_login` texte.

Changements :
- **Migration `0017_auteur_compte`** : colonne `fk_auteur_id` (nullable, FK `utilisateur.id` `ON DELETE SET NULL`,
  indexée) sur `animation` et `commentaire`. Les lignes existantes restent à `NULL` ; rien n'est modifié par la migration.
  `installation/lib/restore.py` (`ADDED`) sait que le dump historique n'a pas cette colonne.
- **Contrôles d'accès** (`services/droits.py`) : `is_author` / `authored_by_me` utilisent `fk_auteur_id` quand il est
  renseigné ; sinon (lignes historiques) ils retombent sur le nom. Appliqué à la visibilité des brouillons, à la
  modification, à la suppression des commentaires, à « mes animations » (`/home`) et à la notification
  de commentaire (`accounts.author_emails` : adresse du compte auteur).
- **Création** : animations et commentaires enregistrent le compte connecté.
- **Renommage** (compte extérieur modifié, ou nom changé dans l'annuaire à la connexion) : le nom affiché des lignes
  rattachées suit toujours ; les lignes historiques ne suivent que si aucun autre compte ne porte l'ancien nom.
  Un changement de nom dans l'annuaire ne fait donc plus perdre l'accès.
- **Homonymes en LDAP/OIDC** : `sync_directory` refuse la connexion (403 « Votre nom est porté par plusieurs comptes »,
  alerte dans le journal) si un autre compte porte le même nom **et** que des lignes historiques non rattachées portent
  encore ce nom. Sans ligne historique concernée, les homonymes se connectent normalement et sont distingués par le compte.
- **`PUT /api/animations/<id>/author`** : n'accepte plus une chaîne libre. Corps : `{"utilisateur_id": n}` (recommandé)
  ou `{"auteurs": "nom exact"}` résolu vers **un seul** compte existant ; 422 si le nom est inconnu (la personne ne s'est
  jamais connectée) ou ambigu, ou si les deux champs/aucun sont fournis.

**Rattachement des lignes historiques** (non exécuté automatiquement) :
`PYTHONPATH=backend .venv/bin/python -m animmalle.auteurs` (simulation) puis `--apply`, **après sauvegarde de la base**.
Chaque ligne sans compte est rattachée au compte qui porte exactement son nom, uniquement s'il est unique ; les noms
sans compte (personnes jamais connectées : à relancer plus tard) et les noms portés par plusieurs comptes sont listés
et laissés intacts. Tant qu'une ligne n'est pas rattachée, le repli sur le nom s'applique.

**Actions d'exploitation** : appliquer la migration `0017` ; lancer la simulation du rattachement après les premières
connexions des agents, puis `--apply`. Le frontend (`AuthorCombobox`, `ReassignDialog`) envoie encore `auteurs` (nom) :
cela fonctionne tant que le nom désigne un compte unique ; à terme, lui faire envoyer `utilisateur_id` (liste des comptes).
`DELETE /api/accounts/<id>` remet à `NULL` les rattachements du compte supprimé (retour au nom pour ses lignes).

Limites connues : `/api/authors` et `/api/users` renvoient toujours des noms (chantier 10) ; un compte supprimé dont
le nom est repris par une autre personne hérite de ses lignes tant qu'elles ne sont pas réattribuées.

Validation : `tests/test_auteurs.py` (7 tests : compte enregistré à la création, homonyme sans lecture/modification/
suppression, repli sur le nom des lignes historiques et refus de connexion de l'homonyme, commande de rattachement
en simulation/application sans attribution au hasard, renommage annuaire sans perte d'accès, changement d'auteur par
identifiant ou nom, notification vers le bon compte) ; `test_schema` rejoue la migration `0017` contre les modèles.
193 tests backend et 27 tests installation réussis, `ruff check` et `ruff format --check` sans erreur.
Non exercé : PostgreSQL réel (migration `0017` et `ALTER` non appliqués) et frontend.

## Sécurité — chantier 6 : sessions révocables et privilèges relus (8 décembre 2026)

Constat : la session est un cookie signé côté client ; `logout` ne le rendait pas invalide (un cookie volé restait
utilisable), la session glissait sans limite, et les groupes (droits du thésaurus) restaient figés jusqu'à la reconnexion.
Déjà en place avant ce chantier : le rôle est relu en base à chaque requête, et `version_session` ferme toutes les
sessions d'un compte au changement de mot de passe.

Choix : cookie signé conservé, complété d'une **liste de révocation** en base (plus simple que des sessions serveur :
une seule table, une lecture par clé primaire, aucune migration des cookies existants hors reconnexion).

Changements :
- **Session** : identifiant aléatoire `sid`, `auth_time`, `login` (annuaire) et `checked` en plus de l'utilisateur.
- **Durée absolue** `backend.session_absolute_hours` (défaut 168, au moins `session_hours`) : au-delà, 401, même si la session est active.
  `session_hours` reste la durée d'inactivité (cookie glissant).
- **Révocation** : `POST /api/auth/logout` inscrit le `sid` dans la nouvelle table `session_revoquee` (migration `0018`)
  jusqu'à la fin de sa durée absolue, puis purge les lignes périmées. Seule la session fermée est révoquée, pas celles
  du même compte sur d'autres appareils. Le jeton CSRF est vidé avec la session ; un nouveau est créé à la requête suivante.
- **Groupes** : toutes les `backend.groups_revalidate_minutes` (défaut 15), `lookup_user` relit le compte de l'annuaire
  (comptes de l'annuaire/OIDC ; en LDAP, uniquement si `service_bind_dn` est configuré). Groupes modifiés : droits
  recalculés ; compte disparu : session fermée ; annuaire en panne : groupes de la session conservés (journalisé), la
  durée absolue reste la limite. Les comptes extérieurs n'ont pas de groupes.

**Actions d'exploitation** : appliquer la migration `0018` ; ajouter les deux paramètres au YAML (valeurs par défaut sinon).
Les sessions ouvertes avant le déploiement n'ont pas `sid` : elles sont refusées une fois, chacun se reconnecte.

Validation : `tests/test_sessions.py` (9 tests : cookie rejoué après logout → 401, autres sessions du compte intactes,
durée absolue, ancienne session sans `sid`, purge des lignes périmées, groupes retirés après revalidation, compte
supprimé de l'annuaire, panne d'annuaire, validation de la configuration). 202 tests backend et installation réussis,
`ruff check`/`ruff format --check` sans erreur. Non exercé : PostgreSQL réel (migration `0018`), LDAP réel.

## Sécurité — chantier 7 : durcissement OpenID Connect (8 décembre 2026)

Constat : découverte permise en `http://`, points d'accès du document jamais vérifiés, cache à vie, login tiré de
`preferred_username` avec repli sur `sub`, `id_token` ignoré.

Changements (`animmalle/oidc.py`, `config.validate_oidc`) :
- **HTTPS obligatoire** pour `discovery_url` et les points d'accès (autorisation, jeton, userinfo). Exception de
  développement : `auth.oidc.allow_http: true` n'admet `http://` que vers `localhost`/`127.0.0.1`/`::1`.
- **Document vérifié** : `issuer` identique à `discovery_url` sans `/.well-known/openid-configuration` ; chaque point d'accès
  sur l'origine de `discovery_url` ou dans `auth.oidc.endpoint_origins` (liste d'origines https). Sinon 503. Les
  redirections HTTP sont refusées (le secret client et le code ne partent jamais vers une adresse non vérifiée).
- **Cache de découverte** : une heure par processus ; JSON invalide ou fournisseur injoignable → 503 propre.
- **Claim de login** `auth.oidc.login_claim` (défaut `preferred_username`, comportement historique) **sans repli** sur `sub`.
  Choisir `sub` si le fournisseur laisse l'utilisateur modifier son nom.
- **id_token** : s'il est fourni, `iss`, `aud` (contient `client_id`), `exp` et `sub` (égal à celui du userinfo) sont contrôlés,
  sinon 401. La signature n'est pas vérifiée (jeton reçu en direct par TLS du point d'accès jeton, OIDC Core 3.1.3.7) ;
  aucune dépendance ajoutée. Pas de `nonce` : le flux code + PKCE lie déjà la réponse à la requête ; `state` est contrôlé par le navigateur.

**Actions d'exploitation** : passer `discovery_url` en https ; si l'`issuer` du fournisseur diffère de l'adresse de découverte
(certains fournisseurs), le chantier refusera la connexion : le signaler. Choisir `login_claim` ; ajouter `endpoint_origins`
si les points d'accès sont sur un autre domaine.

Validation : `tests/test_oidc.py` (15 tests : http refusée, localhost avec drapeau, endpoint hors origine, issuer différent, cache expiré,
503 sur document invalide, id_token valide/refusé, claim configurée sans repli). 217 tests backend et installation réussis,
`ruff check` sans erreur. Non exercé : fournisseur OpenID réel.

## Sécurité — chantier 8 : SSRF et amplification via TaxHub (8 décembre 2026)

Constat : l'URL de média renvoyée par TaxHub était téléchargée quel que soit son hôte, avec suivi des redirections,
sans contrôle du type reçu ; chaque recherche interrogeait TaxHub sans cache ni limite de débit.

Changements (`animmalle/taxhub.py`, `config._validate_taxhub`) :
- **Liste blanche d'hôtes** : seul l'hôte de `taxhub.api_url` et ceux de `taxhub.media_hosts` (facultatif, vide par défaut)
  sont acceptés ; les autres médias ne sont plus listés et leur import répond 404. Schéma http/https uniquement, sans identifiants.
- **Adresses publiques** : le nom d'hôte est résolu avant le téléchargement, toute adresse privée, locale ou link-local est refusée (422).
  `taxhub.allow_private_network: true` lève ce contrôle si TaxHub est volontairement interne.
- **Aucune redirection** suivie (API TaxHub comme médias).
- **Type de contenu** vérifié avant `store_upload` : `image/*`, `video/*`, `audio/*` ou `application/pdf`, sinon 422
  (le contrôle extension/contenu du chantier 3 s'applique ensuite).
- **Débit** : le code ne lance plus de requêtes parallèles (la recherche est une requête unique depuis le 7 décembre). Les résultats sont
  mis en cache 5 min par processus (200 entrées) ; une recherche non cachée et un import comptent dans `backend.heavy_requests_per_minute`
  (429 avec `Retry-After`).

**Limite connue** : la résolution DNS est contrôlée juste avant la connexion, pas épinglée ; un DNS malveillant changeant de réponse entre
les deux (rebinding) n'est pas couvert. La liste blanche, limitée à des hôtes de confiance, réduit ce risque.

**Actions d'exploitation** : si les médias sont servis par un autre hôte que l'API TaxHub, l'ajouter à `taxhub.media_hosts`
(sinon plus aucun média ne s'affichera) ; si TaxHub est sur le réseau interne, `allow_private_network: true`.

Validation : `tests/test_media_outils.py::TaxhubSecurityTest` (liste blanche, import hors hôte → 404, adresses privées refusées, option
réseau privé, redirections désactivées, type de contenu, cache et 429, validation de la configuration). 225 tests backend réussis,
`ruff check` sans erreur. Non exercé : TaxHub réel.

## Sécurité — chantier 9 : en-têtes de sécurité (8 décembre 2026)

Constat : seuls `nosniff` et `Cache-Control` étaient posés ; les fichiers téléversés sont servis inline sur l'origine de l'API ;
le gabarit Nginx n'avait ni HSTS, ni protection anti-cadre, ni `server_tokens off`.

Changements :
- `animmalle/headers.py` : toutes les réponses reçoivent `Referrer-Policy: no-referrer` et `Cross-Origin-Resource-Policy: same-site`.
  JSON, erreurs et téléchargements : `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`.
  Fichiers inline (aperçus, vignettes, bannières, pictogrammes) : `default-src 'none'; img-src 'self'; media-src 'self'; object-src 'self';
  style-src 'unsafe-inline'; frame-ancestors <public.frontend_url>` — l'aperçu PDF est encadré (`<iframe>`) par le frontend, d'où cette
  origine plutôt que `'none'`. Aucun `sandbox`, qui casse le lecteur PDF des navigateurs.
- `animmalle/api/delivery.py`, `banners.py`, `thesaurus.py` : nom explicite et neutre (`Content-Disposition: inline; filename=…`),
  plus de nom de fichier interne (empreinte) exposé.
- `installation/lib/deploy.py` (gabarit Nginx) : `server_tokens off` ; `Strict-Transport-Security` si l'origine publique est en HTTPS ;
  sur les pages du frontend, `X-Frame-Options` et `frame-ancestors` (`DENY`/`'none'`, ou `SAMEORIGIN`/`'self'` quand frontend et API
  partagent le nom d'hôte, sinon l'aperçu PDF serait bloqué). Les en-têtes de l'API restent ceux du backend (pas de doublon).

**Action d'exploitation** : régénérer et recharger la configuration Nginx ; le HSTS est mis en cache un an par les navigateurs
(ne le garder qu'une fois le HTTPS définitif).
**Limites** : `Cross-Origin-Resource-Policy: same-site` suppose frontend et API sur le même site (sous-domaines d'un même domaine) ;
sur deux domaines distincts, les images/médias inclus par balise seraient bloquées. **Non exercé** : affichage réel du PDF, de l'audio
et de la vidéo sous Firefox/Chrome avec cette CSP (à vérifier à la main avant mise en production) ; Nginx n'a pas été relancé.

Validation : `tests/test_entetes.py` (JSON, erreur, vignette et aperçu inline, téléchargement) et `test_deploy.py::test_security_headers` ;
suites backend (229) et installation (28) réussies.

## Sécurité — chantier 10 : fuites d’information mineures (8 décembre 2026)

- `GET /api/authors` ne renvoie plus que les auteurs des animations visibles par l’utilisateur
  (`visible_animations()`) : le nom de l’auteur d’un brouillon privé n’est plus divulgué aux autres comptes.
  `GET /api/users` réutilise cette liste en repli (annuaire indisponible), donc le filtre s’y applique aussi.
- `GET /api/users` (parcours de l’annuaire) est réservé aux administrateurs (`require_admin()`). Seul
  `ReassignDialog.vue` (changement d’auteur, réservé aux administrateurs) l’appelle ; aucun changement frontend.
- `GET /api/stats` : inchangé. Les courbes d’animations et les classements sont déjà filtrés par
  `visible_animations()` ; restent les compteurs agrégés (connexions, médias, outils), visibles de tout
  utilisateur connecté. Restreindre à `require_admin()` attend la décision de l’utilisateur.
- `GET /api/health` : inchangé. Action d’exploitation éventuelle : restreindre par `allow` Nginx en production.

Vérifications exécutées : `test_recherche_api` et `test_auth_api` (20 tests) réussis, dont le nouveau
`test_authors_and_users_do_not_leak` ; suite complète ci-dessous.

## Sécurité — chantier 11 : énumération de comptes par temps de réponse (8 décembre 2026)

Constat : en mode local, `check_password_hash` n’était appelé que si le login existait ; la différence de durée
révélait les logins valides.

Correctif (`auth._local_user`) : tous les comptes sont toujours parcourus (comparaison `secrets.compare_digest`,
sans sortie anticipée) et un seul hachage est vérifié par tentative, un hachage factice (`_dummy_hash`, produit
une fois par processus avec la méthode par défaut de werkzeug) tenant lieu de référence si le login est inconnu.
`lookup_user` (OpenID, sans mot de passe) ne calcule aucun hachage. Aucun nouveau paramètre, aucune migration.
Les comptes extérieurs (`accounts.check_external`) et le mode LDAP (liaison à l’annuaire) ne sont pas concernés ;
le plafond de tentatives du chantier 4 limite en outre l’exploitation.

Vérifications exécutées : nouveau `test_local_password_hash_checked_once_whether_login_exists_or_not` ; suite
complète `PYTHONPATH=backend .venv/bin/python -m unittest discover -s backend/tests` : 231 tests réussis,
`ruff check` et `ruff format` sans erreur. Non mesuré : écarts de temps réels (test par appels, pas par chronométrage).

## Sécurité — chantier 12 : pictogrammes (8 décembre 2026)

Constat : le PNG d’un terme porte le nom de son libellé dans `backend/pictograms/`, qui contient aussi `favicon.png`
et `user_logo.png` ; un terme « favicon » permettait de les remplacer ou de les supprimer, et un libellé avec octet
nul provoquait une `ValueError` (500).

Correctif : `files.label_error` refuse caractères de contrôle, `/`, `\`, noms commençant par `.` et noms réservés
(`favicon`, `user_logo`, sans tenir compte de la casse). Il est appliqué par `ThesaurusSchema.label` (422 à la
création et au renommage) et, en défense en profondeur, par `pictogram_path` (422, `ValueError` attrapée) et
`rename_pictogram` (un terme historique nommé « favicon » ne déplace plus l’image système). Les termes existants
au libellé désormais refusé restent lisibles mais sans pictogramme. Aucun paramètre, aucune migration, images
système laissées en place.

Vérifications exécutées : nouveau `test_thesaurus_label_cannot_hit_system_images_or_break_paths` ; test existant
`test_pictogram_upload_replace_rename_delete` adapté (le libellé `a/b` est désormais refusé) ; suite complète :
232 tests réussis, `ruff check` et `ruff format` sans erreur.

## Sécurité — chantier 13 : configuration LDAP et dépendances (8 décembre 2026)

Constat : `ssl: false` avec `start_tls: false` envoyait les mots de passe des agents en clair ; des secrets vides,
très courts ou laissés à l’exemple (`REMPLACER`) étaient acceptés.

Correctif (`config.py`) :
- cette combinaison LDAP est refusée au démarrage, sauf `auth.ldap.allow_plaintext: true` (nouveau booléen,
  développement uniquement, `false` par défaut) qui journalise un avertissement ;
- `postgresql.password`, `auth.ldap.service_password` (si renseigné) et `auth.oidc.client_secret` : 8 caractères
  minimum et pas de valeur d’exemple (préfixes `REMPLACER`, `CHANGEME`, `CHANGE_ME`, `CHANGE-ME`, `EXAMPLE`,
  `EXEMPLE`, `PASSWORD`, sans tenir compte de la casse).

Action d’exploitation : une configuration LDAP sans chiffrement existante doit activer `ssl` ou `start_tls`
(recommandé), ou ajouter `allow_plaintext: true` ; vérifier aussi la longueur des trois secrets ci-dessus.

Audit des dépendances : `pip-audit` (outil de développement, dans `requirements-dev.txt`, absent de la production) :
`.venv/bin/pip-audit -r backend/requirements.txt`. Résultat du 2026-12-08 : *No known vulnerabilities found*,
aucune version modifiée.

Vérifications exécutées : nouveaux tests `test_ldap_plaintext_and_weak_secrets_refused`,
`test_secrets_faibles_ou_d_exemple`, `test_mot_de_passe_postgresql` ; valeurs de test trop courtes allongées ;
suite complète : 235 tests réussis, `ruff check` et `ruff format` sans erreur.
