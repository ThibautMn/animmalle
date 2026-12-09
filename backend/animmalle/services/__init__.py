"""Services métier : écritures et règles d'accès, sans commit implicite (les routes valident la transaction).

Les routes importent le paquet sous le nom `svc` ; les noms publics sont réexportés ici.
"""

from .animations import change_author, delete_animation, orphan_sequence, save_animation, validate_animation
from .catalogue import (
    attach_file,
    create_media,
    create_outil,
    delete_media,
    delete_outil,
    detach_file,
    save_media,
    save_outil,
    taxhub_fields,
)
from .commentaires import add_comment, remove_comment
from .common import apply_fields, get, reference, replace_links, touch
from .droits import (
    authored_by_me,
    can_edit_resource,
    claim,
    edit_animation,
    is_author,
    read_animation,
    release,
    require_owner,
    visible_animations,
)
from .serialization import animation_dict, file_info, media_dict, outil_dict, sequence_dict
from .thesaurus import create_tag, delete_tag, label_shared, move_tag, rename_tag, tool_type_code

__all__ = [
    'add_comment',
    'animation_dict',
    'apply_fields',
    'attach_file',
    'detach_file',
    'authored_by_me',
    'can_edit_resource',
    'change_author',
    'claim',
    'create_media',
    'create_outil',
    'create_tag',
    'delete_animation',
    'delete_media',
    'delete_outil',
    'delete_tag',
    'edit_animation',
    'file_info',
    'get',
    'is_author',
    'label_shared',
    'media_dict',
    'move_tag',
    'orphan_sequence',
    'outil_dict',
    'read_animation',
    'reference',
    'release',
    'remove_comment',
    'rename_tag',
    'replace_links',
    'require_owner',
    'save_animation',
    'save_media',
    'save_outil',
    'sequence_dict',
    'taxhub_fields',
    'tool_type_code',
    'touch',
    'validate_animation',
    'visible_animations',
]
