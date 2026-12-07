"""Gestion des comptes (administrateurs) et définition du mot de passe (comptes extérieurs)."""

from flask import Blueprint, abort, current_app, g, request
from sqlalchemy import delete, select

from . import accounts as acc
from . import services as svc
from .auth import require_admin
from .models import Proprietaire, Utilisateur
from .schemas import AccountSchema, ForgotPasswordSchema, NewPasswordSchema, RoleSchema

accounts_api = Blueprint('accounts', __name__)


def payload(schema):
    return schema.load(request.get_json())


def external(key):
    item = svc.get(Utilisateur, key)
    if item.origine != 'externe':
        abort(409, description='Ce compte est géré par l’annuaire : seuls ses droits sont modifiables.')
    return item


def keep_own_role(item, role):
    if item.id == g.account.id and role != acc.effective_role(item):
        abort(409, description='Vous ne pouvez pas modifier vos propres droits.')


@accounts_api.get('/accounts')
def account_list():
    require_admin()
    items = sorted(g.db.scalars(select(Utilisateur)), key=lambda item: (item.nom.casefold(), item.id))
    return {
        'items': [acc.account_dict(item) for item in items],
        'mail_enabled': current_app.extensions['settings'].get('mail', {}).get('enabled', False),
    }


@accounts_api.get('/accounts/check-email')
def check_email():
    """Contrôle pendant la saisie : adresse valide, libre et absente de l'annuaire."""
    require_admin()
    email = acc.normalize_email(request.args.get('email', ''))
    if not email:
        return {'available': False, 'message': 'Adresse mail invalide.'}
    key = request.args.get('id', type=int)
    item = svc.get(Utilisateur, key) if key else None
    problem = None if item is not None and item.email == email else acc.email_problem(email, item)
    return {'available': problem is None, 'message': problem or ''}


@accounts_api.post('/accounts')
def create_account():
    require_admin()
    data = payload(AccountSchema())
    nom, email = acc.check_identity(data)
    item = Utilisateur(origine='externe', identifiant=email, email=email, nom=nom, role=data['role'])
    g.db.add(item)
    g.db.commit()
    status = acc.send_password_link(item, invitation=True)
    return {**acc.account_dict(item), 'mail': status}, 201


@accounts_api.put('/accounts/<int:key>')
def update_account(key):
    require_admin()
    item = external(key)
    data = payload(AccountSchema())
    keep_own_role(item, data['role'])
    nom, email = acc.check_identity(data, item)
    if email != item.email:
        # Un lien déjà envoyé à l'ancienne adresse ne doit plus fonctionner.
        item.email = item.identifiant = email
        item.jeton_hash = item.jeton_expiration = None
    acc.rename(item, nom)
    item.role = data['role']
    g.db.commit()
    return acc.account_dict(item)


@accounts_api.put('/accounts/<int:key>/role')
def update_role(key):
    require_admin()
    item = svc.get(Utilisateur, key)
    role = payload(RoleSchema())['role']
    keep_own_role(item, role)
    if item.admin_annuaire and role != acc.ADMIN:
        abort(409, description='Droit administrateur donné par un groupe de l’annuaire : à retirer dans l’annuaire.')
    item.role = role
    g.db.commit()
    return acc.account_dict(item)


@accounts_api.delete('/accounts/<int:key>')
def delete_account(key):
    require_admin()
    item = external(key)
    if item.id == g.account.id:
        abort(409, description='Vous ne pouvez pas supprimer votre propre compte.')
    # Ses créations sont conservées ; seuls les administrateurs pourront encore les modifier.
    g.db.execute(delete(Proprietaire).where(Proprietaire.fk_utilisateur_id == item.id))
    g.db.delete(item)
    g.db.commit()
    return '', 204


@accounts_api.post('/accounts/<int:key>/password-reset')
def reset_account_password(key):
    require_admin()
    item = external(key)
    # Un compte jamais activé reçoit de nouveau une invitation.
    return {'mail': acc.send_password_link(item, invitation=not item.mot_de_passe)}


@accounts_api.post('/auth/password/forgot')
def forgot_password():
    """Réponse identique que le compte existe ou non ; seuls les comptes extérieurs reçoivent un lien."""
    item = acc.external_by_email(payload(ForgotPasswordSchema())['email'])
    if item is not None and (item.jeton_envoi is None or acc.now() - item.jeton_envoi >= acc.RESEND_DELAY):
        acc.send_password_link(item, invitation=not item.mot_de_passe, background=True)
    return {'mail_enabled': current_app.extensions['settings'].get('mail', {}).get('enabled', False)}


@accounts_api.post('/auth/password/reset')
def reset_password():
    data = payload(NewPasswordSchema())
    if not acc.set_password(data['token'], data['password']):
        abort(400, description='Ce lien n’est plus valable. Demandez-en un nouveau avec « Mot de passe oublié ».')
    return '', 204
