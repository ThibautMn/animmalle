"""Envoi SMTP facultatif ; aucun secret ni contenu de message dans les erreurs."""
from email.message import EmailMessage
import smtplib
import ssl

from flask import current_app


def send(recipients, subject, body):
    """Renvoie 'sent', 'failed', ou 'disabled' si le mail est désactivé ou sans destinataire."""
    settings = current_app.extensions['settings'].get('mail', {})
    if not settings.get('enabled', False) or not recipients:
        return 'disabled'
    message = EmailMessage()
    message['Subject'] = subject
    message['From'] = settings['sender']
    message['To'] = ', '.join(recipients)
    message.set_content(body)
    try:
        with smtplib.SMTP(settings['host'], settings['port'], timeout=5) as client:
            if settings['starttls']:
                client.starttls(context=ssl.create_default_context())
            if settings.get('username'):
                client.login(settings['username'], settings.get('password', ''))
            client.send_message(message)
        return 'sent'
    except (OSError, smtplib.SMTPException):
        current_app.logger.warning('Message électronique non envoyé.')
        return 'failed'


def page_changed(name):
    settings = current_app.extensions['settings'].get('mail', {})
    return send(settings.get('recipients'), f'[Animmalle] Page modifiée : {name}',
                f'La page {name} a été modifiée dans Animmalle.')
