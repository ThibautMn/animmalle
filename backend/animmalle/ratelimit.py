"""Limitation de débit partagée entre les processus Gunicorn, fondée sur la table `tentative_connexion`.

- connexion : les échecs sont comptés par login normalisé (empreinte, jamais le login en clair) et par adresse IP
  sur une fenêtre glissante ; au-delà des seuils, 429 avec `Retry-After`, quel que soit l'existence du login ;
- routes coûteuses (aperçus, kits ZIP) : nombre de requêtes par compte et par minute.
L'adresse IP est `request.remote_addr`, corrigée par `ProxyFix` : `proxy.x_for` doit valoir 1 derrière Nginx.
"""

import hashlib
import math
from datetime import timedelta

from flask import current_app, g, request
from sqlalchemy import delete, select
from werkzeug.exceptions import TooManyRequests

from .accounts import now
from .models import TentativeConnexion

HEAVY_WINDOW = timedelta(minutes=1)


def settings():
    """Section `backend` de la configuration.

    Retourne :
        le dictionnaire de la section.
    """
    return current_app.extensions['settings']['backend']


def client_ip():
    """Adresse IP du client, corrigée par `ProxyFix`.

    Retourne :
        l'adresse (45 caractères au plus), ou `inconnue`.
    """
    return (request.remote_addr or 'inconnue')[:45]


def ip_key():
    """Clé de limitation d'une adresse IP.

    Retourne :
        `ip:<adresse>`.
    """
    return 'ip:' + client_ip()


def login_key(login):
    """Clé de limitation d'un login : empreinte du login normalisé, jamais le login en clair.

    Paramètres :
        login : identifiant saisi.

    Retourne :
        `login:<empreinte tronquée>`.
    """
    digest = hashlib.sha256(' '.join(login.split()).casefold().encode()).hexdigest()
    return 'login:' + digest[:32]


def _window():
    """Durée de la fenêtre de comptage des échecs de connexion.

    Retourne :
        un `timedelta` (réglage `login_window_minutes`).
    """
    return timedelta(minutes=settings()['login_window_minutes'])


def _recent(key, window):
    """Dates des enregistrements de `key` dans la fenêtre.

    Paramètres :
        key : clé de limitation.
        window : durée de la fenêtre.

    Retourne :
        la liste des dates, de la plus ancienne à la plus récente.
    """
    return list(
        g.db.scalars(
            select(TentativeConnexion.date)
            .where(TentativeConnexion.cle == key, TentativeConnexion.date > now() - window)
            .order_by(TentativeConnexion.date)
        )
    )


def _refuse(dates, limit, window, message):
    """Lève une erreur 429 si la fenêtre contient au moins `limit` événements.

    Paramètres :
        dates : dates des événements récents, triées.
        limit : nombre d'événements à partir duquel on refuse.
        window : durée de la fenêtre.
        message : message d'erreur.

    Retourne :
        rien ; `Retry-After` indique la libération du plus ancien événement utile.
    """
    if len(dates) < limit:
        return
    release = dates[len(dates) - limit] + window - now()
    error = TooManyRequests(description=message)
    error.retry_after = max(1, math.ceil(release.total_seconds()))
    raise error


def check_login(login=None):
    """Refuse (429) si l'IP, ou le login s'il est fourni, a atteint son quota d'échecs récents.

    Paramètres :
        login : identifiant saisi (None = ne contrôler que l'IP).

    Retourne :
        rien.
    """
    cfg, window = settings(), _window()
    message = 'Trop de tentatives de connexion. Réessayez plus tard.'
    _refuse(_recent(ip_key(), window), cfg['login_attempts_per_ip'], window, message)
    if login is not None:
        _refuse(_recent(login_key(login), window), cfg['login_attempts_per_login'], window, message)


def record_failure(login=None):
    """Compte un échec pour l'IP et le login ; journalise l'empreinte tronquée (jamais le mot de passe).

    Paramètres :
        login : identifiant saisi (None = ne compter que l'IP).

    Retourne :
        rien (transaction validée).
    """
    date = now()
    keys = [ip_key()] + ([login_key(login)] if login is not None else [])
    g.db.execute(delete(TentativeConnexion).where(TentativeConnexion.date <= date - _window()))
    g.db.add_all(TentativeConnexion(cle=key, date=date) for key in keys)
    g.db.commit()
    current_app.logger.warning(
        'Échec de connexion (ip %s, login %s).', client_ip(), keys[-1][6:14] if login is not None else '-'
    )


def clear_login(login):
    """Une connexion réussie remet à zéro les échecs de ce login (pas ceux de l'IP).

    Paramètres :
        login : identifiant connecté.

    Retourne :
        rien (transaction validée).
    """
    g.db.execute(delete(TentativeConnexion).where(TentativeConnexion.cle == login_key(login)))
    g.db.commit()


def throttle_heavy():
    """Limite le nombre de requêtes coûteuses par compte et par minute.

    Retourne :
        rien ; erreur 429 si le quota est atteint, sinon la requête est comptée.
    """
    key = f'cout:{g.user["id"]}'
    limit = settings()['heavy_requests_per_minute']
    _refuse(_recent(key, HEAVY_WINDOW), limit, HEAVY_WINDOW, 'Trop de demandes en peu de temps. Réessayez bientôt.')
    g.db.add(TentativeConnexion(cle=key, date=now()))
    g.db.commit()
