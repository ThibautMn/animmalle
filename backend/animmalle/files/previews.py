"""Vignettes et aperçus des médias (images, vidéos, PDF, documents bureautiques)."""

import hashlib
import mimetypes
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from flask import abort
from PIL import Image, ImageOps, ImageStat

from .limits import (
    TRANSCODE_STALE_SECONDS,
    ensure_transcode_capacity,
    purge_cache,
    remaining_budget,
    touch,
)
from .office import office_to_pdf
from .sandbox import limits, wrap
from .storage import media_path, thumbnail_directory
from .tools import run_tool

THUMBNAIL_SIZE = (480, 360)
PDF_THUMBNAIL_SIZE = (480, 960)  # première page entière ; le frontend en affiche le haut
THUMBNAIL_QUALITY = 70
# Documents convertibles en PDF par LibreOffice (aperçu et vignette).
OFFICE_EXTENSIONS = {'.odt', '.ods', '.odp', '.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.rtf'}
FOREIGN_VIDEO_EXTENSIONS = {'.avi', '.wmv', '.mpg', '.mpeg', '.mkv', '.flv', '.3gp'}
FOREIGN_AUDIO_EXTENSIONS = {'.wma', '.ra', '.amr'}
PROBED_VIDEO_EXTENSIONS = {'.mp4', '.m4v', '.mov'}
MAX_NATIVE_BIT_RATE = 40_000_000
TRANSCODE_WAIT_SECONDS = 40
# Démultiplexeurs autorisés selon l'extension : ffmpeg reconnaît le format par le contenu, ce qui permettrait de
# faire passer une playlist (hls, concat…) pour une vidéo. Seuls les conteneurs attendus sont acceptés.
DEMUXERS = {
    '.mp4': 'mov,mp4,m4a,3gp,3g2,mj2',
    '.m4v': 'mov,mp4,m4a,3gp,3g2,mj2',
    '.mov': 'mov,mp4,m4a,3gp,3g2,mj2',
    '.3gp': 'mov,mp4,m4a,3gp,3g2,mj2',
    '.avi': 'avi',
    '.wmv': 'asf',
    '.wma': 'asf',
    '.wmh': 'asf',
    '.mpg': 'mpeg,mpegts',
    '.mpeg': 'mpeg,mpegts',
    '.mkv': 'matroska,webm',
    '.flv': 'flv',
    '.mp3': 'mp3',
    '.ra': 'rm',
    '.amr': 'amr',
}
DEFAULT_DEMUXERS = 'mov,mp4,avi,asf,matroska,webm,mpeg,mpegts,flv,mp3,amr,rm'
INPUT_SAFETY = ('-protocol_whitelist', 'file', '-format_whitelist')


def ffmpeg_input(source):
    """Options d'entrée de ffmpeg/ffprobe : protocole `file` seul et démultiplexeur déduit de l'extension."""
    formats = DEMUXERS.get(source.suffix.lower(), DEFAULT_DEMUXERS)
    return [*INPUT_SAFETY, formats, '-i', str(source)]


TRANSCODE_SCRIPT = (
    'ffmpeg -v error -nostdin -y -protocol_whitelist file -format_whitelist "$1" -i "$2" '
    '-c:v libx264 -preset veryfast -crf 26 '
    '-vf "scale=min(1280\\,iw):-2" -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart -f mp4 "$3" '
    '&& mv "$3" "$4" || rm -f "$3"'
)
AUDIO_TRANSCODE_SCRIPT = (
    'ffmpeg -v error -nostdin -y -protocol_whitelist file -format_whitelist "$1" -i "$2" '
    '-vn -c:a aac -b:a 128k -movflags +faststart -f mp4 "$3" '
    '&& mv "$3" "$4" || rm -f "$3"'
)


def _video_frame(source, raw):
    """Extrait une image de la vidéo dans `raw` et la renvoie ouverte."""
    scale = f'scale={THUMBNAIL_SIZE[0]}:-2'
    # Plusieurs instants : l'ouverture d'une vidéo est souvent noire (fondu d'entrée).
    for moment in ('0.1', '1', '3', '10'):
        run_tool(
            [
                'ffmpeg',
                '-v',
                'error',
                '-y',
                '-ss',
                moment,
                *ffmpeg_input(source),
                '-frames:v',
                '1',
                '-vf',
                scale,
                str(raw),
            ],
            30,
            read=[source],
            write=[raw.parent],
        )
        if not raw.is_file():  # instant au-delà de la fin de la vidéo
            break
        with Image.open(raw) as candidate:
            if ImageStat.Stat(candidate.convert('L')).mean[0] > 12:
                break
    if not raw.is_file():
        run_tool(
            ['ffmpeg', '-v', 'error', *ffmpeg_input(source), '-frames:v', '1', '-vf', scale, str(raw)],
            30,
            read=[source],
            write=[raw.parent],
        )
    return Image.open(raw)


def _pdf_first_page(source, work, is_office):
    """Première page d'un PDF (ou d'un document bureautique converti d'abord, sous le délai Gunicorn), ouverte."""
    pdf_source = office_to_pdf(source, work, 45) if is_office else source
    run_tool(
        [
            'pdftoppm',
            '-jpeg',
            '-f',
            '1',
            '-l',
            '1',
            '-singlefile',
            '-scale-to-x',
            str(PDF_THUMBNAIL_SIZE[0]),
            '-scale-to-y',
            '-1',
            str(pdf_source),
            str(work / 'page'),
        ],
        30,
        read=[pdf_source],
        write=[work],
    )
    return Image.open(work / 'page.jpg')


def _save_jpeg(picture, target, max_size):
    """Réduit l'image à `max_size`, l'aplatit sur fond blanc et l'enregistre en JPEG dans `target`."""
    with picture:
        picture = ImageOps.exif_transpose(picture)
        picture.thumbnail(max_size)
        if picture.mode in ('RGBA', 'LA', 'P'):
            picture = picture.convert('RGBA')
            background = Image.new('RGB', picture.size, 'white')
            background.paste(picture, mask=picture.getchannel('A'))
            picture = background
        else:
            picture = picture.convert('RGB')
        picture.save(target, 'JPEG', quality=THUMBNAIL_QUALITY, optimize=True)


def thumbnail_file(item):
    """Renvoie une vignette JPEG réduite, générée une fois puis mise en cache sur disque."""
    source = media_path(item)
    mime = mimetypes.guess_type(source.name)[0] or ''
    is_video = mime.startswith('video/')
    is_pdf = mime == 'application/pdf'
    is_office = source.suffix.lower() in OFFICE_EXTENSIONS
    if not is_video and not is_pdf and not is_office and not mime.startswith('image/'):
        abort(415, description='Vignette indisponible pour ce format.')
    stat = source.stat()
    # Clé de cache inchangée : la modifier invaliderait les vignettes déjà générées.
    key = hashlib.sha256(f'{source.name}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
    directory = thumbnail_directory()
    target = directory / f'{key}.jpg'
    if target.is_file():
        touch(target)
        return target
    if is_video and not shutil.which('ffmpeg'):
        abort(503, description='ffmpeg doit être installé sur le serveur pour les vignettes vidéo.')
    if (is_pdf or is_office) and not shutil.which('pdftoppm'):
        abort(503, description='poppler-utils (pdftoppm) doit être installé sur le serveur pour les vignettes PDF.')
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='animmalle-vignette-', dir=directory) as work:
        work = Path(work)
        try:
            if is_video:
                picture = _video_frame(source, work / 'image.jpg')
            elif is_pdf or is_office:
                picture = _pdf_first_page(source, work, is_office)
            else:
                picture = Image.open(source)
            _save_jpeg(picture, work / 'vignette.jpg', PDF_THUMBNAIL_SIZE if is_pdf or is_office else THUMBNAIL_SIZE)
        except (subprocess.SubprocessError, OSError, Image.DecompressionBombError, ValueError):
            abort(422, description='Vignette impossible à générer. Utilisez l’aperçu ou le téléchargement.')
        (work / 'vignette.jpg').replace(target)
    purge_cache(directory, keep=target)
    return target


def needs_video_conversion(source):
    """Vrai si le navigateur ne peut pas lire la vidéo (conteneur AVI/WMV…, codec HEVC…, débit excessif)."""
    suffix = source.suffix.lower()
    if suffix in FOREIGN_VIDEO_EXTENSIONS:
        return True
    if suffix not in PROBED_VIDEO_EXTENSIONS or not shutil.which('ffprobe'):
        return False
    try:
        result = run_tool(
            [
                'ffprobe',
                '-v',
                'error',
                '-select_streams',
                'v:0',
                '-show_entries',
                'stream=codec_name,bit_rate',
                '-of',
                'csv=p=0',
                *ffmpeg_input(source),
            ],
            15,
            read=[source],
            capture=True,
        )
    except (subprocess.SubprocessError, OSError):
        return False
    codec, _, bit_rate = result.stdout.strip().partition(',')
    if codec not in ('h264', 'vp8', 'vp9', 'av1'):
        return codec != ''
    # Un débit bien supérieur au niveau H.264 déclaré fait caler le décodeur du navigateur sur la première image.
    return bit_rate.strip().isdigit() and int(bit_rate) > MAX_NATIVE_BIT_RATE


def playable_video(source, audio=False):
    """Renvoie une copie MP4 H.264 (ou M4A AAC pour l'audio) mise en cache.

    La conversion longue continue en arrière-plan (503 d'ici là).
    """
    if not shutil.which('ffmpeg'):
        abort(503, description='ffmpeg doit être installé sur le serveur pour lire ce format.')
    stat = source.stat()
    key = hashlib.sha256(f'lecture:{source.name}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
    directory = thumbnail_directory() / 'lecture'
    target = directory / (f'{key}.m4a' if audio else f'{key}.mp4')
    if target.is_file():
        touch(target)
        return target
    directory.mkdir(parents=True, exist_ok=True)
    part = directory / f'{key}.part'
    if part.exists():
        if time.time() - part.stat().st_mtime < TRANSCODE_STALE_SECONDS:
            abort(503, description='Conversion du média en cours ; réessayez dans quelques minutes.')
        part.unlink(missing_ok=True)
    ensure_transcode_capacity(directory)
    try:
        process = subprocess.Popen(
            wrap(
                [
                    'sh',
                    '-c',
                    AUDIO_TRANSCODE_SCRIPT if audio else TRANSCODE_SCRIPT,
                    'sh',
                    DEMUXERS.get(source.suffix.lower(), DEFAULT_DEMUXERS),
                    str(source),
                    str(part),
                    str(target),
                ],
                read=[source],
                write=[directory],
            ),
            preexec_fn=limits(TRANSCODE_STALE_SECONDS),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        abort(422, description='La conversion du média a échoué. Utilisez le téléchargement.')
    try:
        process.wait(timeout=remaining_budget(TRANSCODE_WAIT_SECONDS))
    except subprocess.TimeoutExpired:
        abort(503, description='Conversion du média en cours ; réessayez dans quelques minutes.')
    if not target.is_file():
        abort(422, description='La conversion du média a échoué. Utilisez le téléchargement.')
    purge_cache(thumbnail_directory(), keep=target)
    return target


def preview_file(item, native=False):
    """Renvoie un média natif ou un PDF temporaire, sans toucher à l'original.

    Avec native=True, l'audio et la vidéo sont servis tels quels (aucune conversion) ;
    le client redemande une copie convertie si son navigateur ne sait pas les lire."""
    source = media_path(item)
    mime = mimetypes.guess_type(source.name)[0] or 'application/octet-stream'
    if native and mime.startswith(('audio/', 'video/')):
        return source, mime
    if source.suffix.lower() in FOREIGN_AUDIO_EXTENSIONS:
        return playable_video(source, audio=True), 'audio/mp4'
    if mime.startswith('video/') and needs_video_conversion(source):
        return playable_video(source), 'video/mp4'
    if mime in {'image/png', 'image/jpeg', 'image/gif', 'image/webp', 'application/pdf'} or mime.startswith(
        ('audio/', 'video/')
    ):
        return source, mime
    if source.suffix.lower() not in OFFICE_EXTENSIONS:
        abort(415, description='Aperçu indisponible pour ce format. Utilisez le téléchargement.')
    return office_preview(source), 'application/pdf'


def office_preview(source):
    """PDF d'un document bureautique, converti une fois puis mis en cache sur disque (nom + taille + mtime)."""
    stat = source.stat()
    key = hashlib.sha256(f'apercu:{source.name}:{stat.st_size}:{stat.st_mtime_ns}'.encode()).hexdigest()
    directory = thumbnail_directory() / 'apercus'
    target = directory / f'{key}.pdf'
    if target.is_file():
        touch(target)
        return target
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='animmalle-apercu-', dir=directory) as work:
        output = office_to_pdf(source, Path(work), 60)
        output.replace(target)
    purge_cache(thumbnail_directory(), keep=target)
    return target
