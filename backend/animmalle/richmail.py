"""Description d'une fiche mise en forme pour un message électronique.

Les messageries ignorent les feuilles de style : l'apparence de `.rich-view`
(frontend/app/assets/main.css) est reportée en styles en ligne.
"""

import re
from html import escape
from html.parser import HTMLParser

from .schemas import clean_rich

# Même détection que frontend/lib/richtext.mjs : les textes historiques sont du texte brut.
HTML_TAG = re.compile(r'<(p|br|ul|ol|li|strong|em|u|a|h[1-6]|b|i|table|hr)(\s[^>]*)?/?>', re.IGNORECASE)
CELL = 'border: 1px solid #8a8f98; padding: 0.35em 0.6em; vertical-align: top; text-align: left'
STYLES = {
    'p': 'margin: 0 0 0.5em',
    'h1': 'margin: 0.6em 0 0.4em; font-size: 1.5em',
    'h2': 'margin: 0.6em 0 0.4em; font-size: 1.3em',
    'h3': 'margin: 0.6em 0 0.4em; font-size: 1.15em',
    'ul': 'margin: 0 0 0.5em; padding-left: 1.5em; list-style: disc',
    'ol': 'margin: 0 0 0.5em; padding-left: 1.5em; list-style: decimal',
    'hr': 'border: 0; border-top: 2px solid #8a8f98; margin: 0.8em 0',
    'blockquote': 'margin: 0.5em 0 1em; padding: 0.6em 1em; border: 1px solid #dcdcdc; border-radius: 12px; '
    'background: #f7f7f7; color: #4d4d4d; font-style: italic',
    'table': 'border-collapse: collapse; table-layout: fixed; width: 100%; margin: 0.6em 0',
    'th': CELL + '; background: #fff4e3',
    'td': CELL,
}
# Guillemets de la citation : les pseudo-éléments CSS ne sont pas disponibles dans un message.
QUOTE = '<div style="font: normal 1.9em/0.8 Georgia, serif; color: #000; text-align: {}">{}</div>'
VOID = {'br', 'hr', 'col'}
# Équivalents des icônes proposées par l'éditeur (RichEditor.vue), dont la police est absente des messageries.
EMOJIS = {
    'star': '⭐',
    'heart': '❤️',
    'check': '✅',
    'bell': '🔔',
    'bookmark': '🔖',
    'calendar': '📅',
    'clock': '🕒',
    'stopwatch': '⏱️',
    'hourglass': '⏳',
    'comment': '💬',
    'info-circle': 'ℹ️',
    'exclamation-triangle': '⚠️',
    'question-circle': '❓',
    'lightbulb': '💡',
    'users': '👥',
    'user': '👤',
    'flag': '🚩',
    'home': '🏠',
    'map-marker': '📍',
    'megaphone': '📣',
    'book': '📖',
    'camera': '📷',
    'video': '🎥',
    'image': '🖼️',
    'microphone': '🎤',
    'cog': '⚙️',
    'wrench': '🔧',
    'search': '🔍',
    'shield': '🛡️',
    'sun': '☀️',
    'moon': '🌙',
    'bolt': '⚡',
    'gift': '🎁',
    'trophy': '🏆',
    'thumbs-up': '👍',
    'eye': '👁️',
    'file': '📄',
    'folder': '📁',
    'link': '🔗',
    'key': '🔑',
    'tag': '🏷️',
    'palette': '🎨',
    'pencil': '✏️',
    'play': '▶️',
    'pause': '⏸️',
    'truck': '🚚',
    'globe': '🌍',
    'compass': '🧭',
    'crown': '👑',
    'sparkles': '✨',
    'verified': '✔️',
    'print': '🖨️',
    'envelope': '✉️',
    'phone': '📞',
    'arrow-right': '➡️',
}


class _Inliner(HTMLParser):
    """Réécrit un HTML nettoyé avec des styles en ligne et des émojis à la place des icônes, pour les messageries."""

    def __init__(self):
        """Initialise les fragments produits et le compteur de cellules ouvertes.

        Retourne :
            rien.
        """
        super().__init__()
        self.parts = []
        self.cells = 0

    def handle_starttag(self, tag, attrs):
        """Écrit une balise ouvrante avec son style en ligne (icône remplacée par un émoji, guillemet pour les
        citations).

        Paramètres :
            tag : nom de la balise.
            attrs : liste de couples (attribut, valeur).

        Retourne :
            rien.
        """
        attrs = dict(attrs)
        # Après nettoyage, la classe d'un <i> est forcément celle d'une icône : « pi pi-nom ».
        if tag == 'i' and attrs.get('class'):
            emoji = EMOJIS.get(attrs['class'].removeprefix('pi pi-'), '')
            self.parts.append(f'<i style="font-style: normal">{emoji}')
            return
        # Comme à l'écran, un paragraphe de cellule n'ajoute pas de marge.
        default = 'margin: 0' if tag == 'p' and self.cells else STYLES.get(tag)
        if default:
            # Le style choisi dans l'éditeur vient en dernier : il l'emporte.
            attrs['style'] = '; '.join(filter(None, (default, attrs.get('style'))))
        if tag in ('th', 'td'):
            self.cells += 1
        if tag == 'table':
            attrs.update(cellspacing='0', cellpadding='0')
        text = ''.join(f' {name}="{escape(value or "")}"' for name, value in attrs.items())
        self.parts.append(f'<{tag}{text}>')
        if tag == 'blockquote':
            self.parts.append(QUOTE.format('left', '“'))

    def handle_endtag(self, tag):
        """Écrit une balise fermante (rien pour les balises vides).

        Paramètres :
            tag : nom de la balise.

        Retourne :
            rien.
        """
        if tag in VOID:
            return
        if tag in ('th', 'td'):
            self.cells -= 1
        if tag == 'blockquote':
            self.parts.append(QUOTE.format('right', '”'))
        self.parts.append(f'</{tag}>')

    def handle_data(self, data):
        """Écrit du texte, échappé.

        Paramètres :
            data : texte rencontré.

        Retourne :
            rien.
        """
        self.parts.append(escape(data, quote=False))


def render(value):
    """HTML sûr et autonome d'une description, saisie dans l'éditeur riche ou en texte brut.

    Paramètres :
        value : description (HTML ou texte brut), éventuellement vide.

    Retourne :
        le HTML à styles en ligne, chaîne vide si la description est vide.
    """
    if not value:
        return ''
    if not HTML_TAG.search(value):
        value = ''.join(f'<p>{escape(part).replace(chr(10), "<br>")}</p>' for part in re.split(r'\n{2,}', value))
    parser = _Inliner()
    # Second nettoyage : les données reprises de l'historique ne sont pas passées par les schémas.
    parser.feed(clean_rich(value))
    parser.close()
    return ''.join(parser.parts)
