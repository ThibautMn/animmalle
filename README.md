# Anim'Malle

Plateforme de partage d'animations pédagogiques : une pédathèque d'animations
(fiches, séquences, références), une médiathèque, des outils facilitateurs, une
recherche générale et des statistiques d'usage.

Ce dépôt est la **modernisation de l'application historique** (Flask, Peewee,
Jinja et Vue 2, dérivée de [Pedaparc](https://github.com/PnCevennes/Pedaparc-pub)).
Les fonctionnalités et les données sont conservées ; la pile technique est
entièrement renouvelée.

## Pile technique

| Couche | Technologies |
| --- | --- |
| Backend | Python ≥ 3.11, Flask, SQLAlchemy, Alembic, Marshmallow, Gunicorn |
| Base de données | PostgreSQL |
| Frontend | Vue 3, Nuxt 4 (Vite), PrimeVue 4.5.5, Pinia, ofetch |
| Authentification | LDAP, OpenID Connect ou comptes locaux |
| Production | Nginx devant Gunicorn et Nuxt (Nitro), unités systemd |

## Organisation du dépôt

| Dossier | Contenu | Documentation |
| --- | --- | --- |
| [`backend/`](backend/) | API JSON, modèles, migrations, services, exports ODT/PDF/DOCX | [backend/README.md](backend/README.md) |
| [`frontend/`](frontend/) | Interface Nuxt (rendu côté client, serveur Node Nitro) | [frontend/README.md](frontend/README.md) |
| [`installation/`](installation/) | `install.sh`, configuration centrale, restauration des données, génération Nginx/systemd | [installation/README.md](installation/README.md) |

`ancien_animalle/` (application historique, référence uniquement) est ignoré
par Git.

## Fonctionnalités

- **Pédathèque** : création, validation (brouillon → à valider → validée),
  commentaires, filtres, pertinence, impression et export en kit (ZIP/ODT).
- **Médiathèque et outils facilitateurs** : import de fichiers, aperçus
  (images, sons, vidéos, PDF), recherche par types et thèmes, intégration
  TaxHub.
- **Pages d'outils** en Markdown, avec nettoyage du HTML côté serveur.
- **Administration** : catégories, mots-clés, droits, bannières, statistiques.
- **Sécurité** : sessions révocables, limitation des tentatives de connexion,
  en-têtes de sécurité, protection XSS/SSRF, traitement de fichiers en bac à
  sable (`bubblewrap`).

## Configuration

Toute la configuration est dans un fichier unique, lu directement par le
backend et par Nuxt (côté serveur uniquement) :

```sh
cp installation/config_principal.example.yaml installation/config_principal.yaml
chmod 600 installation/config_principal.yaml
```

Renseigner la connexion PostgreSQL, la clé secrète, les adresses publiques du
frontend et de l'API (distinctes ou identiques), l'authentification et la
topologie Nginx/proxy. Chaque clé est commentée dans l'exemple.

> Le fichier réel contient des secrets : il est exclu de Git et ne doit jamais
> être publié. Il en va de même pour `installation/dump_bdd/`, les uploads et
> les logs.

## Installation

Le script `installation/install.sh` procède par phases explicites, sans action
par défaut. Il est relançable et ne supprime ni n'écrase de données. Ne pas le
lancer avec `sudo` : il le demande lui-même quand nécessaire. Systèmes pris en
charge : Debian 12/13 et Ubuntu 24.04.

```sh
./installation/install.sh check          # contrôle en lecture seule
./installation/install.sh dependencies   # paquets système, venv, dépendances backend
./installation/install.sh frontend       # Node (nvm), npm ci, tests, build Nuxt
./installation/install.sh schema         # base PostgreSQL + migrations Alembic
./installation/install.sh restore        # import du dump, base vide uniquement
./installation/install.sh deploy         # Nginx, systemd, vérifications
./installation/install.sh all            # enchaîne l'ensemble
```

Les autres phases (`node`, `data`, `prepare`, `test`, `audit`) et la
description détaillée des topologies de proxy sont dans
[installation/README.md](installation/README.md).

## Développement et tests

Depuis la racine, dans le venv du projet (`.venv/`) :

```sh
# Backend et installateur
PYTHONPATH=backend .venv/bin/python -m unittest discover -s backend/tests -v
.venv/bin/python -m unittest discover -s installation/tests -v

# Frontend (depuis frontend/)
npm ci
npm test
npm run build
npm run test:browser    # Playwright, nécessite Chromium
npm run dev             # serveur de développement
```

Le schéma est géré exclusivement par Alembic (`backend/migrations/`), jamais
par `create_all()`.

## Reprise des données historiques

`./installation/install.sh restore` convertit un dump MariaDB de l'ancienne
application vers PostgreSQL, sans exécuter le SQL source. Il n'agit que sur une
base sans données métier. L'étude du schéma historique est dans
[backend/docs/reprise_historique.md](backend/docs/reprise_historique.md).

## Licence

L'application historique est publiée sous licence
[GNU AGPL v3](ancien_animalle/LICENSE). Le dépôt ne contient pas encore de
fichier de licence à sa racine : à confirmer avant diffusion.
