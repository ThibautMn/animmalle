"""Envoi SMTP facultatif ; aucun secret ni contenu de message dans les erreurs."""

import smtplib
import ssl
from email.message import EmailMessage
from html import escape
from threading import Thread

from flask import current_app

from . import richmail, search


def send(recipients, subject, body, html=None):
    """Envoie un courriel par SMTP (TLS ou STARTTLS selon la configuration) ; ne lève jamais d'erreur réseau.

    Paramètres :
        recipients : adresses des destinataires.
        subject : objet du message.
        body : version texte.
        html : version HTML facultative.

    Retourne :
        'sent', 'failed', ou 'disabled' si le mail est désactivé ou sans destinataire.
    """
    settings = current_app.extensions['settings'].get('mail', {})
    if not settings.get('enabled', False) or not recipients:
        return 'disabled'
    message = EmailMessage()
    message['Subject'] = subject
    message['From'] = settings['sender']
    message['To'] = ', '.join(recipients)
    message.set_content(body)
    if html:
        message.add_alternative(html, subtype='html')
    try:
        if settings.get('use_ssl', False):
            # TLS dès la connexion (port 465 en général), certificat vérifié.
            connection = smtplib.SMTP_SSL(
                settings['host'], settings['port'], timeout=5, context=ssl.create_default_context()
            )
        else:
            connection = smtplib.SMTP(settings['host'], settings['port'], timeout=5)
        with connection as client:
            if settings['starttls']:
                client.starttls(context=ssl.create_default_context())
            if settings.get('username'):
                client.login(settings['username'], settings.get('password', ''))
            client.send_message(message)
        return 'sent'
    except (OSError, smtplib.SMTPException):
        current_app.logger.warning('Message électronique non envoyé.')
        return 'failed'


def send_later(recipients, subject, body, html=None):
    """Envoi hors requête : la réponse n'attend pas le serveur SMTP.

    Paramètres :
        recipients : adresses des destinataires.
        subject : objet du message.
        body : version texte.
        html : version HTML facultative.

    Retourne :
        'queued'.
    """
    app = current_app._get_current_object()

    def deliver():
        """Envoie le message dans un fil d'exécution séparé, avec son propre contexte d'application.

        Retourne :
            rien.
        """
        with app.app_context():
            send(recipients, subject, body, html)

    Thread(target=deliver, daemon=True).start()
    return 'queued'


def animation_pending(recipients, key, title, author, description):
    """Signale aux administrateurs une animation en attente de validation.

    Paramètres :
        recipients : adresses des administrateurs.
        key : identifiant de l'animation.
        title : titre de l'animation.
        author : nom du créateur.
        description : description (HTML ou texte), abrégée dans la version texte.

    Retourne :
        'queued' (envoi en arrière-plan).
    """
    frontend = current_app.extensions['settings']['public']['frontend_url'].rstrip('/')
    link = f'{frontend}/animations/{key}'
    title = ' '.join(title.split())
    author = ' '.join(author.split())
    # La version texte est abrégée ; la version HTML conserve la mise en forme de la description.
    text = search.first_lines(description, lines=200, limit=5000)
    formatted = richmail.render(description) if text else '<p>Aucune description.</p>'
    text = text or 'Aucune description.'
    body = (
        'Bonjour,\n\n'
        'Une animation est EN ATTENTE DE VALIDATION dans Anim’Malle.\n\n'
        f'Titre : {title}\n'
        f'Créateur : {author}\n\n'
        f'Description :\n{text}\n\n'
        f'Consulter la fiche : {link}\n'
    )
    # Styles en ligne : beaucoup de messageries ignorent les feuilles de style.
    html = f"""<!doctype html>
<html lang="fr">
<body style="font-family: Arial, sans-serif; color: #222; line-height: 1.5;">
<p>Bonjour,</p>
<p>Une animation a été proposée dans Anim’Malle.</p>
<p style="padding: 10px 14px; background: #fff3cd; border-left: 4px solid #e0a800; font-weight: bold;">
En attente de validation</p>
<h2 style="margin-bottom: 4px;">{escape(title)}</h2>
<p style="margin-top: 0; color: #555;">Créateur : <strong>{escape(author)}</strong></p>
<div style="overflow-wrap: anywhere;">{formatted}</div>
<p style="margin-top: 24px;">
<a href="{escape(link)}" style="display: inline-block; padding: 12px 22px; background: #2f6b3a; color: #fff; text-decoration: none; border-radius: 6px; font-weight: bold;">Consulter la fiche</a>
</p>
</body>
</html>
"""
    return send_later(recipients, f'[Animmalle] Animation en attente de validation : {title}', body, html)


def animation_commented(recipients, key, title, author, comment):
    """Signale au créateur d'une animation un nouveau commentaire.

    Paramètres :
        recipients : adresses du créateur.
        key : identifiant de l'animation.
        title : titre de l'animation.
        author : nom de l'auteur du commentaire.
        comment : texte brut du commentaire.

    Retourne :
        'queued' (envoi en arrière-plan).
    """
    frontend = current_app.extensions['settings']['public']['frontend_url'].rstrip('/')
    link = f'{frontend}/animations/{key}'
    title = ' '.join(title.split())
    author = ' '.join(author.split())
    body = (
        'Bonjour,\n\n'
        'Un nouveau commentaire a été laissé sur votre animation dans Anim’Malle.\n\n'
        f'Animation : {title}\n'
        f'Auteur du commentaire : {author}\n\n'
        f'Commentaire :\n{comment}\n\n'
        f'Consulter la fiche : {link}\n'
    )
    # Le commentaire est un texte brut : échappé, sauts de ligne conservés.
    formatted = '<br>'.join(escape(line) for line in comment.splitlines())
    html = f"""<!doctype html>
<html lang="fr">
<body style="font-family: Arial, sans-serif; color: #222; line-height: 1.5;">
<p>Bonjour,</p>
<p>Un nouveau commentaire a été laissé sur votre animation dans Anim’Malle.</p>
<h2 style="margin-bottom: 4px;">{escape(title)}</h2>
<p style="margin-top: 0; color: #555;">Commentaire de <strong>{escape(author)}</strong></p>
<div style="padding: 10px 14px; background: #f2f5f2; border-left: 4px solid #2f6b3a; overflow-wrap: anywhere;">{formatted}</div>
<p style="margin-top: 24px;">
<a href="{escape(link)}" style="display: inline-block; padding: 12px 22px; background: #2f6b3a; color: #fff; text-decoration: none; border-radius: 6px; font-weight: bold;">Consulter la fiche</a>
</p>
</body>
</html>
"""
    return send_later(recipients, f'[Animmalle] Nouveau commentaire : {title}', body, html)


def page_changed(name):
    """Signale la modification d'une page aux destinataires configurés (`mail.recipients`).

    Paramètres :
        name : nom de la page modifiée.

    Retourne :
        'sent', 'failed' ou 'disabled' (voir `send`).
    """
    settings = current_app.extensions['settings'].get('mail', {})
    return send(
        settings.get('recipients'),
        f'[Animmalle] Page modifiée : {name}',
        f'La page {name} a été modifiée dans Animmalle.',
    )
