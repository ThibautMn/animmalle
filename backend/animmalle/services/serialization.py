"""Représentations JSON des fiches (animations, séquences, médias, outils)."""

from pathlib import Path

from ..constants import RESSOURCE_MEDIA, RESSOURCE_OUTIL
from ..schemas import AnimationSchema, MediaSchema, OutilSchema, SequenceSchema
from .droits import can_edit_resource


def sequence_dict(seq):
    """Séquence sérialisée avec les identifiants de ses médias (`materiel`) et de ses outils.

    Paramètres :
        seq : séquence.

    Retourne :
        un dictionnaire sérialisable.
    """
    result = SequenceSchema(exclude=['materiel', 'outils']).dump(seq)
    result['materiel'] = [mat.id for mat in seq.materiel]
    result['outils'] = [outil.id for outil in seq.outils]
    return result


def animation_dict(item):
    """Animation sérialisée avec les identifiants de ses étiquettes et ses séquences complètes.

    Paramètres :
        item : animation.

    Retourne :
        un dictionnaire sérialisable.
    """
    result = AnimationSchema(exclude=['sequences', 'tags']).dump(item)
    result['tags'] = [tag.id for tag in item.tags]
    result['sequences'] = [sequence_dict(seq) for seq in item.sequences]
    return result


def file_info(result, item):
    """Ajoute les informations de fichier d'une notice (présence et extension, jamais le chemin).

    Paramètres :
        result : dictionnaire sérialisé, complété en place.
        item : média ou outil portant `url`.

    Retourne :
        le même dictionnaire, avec `has_file` et `extension`.
    """
    result['has_file'] = bool(item.url)
    # Extension seule (jamais le chemin) : le frontend choisit l'icône ou la vignette.
    result['extension'] = Path(item.url).suffix.lower().lstrip('.') if item.url else ''
    return result


def media_dict(item):
    """Média sérialisé avec ses thématiques, ses informations de fichier et le droit de modification.

    Paramètres :
        item : média.

    Retourne :
        un dictionnaire sérialisable.
    """
    result = file_info(MediaSchema(exclude=['thematiques', 'url']).dump(item), item)
    result['thematiques'] = [tag.id for tag in item.thematiques]
    result['can_edit'] = can_edit_resource(RESSOURCE_MEDIA, item.id)
    return result


def outil_dict(item):
    """Outil sérialisé avec ses informations de fichier et le droit de modification.

    Paramètres :
        item : outil facilitateur.

    Retourne :
        un dictionnaire sérialisable.
    """
    result = file_info(OutilSchema(exclude=['url']).dump(item), item)
    result['can_edit'] = can_edit_resource(RESSOURCE_OUTIL, item.id)
    return result
