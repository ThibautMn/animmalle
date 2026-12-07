"""Comptes locaux : droits, comptes extérieurs et liens de définition du mot de passe."""

import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta

from flask import abort, current_app, g
from marshmallow import ValidationError
from sqlalchemy import or_, select, update
from werkzeug.security import check_password_hash, generate_password_hash

from . import notifications, search
from .auth import directory_has
from .models import Animation, Commentaire, Proprietaire, Utilisateur

ADMIN, ANIMATOR, VISITOR = 'administrateur', 'animateur', 'visiteur'
RE_EMAIL = re.compile(r'^[^@\s,;:<>()"\\]+@[^@\s,;:<>()"\\]+\.[^@\s,;:<>()"\\]+$')
INVITATION_HOURS = 72
RESET_HOURS = 2
# Délai minimal entre deux envois demandés par « mot de passe oublié ».
RESEND_DELAY = timedelta(minutes=2)
IN_DIRECTORY = (
    'Cette adresse appartient à un compte de l’annuaire (LDAP) : cette personne se connecte avec ses identifiants.'
)
ALREADY_USED = 'Un compte utilise déjà cette adresse.'


def now():
    """Date UTC sans fuseau, comme les colonnes DateTime."""
    return datetime.now(UTC).replace(tzinfo=None)


def normalize_email(value):
    """Adresse en minuscules, ou None si elle n'est pas valide."""
    value = value.strip().lower() if isinstance(value, str) else ''
    return value if len(value) <= 254 and RE_EMAIL.match(value) else None


def admin_emails():
    """Adresses de tous les comptes administrateurs (désignés ici ou par l'annuaire)."""
    return list(
        g.db.scalars(
            select(Utilisateur.email)
            .where(or_(Utilisateur.admin_annuaire, Utilisateur.role == ADMIN), Utilisateur.email.is_not(None))
            .order_by(Utilisateur.email)
        )
    )


def emails_by_name(nom):
    """Adresses des comptes portant ce nom, par lequel les animations sont attribuées."""
    return list(
        g.db.scalars(
            select(Utilisateur.email)
            .where(Utilisateur.nom == nom, Utilisateur.email.is_not(None))
            .order_by(Utilisateur.email)
        )
    )


def by_email(email):
    return g.db.scalar(select(Utilisateur).where(Utilisateur.email == email))


def external_by_email(value):
    email = normalize_email(value)
    return (
        g.db.scalar(select(Utilisateur).where(Utilisateur.origine == 'externe', Utilisateur.email == email))
        if email
        else None
    )


def effective_role(account):
    return ADMIN if account.admin_annuaire else account.role


def sync_directory(login, info):
    """Crée ou met à jour le compte d'une personne authentifiée par l'annuaire ; animateur à la création."""
    identifiant = login.strip().lower()[:254]
    email = normalize_email(info.get('email'))
    account = g.db.scalar(
        select(Utilisateur).where(Utilisateur.origine == 'annuaire', Utilisateur.identifiant == identifiant)
    )
    holder = by_email(email) if email else None
    if holder is not None and holder.origine == 'externe':
        if account is None:
            # La personne a rejoint l'annuaire : son compte extérieur devient un compte de l'annuaire.
            account = holder
            account.origine, account.identifiant = 'annuaire', identifiant
            account.mot_de_passe = account.jeton_hash = account.jeton_expiration = None
            account.role = ADMIN if account.role == ADMIN else ANIMATOR
        else:
            g.db.execute(
                update(Proprietaire)
                .where(Proprietaire.fk_utilisateur_id == holder.id)
                .values(fk_utilisateur_id=account.id)
            )
            g.db.delete(holder)
            g.db.flush()
        holder = account
    if account is None:
        account = Utilisateur(origine='annuaire', identifiant=identifiant, role=ANIMATOR)
        g.db.add(account)
    account.nom = info['name']
    # Une adresse partagée par deux personnes de l'annuaire reste attachée au premier compte.
    if holder is None or holder is account:
        account.email = email
    admin_groups = current_app.extensions['settings']['auth']['admin_groups']
    account.admin_annuaire = bool(set(info['groups']) & set(admin_groups))
    account.derniere_connexion = now()
    g.db.commit()
    return account


def check_external(account, password):
    if not account.mot_de_passe or not check_password_hash(account.mot_de_passe, password):
        return False
    account.derniere_connexion = now()
    g.db.commit()
    return True


def account_dict(account):
    external = account.origine == 'externe'
    return {
        'id': account.id,
        'identifiant': account.identifiant,
        'nom': account.nom,
        'email': account.email,
        'role': effective_role(account),
        'organisme': 'Extérieur' if external else 'PNC',
        'externe': external,
        # Droit imposé par un groupe de l'annuaire (auth.admin_groups) : non modifiable ici.
        'role_impose': account.admin_annuaire,
        'actif': not external or bool(account.mot_de_passe),
        'soi': account.id == g.account.id,
        'derniere_connexion': account.derniere_connexion,
    }


def email_problem(email, account=None):
    """Motif de refus d'une adresse pour un compte extérieur (`account` : compte modifié), sinon None."""
    holder = by_email(email)
    if holder is not None and (account is None or holder.id != account.id):
        return IN_DIRECTORY if holder.origine == 'annuaire' else ALREADY_USED
    if directory_has('email', email):
        return IN_DIRECTORY
    return None


def check_identity(data, account=None):
    """Valide l'adresse et le nom d'un compte extérieur et renvoie les valeurs normalisées."""
    email = normalize_email(data['email'])
    if not email:
        raise ValidationError({'email': ['Adresse mail invalide.']})
    nom = ' '.join(data['nom'].split())
    if not nom:
        raise ValidationError({'nom': ['Nom requis.']})
    if account is None or account.email != email:
        if problem := email_problem(email, account):
            raise ValidationError({'email': [problem]})
    # Les animations et commentaires sont attribués par le nom : un homonyme prendrait les droits d'un autre.
    if account is None or search.fold(account.nom) != search.fold(nom):
        others = g.db.execute(select(Utilisateur.id, Utilisateur.nom))
        if any(
            search.fold(name) == search.fold(nom) and (account is None or key != account.id) for key, name in others
        ) or directory_has('name', nom):
            raise ValidationError({'nom': ['Ce nom est déjà porté par un autre utilisateur.']})
    return nom, email


def rename(account, nom):
    """Renomme un compte extérieur et lui conserve ses animations et commentaires."""
    old = account.nom
    account.nom = nom
    if old != nom and not g.db.scalar(
        select(Utilisateur.id).where(Utilisateur.nom == old, Utilisateur.id != account.id)
    ):
        g.db.execute(update(Animation).where(Animation.auteurs == old).values(auteurs=nom))
        g.db.execute(update(Commentaire).where(Commentaire.auteur == old).values(auteur=nom))


def send_password_link(account, invitation=False, background=False):
    """Génère un nouveau lien à usage unique, l'enregistre puis l'envoie ; renvoie l'état de l'envoi."""
    if account.origine != 'externe':
        abort(409, description='Le mot de passe de ce compte est géré par l’annuaire.')
    hours = INVITATION_HOURS if invitation else RESET_HOURS
    token = secrets.token_urlsafe(32)
    account.jeton_hash = token_hash(token)
    account.jeton_envoi = now()
    account.jeton_expiration = account.jeton_envoi + timedelta(hours=hours)
    g.db.commit()
    # Le jeton est dans le fragment : le navigateur ne le transmet à aucun journal de serveur web.
    link = current_app.extensions['settings']['public']['frontend_url'].rstrip('/') + '/mot-de-passe#' + token
    subject = '[Animmalle] Votre compte' if invitation else '[Animmalle] Réinitialisation de votre mot de passe'
    intro = (
        'Un compte Anim’Malle vient d’être créé pour vous.'
        if invitation
        else 'La réinitialisation de votre mot de passe Anim’Malle a été demandée.'
    )
    body = (
        f'Bonjour {account.nom},\n\n{intro}\n\n'
        f'Identifiant : {account.email}\n'
        f'Pour choisir votre mot de passe, suivez ce lien, valable {hours} heures et utilisable une seule fois :\n\n'
        f'{link}\n\n'
        'Passé ce délai, utilisez « Mot de passe oublié » sur la page de connexion.\n'
    )
    deliver = notifications.send_later if background else notifications.send
    # En arrière-plan, la durée de la réponse ne révèle pas l'existence du compte.
    return deliver([account.email], subject, body)


def token_hash(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def set_password(token, password):
    """Consomme un lien valide et enregistre le mot de passe ; False si le lien est inconnu ou expiré."""
    changed = g.db.execute(
        update(Utilisateur)
        .where(
            Utilisateur.jeton_hash == token_hash(token),
            Utilisateur.origine == 'externe',
            Utilisateur.jeton_expiration > now(),
        )
        .values(
            mot_de_passe=generate_password_hash(password),
            jeton_hash=None,
            jeton_expiration=None,
            version_session=Utilisateur.version_session + 1,
        )
    )
    g.db.commit()
    return changed.rowcount == 1
