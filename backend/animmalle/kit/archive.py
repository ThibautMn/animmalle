"""Kit ZIP : fiche ODT, conversions (PDF, DOCX) et médias nommés d'après leur titre."""

import hashlib
import re
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from flask import abort, current_app
from werkzeug.exceptions import HTTPException, NotFound

from .. import files
from .images import OdtBuilder, thumbnail_bytes
from .odf import build_odt


def safe_name(value, fallback):
    """Nom de fichier lisible : on garde le titre, on retire seulement les caractères interdits."""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', ' ', str(value or '')).strip(' .')
    name = re.sub(r'\s+', ' ', name)
    return name[:120].strip(' .') or fallback


def unique_name(name, taken):
    stem, dot, extension = name.rpartition('.')
    if not dot:
        stem, extension = name, ''
    candidate, counter = name, 2
    while candidate.lower() in taken:
        candidate = f'{stem} ({counter})' + (f'.{extension}' if extension else '')
        counter += 1
    taken.add(candidate.lower())
    return candidate


def convert_odt(odt_bytes, extension, timeout=60):
    """Même document au format `extension` (pdf, docx) via LibreOffice ; None si la conversion est impossible."""
    try:
        with tempfile.TemporaryDirectory(prefix='kit_') as tmp:
            root = Path(tmp)
            source = root / 'fiche.odt'
            source.write_bytes(odt_bytes)
            return files.office_convert(source, root, extension, timeout).read_bytes()
    except HTTPException as error:
        current_app.logger.warning('%s du kit non généré : %s', extension.upper(), error.description)
        return None


def _collect_media(fiche, register):
    """Médias des séquences (et de la fiche d'un média ou d'un outil) : ajoute leur légende et leur vignette."""
    groups = [(seq['materiel'], seq['medias']) for seq in fiche['sequences']]
    if fiche.get('materiel'):
        fiche['medias'] = []
        groups.append((fiche['materiel'], fiche['medias']))
    for materiel, labels in groups:
        for media in {item.id: item for item in materiel}.values():
            name = safe_name(media.nom, f'media-{media.id}')
            label = name
            thumb = None
            if media.url:
                try:
                    source = files.media_path(media)
                except NotFound:
                    source = None
                if source is not None:
                    label = register(source, name)
                    thumb = thumbnail_bytes(media, source)
            labels.append((label, thumb))


def _collect_tool_files(fiche, register):
    """Fichiers des outils facilitateurs des séquences : nom dans le ZIP et vignette de l'encart."""
    for seq in fiche['sequences']:
        for card in seq.get('outils', []):
            outil = card['outil']
            if not outil.url:
                continue
            try:
                source = files.media_path(outil)
            except NotFound:
                continue
            card['fichier'] = register(source, safe_name(outil.nom, f'outil-{outil.id}'))
            card['thumb'] = thumbnail_bytes(outil, source)


def export_kit(fiche, formats=('pdf',)):
    """ZIP : fiche ODT, ses conversions (`formats`) et médias nommés d'après leur titre.

    L'archive est construite dans un fichier temporaire (en mémoire jusqu'à 8 Mio) ; sa taille est plafonnée par
    `backend.max_export_mb`. Les vignettes sont facultatives : elles n'utilisent que la moitié du budget de temps
    de la requête, le reste étant réservé aux conversions PDF/DOCX."""
    builder = OdtBuilder()
    taken = set()
    media_entries = []
    by_content = {}
    limit = files.backend_settings().get('max_export_mb', files.DEFAULT_MAX_EXPORT_MB) * 1024 * 1024
    total = 0

    def register(source, name):
        """Nom du fichier dans le ZIP ; un contenu identique n'est ajouté qu'une fois."""
        nonlocal total
        with source.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha1').hexdigest()
        if digest in by_content:
            return by_content[digest]
        total += source.stat().st_size
        if total > limit:
            abort(
                422,
                description=f'Kit trop volumineux (limite : {limit >> 20} Mo).',
            )
        filename = unique_name(name + source.suffix.lower(), taken)
        by_content[digest] = filename
        media_entries.append((source, filename))
        return filename

    base = safe_name(fiche['titre'], 'fiche')
    with files.deadline(files.remaining_budget(3600) / 2):
        _collect_media(fiche, register)
        _collect_tool_files(fiche, register)
    odt = build_odt(fiche, builder)
    archive_io = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024)  # fermé par l'envoi de la réponse
    try:
        _write_archive(archive_io, base, odt, formats, taken, media_entries)
    except BaseException:
        archive_io.close()
        raise
    archive_io.seek(0)
    return archive_io


def _write_archive(archive_io, base, odt, formats, taken, media_entries):
    with ZipFile(archive_io, 'w', compression=ZIP_DEFLATED) as archive:
        archive.writestr(unique_name(base + '.odt', taken), odt)
        for extension in formats:
            converted = convert_odt(odt, extension)
            if converted:
                archive.writestr(unique_name(f'{base}.{extension}', taken), converted)
        for source, filename in media_entries:
            archive.write(source, f'medias/{filename}')
