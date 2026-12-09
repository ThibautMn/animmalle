"""Description des fiches (animation, média, outil) : données lues par `odf.build_odt` et `archive.export_kit`."""

from ..constants import REF_LIEUX, REF_PUBLIC, REF_SAISON, REF_THEMATIQUES, STATUT_LABELS
from .styles import sequence_color

# --- Description des fiches -------------------------------------------------


def animation_fiche(item):
    """Données de la fiche animation dans le même ordre et avec les mêmes libellés que l'écran.

    Paramètres :
        item : animation (séquences, étiquettes et références chargées).

    Retourne :
        un dictionnaire lu par `odf.build_odt` : titre, méta, faits, groupes d'étiquettes, blocs de texte et séquences.
    """
    duration = item.fk_duree.label if item.fk_duree else ''
    minutes = sum(seq.duree_minutes for seq in item.sequences if isinstance(seq.duree_minutes, int))
    sequences_label = str(len(item.sequences))
    if minutes:
        sequences_label += f' ({format_minutes(minutes)})'
    groups = []
    for reference in (REF_THEMATIQUES, REF_SAISON, REF_PUBLIC, REF_LIEUX):
        tags = [tag for tag in item.tags if tag.reference == reference]
        groups.append((group_label(reference), tags))
    sequences = []
    for seq in item.sequences:
        type_label = seq.fk_type_seq.label if getattr(seq, 'fk_type_seq', None) else ''
        sequences.append(
            {
                'titre': seq.titre,
                'color': sequence_color(type_label),
                'partie': type_label,  # écrite dans la bande, pas en pastille
                'chips': [
                    seq.fk_approche.label if seq.fk_approche else '',
                    seq.fk_modalite.label if seq.fk_modalite else '',
                ],
                'duree': format_minutes(seq.duree_minutes),
                'blocks': [
                    ('description', 'Déroulement', seq.description),
                    ('objectifs', 'Objectifs', seq.objectifs),
                    ('materiel', 'Matériel complémentaire', seq.materiel_div),
                ],
                'materiel': list(seq.materiel),
                'outils': [outil_card(outil) for outil in seq.outils],
                'medias': [],
            }
        )
    return {
        'titre': item.titre,
        'meta': ' · '.join(
            part
            for part in (
                STATUT_LABELS.get(item.statut, ''),
                item.auteurs,
                f'modifiée le {item.date_modif}' if item.date_modif else '',
            )
            if part
        ),
        'facts': [
            (label, value)
            for label, value in (('Durée', duration), ('Lieu', item.lieu or ''), ('Séquences', sequences_label))
            if value
        ],
        'tag_groups': groups,
        'blocks': [
            ('description', 'Description', item.description),
            ('objectifs', 'Objectifs', item.objectifs),
            ('pre_anim', 'Avant l’animation', item.pre_anim),
            ('post_anim', 'Après l’animation', item.post_anim),
            ('public_specifique', 'Public spécifique', item.public_specifique),
        ],
        'sequences': sequences,
    }


GROUP_LABELS = {REF_THEMATIQUES: 'Thématiques', REF_SAISON: 'Saison', REF_PUBLIC: 'Public', REF_LIEUX: 'Lieux'}


def group_label(reference):
    """Libellé d'un groupe d'étiquettes.

    Paramètres :
        reference : catégorie du thésaurus.

    Retourne :
        le libellé affiché, ou la catégorie elle-même si elle n'a pas de libellé dédié.
    """
    return GROUP_LABELS.get(reference, reference)


def media_fiche(item):
    """Données de la fiche d'un média, au même format que `animation_fiche`.

    Paramètres :
        item : média.

    Retourne :
        un dictionnaire lu par `odf.build_odt`.
    """
    return {
        'titre': item.nom,
        'meta': f'modifié le {item.date_modif}' if item.date_modif else '',
        'facts': [('Type', item.fk_type_mat.label)] if item.fk_type_mat.label else [],
        'tag_groups': [('Thématiques', list(item.thematiques))],
        'blocks': [('description', 'Description / Consigne', item.description)],
        'sequences': [],
        'materiel': [item],
    }


OUTIL_BLOCKS = (
    ('description', 'Description / Consigne', 'description'),
    ('variante', 'Variante', 'variante'),
    ('materiel', 'Matériel', 'materiel'),
)


def outil_card(item):
    """Encart d'un outil facilitateur placé dans une séquence ; `outil` sert à retrouver son fichier.

    Paramètres :
        item : outil facilitateur.

    Retourne :
        un dictionnaire (titre, méta, badges, blocs, vignette et nom de fichier à compléter).
    """
    return {
        'outil': item,
        'titre': item.nom,
        'meta': f'modifié le {item.date_modif}' if item.date_modif else '',
        'badges': [
            item.fk_type_outil.label if item.fk_type_outil else '',
            item.difficulte.label if item.difficulte else '',
        ],
        'blocks': [(key, label, getattr(item, name)) for key, label, name in OUTIL_BLOCKS],
        'thumb': None,
        'fichier': '',
    }


def outil_fiche(item):
    """Données de la fiche d'un outil facilitateur, au même format que `animation_fiche`.

    Paramètres :
        item : outil facilitateur.

    Retourne :
        un dictionnaire lu par `odf.build_odt`.
    """
    facts = [
        (label, getattr(item, name).label)
        for label, name in (('Type', 'fk_type_outil'), ('Difficulté', 'difficulte'), ('Catégorie', 'fk_type_mat_outil'))
        if getattr(item, name, None) is not None and getattr(item, name).label
    ]
    return {
        'titre': item.nom,
        'meta': f'modifié le {item.date_modif}' if item.date_modif else '',
        'facts': facts,
        'tag_groups': [],
        'blocks': [
            ('description', 'Description / Consigne', item.description),
            ('variante', 'Variante', item.variante),
            ('materiel', 'Matériel', item.materiel),
        ],
        'sequences': [],
        'materiel': [item],
    }


def format_minutes(minutes):
    """Durée lisible.

    Paramètres :
        minutes : nombre de minutes.

    Retourne :
        par exemple « 45 min », « 1 h 30 », « 2 h » ; chaîne vide si la durée est absente ou nulle.
    """
    if not isinstance(minutes, int) or minutes <= 0:
        return ''
    if minutes < 60:
        return f'{minutes} min'
    return f'{minutes // 60} h {minutes % 60:02d}' if minutes % 60 else f'{minutes // 60} h'
