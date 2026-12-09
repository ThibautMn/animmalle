"""Images de l'ODT : pictogrammes, bande des séquences, vignettes, tuiles audio et pastille « lecture »."""

import hashlib
import io
import mimetypes
from functools import cache
from itertools import count
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFont
from werkzeug.exceptions import HTTPException

from .. import files
from .styles import RAIL_HEIGHT, RAIL_WIDTH, mix

# Échecs attendus d'un décodage d'image (fichier illisible, format inconnu, image trop grande).
IMAGE_ERRORS = (OSError, ValueError, Image.DecompressionBombError)

AUDIO_EXTENSIONS = {'.mp3', '.wma', '.wav', '.ogg', '.m4a', '.aac', '.flac'}


class OdtBuilder:
    """Contexte de construction d'un ODT : images embarquées (dédupliquées) et numéros des tableaux.

    Un nouvel objet par export : les noms de tableaux (`Bloc1`, `Outil2`…) sont reproductibles.
    """

    def __init__(self):
        """Initialise la liste des images embarquées et le compteur de tableaux.

        Retourne :
            rien.
        """
        self.entries = {}  # chemin de l'archive -> (octets, type MIME)
        self._ids = count(1)

    def next_id(self):
        """Numéro suivant pour nommer un tableau (`Bloc1`, `Outil2`…).

        Retourne :
            un entier croissant à partir de 1.
        """
        return next(self._ids)

    def frame(self, path, size='0.55cm'):
        """Image carrée embarquée (pictogramme PNG), placée dans le texte.

        Paramètres :
            path : fichier PNG.
            size : côté de l'image, avec son unité.

        Retourne :
            le fragment XML du cadre, ou chaîne vide si le fichier est illisible.
        """
        name = f'Pictures/p{hashlib.sha1(path.name.encode()).hexdigest()[:12]}.png'
        try:
            self.entries.setdefault(name, (path.read_bytes(), 'image/png'))
        except OSError:
            return ''
        return self._frame(name, size, size)

    def rail(self, number, label, color):
        """Haut de la bande d'une séquence : pastille numérotée puis nom de la partie, écrit de bas en haut.

        Dessiné en image pour un rendu identique dans Writer, Word et le PDF.

        Paramètres :
            number : numéro de la séquence.
            label : nom de la partie (type de séquence).
            color : couleur de la séquence.

        Retourne :
            le fragment XML du cadre.
        """
        data = rail_image(number, label, color)
        name = f'Pictures/r{hashlib.sha1(data).hexdigest()[:12]}.png'
        self.entries.setdefault(name, (data, 'image/png'))
        return self._frame(
            name, f'{RAIL_WIDTH}cm', f'{RAIL_HEIGHT}cm', f'{number}. {label}' if label else str(number), 'ImageBande'
        )

    def thumbnail(self, data, width_cm=4.0):
        """Vignette JPEG recadrée au format 4:3 exact : toutes ont la même hauteur.

        Paramètres :
            data : image JPEG (octets).
            width_cm : largeur d'affichage, en centimètres.

        Retourne :
            le fragment XML du cadre.
        """
        with Image.open(io.BytesIO(data)) as picture:
            picture = picture.convert('RGB')
            width, height = picture.size
            if height * 4 > width * 3:  # trop haute : on garde le haut (début des documents)
                picture = picture.crop((0, 0, width, round(width * 3 / 4)))
            elif height * 4 < width * 3:  # trop large : on garde le centre
                target = round(height * 4 / 3)
                offset = (width - target) // 2
                picture = picture.crop((offset, 0, offset + target, height))
            picture = picture.resize((480, 360), Image.LANCZOS)
            width, height = picture.size
            buffer = io.BytesIO()
            picture.save(buffer, 'JPEG', quality=80)
        name = f'Pictures/v{hashlib.sha1(buffer.getvalue()).hexdigest()[:12]}.jpg'
        self.entries.setdefault(name, (buffer.getvalue(), 'image/jpeg'))
        return self._frame(name, f'{width_cm}cm', f'{width_cm * height / width:.2f}cm')

    @staticmethod
    def _frame(name, width, height, title='', style='Image'):
        """Fragment XML d'un cadre image placé dans le texte.

        Paramètres :
            name : chemin de l'image dans l'archive.
            width : largeur, avec son unité.
            height : hauteur, avec son unité.
            title : texte alternatif.
            style : nom du style de cadre.

        Retourne :
            le fragment XML.
        """
        return (
            f'<draw:frame draw:style-name="{style}" text:anchor-type="as-char" '
            f'svg:width="{width}" svg:height="{height}">'
            f'<draw:image xlink:href="{name}" xlink:type="simple" xlink:show="embed" xlink:actuate="onLoad"/>'
            + (f'<svg:title>{escape(title)}</svg:title>' if title else '')
            + '</draw:frame>'
        )


@cache
def bold_font(size):
    """Police grasse disponible sur le système (repli sur la police par défaut de Pillow).

    Paramètres :
        size : taille en pixels.

    Retourne :
        la police (mise en cache).
    """
    for name in ('LiberationSans-Bold.ttf', 'DejaVuSans-Bold.ttf', 'Arial Bold.ttf'):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def rail_image(number, label, color):
    """PNG de la bande d'une séquence, à 300 points par pouce multipliés par 2 pour lisser la pastille.

    Paramètres :
        number : numéro de la séquence.
        label : nom de la partie, écrit en majuscules à la verticale.
        color : couleur de la séquence.

    Retourne :
        le contenu du PNG (octets).
    """
    scale = 2
    unit = 300 / 2.54 * scale  # pixels par centimètre
    width, height = round(RAIL_WIDTH * unit), round(RAIL_HEIGHT * unit)
    image = Image.new('RGB', (width, height), 'white')
    draw = ImageDraw.Draw(image)
    tint = mix(color, 0.18)
    draw.rounded_rectangle([0, 0, width - 1, height + width], radius=width // 2, fill=tint)
    draw.ellipse([0, 0, width - 1, width - 1], fill=color)
    draw.text((width / 2, width / 2), str(number), fill='white', font=bold_font(round(width * 0.46)), anchor='mm')
    words = (label or '').upper().split()
    if words:
        # Texte composé à l'horizontale sur la longueur disponible, puis pivoté d'un quart de tour.
        length = height - width - round(0.3 * unit)
        size = round(width * 0.27)
        while True:
            font = bold_font(size)
            lines = [words[0]]
            for word in words[1:]:
                if font.getlength(f'{lines[-1]} {word}') <= length:
                    lines[-1] += f' {word}'
                else:
                    lines.append(word)
            step = round(size * 1.2)
            if size <= 12 or (step * len(lines) <= width and all(font.getlength(line) <= length for line in lines)):
                break
            size -= 2
        text = Image.new('RGB', (length, width), tint)
        pen = ImageDraw.Draw(text)
        top = (width - step * len(lines)) / 2
        for index, line in enumerate(lines):
            pen.text(
                (length, top + step * (index + 0.5)), line, fill=mix(color, 0.7, (0, 0, 0)), font=font, anchor='rm'
            )
        image.paste(text.rotate(90, expand=True), (0, width + round(0.15 * unit)))
    image = image.resize((width // scale, height // scale), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, 'PNG')
    return buffer.getvalue()


def audio_tile(extension):
    """Tuile violette avec note de musique, comme celle de la fiche à l'écran (4:3).

    Paramètres :
        extension : extension du fichier, écrite sous la note.

    Retourne :
        le contenu du JPEG (octets).
    """
    scale, width, height = 4, 480, 360
    image = Image.new('RGB', (width * scale, height * scale), '#6b4fa0')
    draw = ImageDraw.Draw(image)
    unit = 5.5 * scale  # l'icône de 24 unités occupe ~168 px
    left, top = (width * scale - 24 * unit) / 2, (height * scale - 24 * unit) / 2 - 18 * scale

    def point(x, y):
        """Convertit une coordonnée de l'icône (grille de 24 unités) en pixels.

        Paramètres :
            x : abscisse dans la grille.
            y : ordonnée dans la grille.

        Retourne :
            le couple (x, y) en pixels.
        """
        return (left + x * unit, top + y * unit)

    stroke = round(1.7 * unit)
    draw.line([point(9, 18), point(9, 5), point(21, 3), point(21, 16)], fill='white', width=stroke, joint='curve')
    for cx, cy in ((6, 18), (18, 16)):
        draw.ellipse([*point(cx - 3, cy - 3), *point(cx + 3, cy + 3)], outline='white', width=stroke)
    label = extension.lstrip('.').upper()
    if label:
        font = bold_font(24 * scale)
        draw.text((width * scale / 2, 300 * scale), label, fill='white', font=font, anchor='mm')
    image = image.resize((width, height), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, 'JPEG', quality=85)
    return buffer.getvalue()


def thumbnail_bytes(media, source):
    """Vignette du média ; tuile « note » pour les sons ; pastille « lecture » pour les vidéos.

    Paramètres :
        media : média ou outil.
        source : fichier d'origine.

    Retourne :
        le contenu JPEG (octets), ou None si le format ne s'y prête pas.
    """
    if source.suffix.lower() in AUDIO_EXTENSIONS:
        return audio_tile(source.suffix)
    try:
        data = files.thumbnail_file(media).read_bytes()
    except (HTTPException, *IMAGE_ERRORS):
        return None
    if (mimetypes.guess_type(source.name)[0] or '').startswith('video/'):
        try:
            return with_play_badge(data)
        except IMAGE_ERRORS:
            return data
    return data


def with_play_badge(data):
    """Ajoute une pastille « lecture » au centre, comme sur les vignettes vidéo de la fiche.

    Paramètres :
        data : vignette JPEG (octets).

    Retourne :
        la vignette modifiée (octets JPEG).
    """
    scale = 4
    with Image.open(io.BytesIO(data)) as source:
        base = source.convert('RGB')
    width, height = base.size
    layer = Image.new('RGBA', (width * scale, height * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    radius = round(width * 0.13 * scale)
    cx, cy = width * scale / 2, height * scale / 2
    draw.ellipse(
        [cx - radius, cy - radius, cx + radius, cy + radius],
        fill=(0, 0, 0, 153),
        outline=(255, 255, 255, 255),
        width=max(2, round(radius * 0.09)),
    )
    half, length = radius * 0.41, radius * 0.68
    draw.polygon(
        [(cx - length * 0.35, cy - half), (cx - length * 0.35, cy + half), (cx + length * 0.65, cy)],
        fill=(255, 255, 255, 255),
    )
    layer = layer.resize((width, height), Image.LANCZOS)
    base.paste(layer, (0, 0), layer)
    buffer = io.BytesIO()
    base.save(buffer, 'JPEG', quality=85)
    return buffer.getvalue()
