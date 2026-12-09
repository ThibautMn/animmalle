"""Comptes locaux : droits, comptes extérieurs et liens de définition du mot de passe."""

import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta

from flask import abort, current_app, g
from marshmallow import ValidationError
from sqlalchemy import and_, exists, or_, select, update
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
    """Date et heure UTC sans fuseau, comme les colonnes DateTime.

    Retourne :
        un `datetime` naïf en UTC.
    """
    return datetime.now(UTC).replace(tzinfo=None)


def normalize_email(value):
    """Normalise une adresse électronique.

    Paramètres :
        value : adresse saisie (toute valeur non textuelle est refusée).

    Retourne :
        l'adresse en minuscules, ou None si elle n'est pas valide.
    """
    value = value.strip().lower() if isinstance(value, str) else ''
    return value if len(value) <= 254 and RE_EMAIL.match(value) else None


def admin_emails():
    """Adresses de tous les comptes administrateurs (désignés ici ou par l'annuaire).

    Retourne :
        la liste triée des adresses renseignées.
    """
    return list(
        g.db.scalars(
            select(Utilisateur.email)
            .where(or_(Utilisateur.admin_annuaire, Utilisateur.role == ADMIN), Utilisateur.email.is_not(None))
            .order_by(Utilisateur.email)
        )
    )


def author_emails(animation):
    """Adresses de l'auteur d'une animation : son compte, sinon (ligne historique) les comptes de ce nom.

    Paramètres :
        animation : animation dont on cherche l'auteur.

    Retourne :
        la liste des adresses (éventuellement vide).
    """
    if animation.fk_auteur_id is not None:
        account = g.db.get(Utilisateur, animation.fk_auteur_id)
        return [account.email] if account is not None and account.email else []
    return emails_by_name(animation.auteurs)


def author_account(data):
    """Compte désigné par `AuthorSchema` ; refuse un nom inconnu ou porté par plusieurs comptes.

    Paramètres :
        data : données validées contenant `utilisateur_id` ou `auteurs` (nom).

    Retourne :
        le compte `Utilisateur` désigné.

    Lève :
        ValidationError si le compte est introuvable ou ambigu.
    """
    if 'utilisateur_id' in data:
        account = g.db.get(Utilisateur, data['utilisateur_id'])
        if account is None:
            raise ValidationError({'utilisateur_id': ['Compte inconnu.']})
        return account
    accounts = list(g.db.scalars(select(Utilisateur).where(Utilisateur.nom == data['auteurs'])))
    if len(accounts) != 1:
        raise ValidationError(
            {
                'auteurs': [
                    'Aucun compte connu ne porte ce nom : la personne doit s’être déjà connectée.'
                    if not accounts
                    else 'Plusieurs comptes portent ce nom : désigner le compte par son identifiant.'
                ]
            }
        )
    return accounts[0]


def emails_by_name(nom):
    """Adresses des comptes portant ce nom, par lequel les animations sont attribuées.

    Paramètres :
        nom : nom d'affichage recherché.

    Retourne :
        la liste triée des adresses renseignées.
    """
    return list(
        g.db.scalars(
            select(Utilisateur.email)
            .where(Utilisateur.nom == nom, Utilisateur.email.is_not(None))
            .order_by(Utilisateur.email)
        )
    )


def by_email(email):
    """Cherche un compte par adresse électronique.

    Paramètres :
        email : adresse déjà normalisée.

    Retourne :
        le compte `Utilisateur`, ou None.
    """
    return g.db.scalar(select(Utilisateur).where(Utilisateur.email == email))


def external_by_email(value):
    """Cherche un compte extérieur par adresse électronique.

    Paramètres :
        value : adresse saisie (normalisée ici).

    Retourne :
        le compte extérieur, ou None si l'adresse est invalide ou inconnue.
    """
    email = normalize_email(value)
    return (
        g.db.scalar(select(Utilisateur).where(Utilisateur.origine == 'externe', Utilisateur.email == email))
        if email
        else None
    )


def effective_role(account):
    """Rôle réellement appliqué : administrateur si l'annuaire l'impose, sinon le rôle enregistré.

    Paramètres :
        account : compte `Utilisateur`.

    Retourne :
        `administrateur`, `animateur` ou `visiteur`.
    """
    return ADMIN if account.admin_annuaire else account.role


def sync_directory(login, info):
    """Crée ou met à jour le compte d'une personne authentifiée par l'annuaire ; animateur à la création.

    Fusionne un éventuel compte extérieur de même adresse, applique le droit administrateur des groupes et
    rattache les lignes historiques.

    Paramètres :
        login : identifiant saisi à la connexion.
        info : identité issue de l'annuaire {name, groups[, email]}.

    Retourne :
        le compte `Utilisateur` à jour (transaction validée).
    """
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
    refuse_homonym(identifiant, info['name'])
    if account is None:
        account = Utilisateur(origine='annuaire', identifiant=identifiant, nom=info['name'], role=ANIMATOR)
        g.db.add(account)
    else:
        rename(account, info['name'])
    # Une adresse partagée par deux personnes de l'annuaire reste attachée au premier compte.
    if holder is None or holder is account:
        account.email = email
    admin_groups = current_app.extensions['settings']['auth']['admin_groups']
    account.admin_annuaire = bool(set(info['groups']) & set(admin_groups))
    account.derniere_connexion = now()
    g.db.flush()
    attach_legacy_rows(account)
    g.db.commit()
    return account


def attach_legacy_rows(account):
    """Rattache à ce compte les animations et commentaires historiques portant exactement son nom.

    Appelé à chaque connexion par l'annuaire : sans effet s'il ne reste rien à rattacher. Aucune ligne n'est
    rattachée si un autre compte porte le même nom (homonyme), pour ne pas donner les droits au mauvais compte.

    Paramètres :
        account : compte à qui rattacher les lignes.

    Retourne :
        rien ; le commit reste à l'appelant.
    """
    if g.db.scalar(select(Utilisateur.id).where(Utilisateur.nom == account.nom, Utilisateur.id != account.id)):
        return
    for model, column in ((Animation, 'auteurs'), (Commentaire, 'auteur')):
        g.db.execute(
            update(model)
            .where(model.fk_auteur_id.is_(None), getattr(model, column) == account.nom)
            .values(fk_auteur_id=account.id)
        )


def check_external(account, password):
    """Vérifie le mot de passe d'un compte extérieur et note la date de connexion en cas de succès.

    Paramètres :
        account : compte extérieur.
        password : mot de passe saisi.

    Retourne :
        True si le mot de passe est correct, False sinon (y compris compte sans mot de passe).
    """
    if not account.mot_de_passe or not check_password_hash(account.mot_de_passe, password):
        return False
    account.derniere_connexion = now()
    g.db.commit()
    return True


def account_dict(account):
    """Représentation d'un compte pour la liste d'administration.

    Paramètres :
        account : compte `Utilisateur`.

    Retourne :
        un dictionnaire sérialisable (identité, rôle effectif, origine, état d'activation, dernière connexion).
    """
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
    """Motif de refus d'une adresse pour un compte extérieur.

    Paramètres :
        email : adresse normalisée.
        account : compte en cours de modification (son adresse actuelle n'est pas un conflit), ou None.

    Retourne :
        le message de refus (adresse déjà utilisée ou présente dans l'annuaire), sinon None.
    """
    holder = by_email(email)
    if holder is not None and (account is None or holder.id != account.id):
        return IN_DIRECTORY if holder.origine == 'annuaire' else ALREADY_USED
    if directory_has('email', email):
        return IN_DIRECTORY
    return None


def check_identity(data, account=None):
    """Valide l'adresse et le nom d'un compte extérieur et renvoie les valeurs normalisées.

    Paramètres :
        data : données validées contenant `email` et `nom`.
        account : compte modifié (None pour une création).

    Retourne :
        le couple (nom, adresse) normalisés.

    Lève :
        ValidationError si l'adresse ou le nom est invalide ou déjà pris.
    """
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
    """Renomme un compte et met à jour le nom affiché de ses animations et commentaires.

    Les lignes rattachées suivent toujours ; les lignes historiques (sans compte) ne suivent que si aucun
    autre compte ne porte l'ancien nom.

    Paramètres :
        account : compte à renommer.
        nom : nouveau nom.

    Retourne :
        rien ; le commit reste à l'appelant.
    """
    old = account.nom
    account.nom = nom
    if old == nom:
        return
    legacy = not g.db.scalar(select(Utilisateur.id).where(Utilisateur.nom == old, Utilisateur.id != account.id))
    for model, column in ((Animation, 'auteurs'), (Commentaire, 'auteur')):
        mine = model.fk_auteur_id == account.id
        if legacy:
            mine = or_(mine, and_(model.fk_auteur_id.is_(None), getattr(model, column) == old))
        g.db.execute(update(model).where(mine).values({column: nom}))


def has_legacy_rows(nom):
    """Indique si des animations ou commentaires non rattachés à un compte portent ce nom.

    Paramètres :
        nom : nom d'auteur recherché.

    Retourne :
        True s'il reste au moins une ligne historique de ce nom.
    """
    return bool(
        g.db.scalar(select(exists().where(Animation.fk_auteur_id.is_(None), Animation.auteurs == nom)))
        or g.db.scalar(select(exists().where(Commentaire.fk_auteur_id.is_(None), Commentaire.auteur == nom)))
    )


def refuse_homonym(identifiant, nom):
    """Refuse la connexion d'un compte de l'annuaire dont le nom, qui désigne encore des lignes historiques,
    est porté par un autre compte : les droits sur ces lignes iraient au premier connecté.

    Paramètres :
        identifiant : identifiant de l'annuaire de la personne qui se connecte.
        nom : nom d'affichage de cette personne.

    Retourne :
        rien ; lève une erreur 403 en cas d'homonymie.
    """
    other = g.db.scalar(
        select(Utilisateur.id).where(
            Utilisateur.nom == nom,
            ~and_(Utilisateur.origine == 'annuaire', Utilisateur.identifiant == identifiant),
        )
    )
    if other is not None and has_legacy_rows(nom):
        current_app.logger.warning(
            'Connexion refusée : le nom d’un compte de l’annuaire est porté par plusieurs comptes.'
        )
        abort(403, description='Votre nom est porté par plusieurs comptes : contactez un administrateur.')


def send_password_link(account, invitation=False, background=False):
    """Génère un nouveau lien à usage unique, l'enregistre puis l'envoie par courriel.

    Paramètres :
        account : compte extérieur destinataire.
        invitation : True pour un message d'invitation (validité plus longue), False pour une réinitialisation.
        background : envoie en arrière-plan, pour que la durée de la réponse ne révèle pas l'existence du compte.

    Retourne :
        l'état de l'envoi renvoyé par le module de notifications ; erreur 409 si le compte vient de l'annuaire.
    """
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
    """Empreinte d'un jeton (seule l'empreinte est stockée en base).

    Paramètres :
        token : jeton transmis à l'utilisateur.

    Retourne :
        l'empreinte SHA-256 en hexadécimal.
    """
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def set_password(token, password):
    """Consomme un lien valide et enregistre le mot de passe ; les sessions ouvertes sont invalidées.

    Paramètres :
        token : jeton reçu par courriel.
        password : nouveau mot de passe en clair.

    Retourne :
        True si le lien était valable, False s'il est inconnu ou expiré.
    """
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
