"""Constantes métier partagées (valeurs stockées en base ou échangées avec le frontend : ne pas les modifier)."""

from enum import IntEnum


class Statut(IntEnum):
    """Statut d'une animation (colonne `animation.statut`) ; un IntEnum se compare et se sérialise comme un entier."""

    VALIDEE = 1
    A_VALIDER = 2
    BROUILLON = 3
    ARCHIVEE = 4


STATUT_LABELS = {
    Statut.VALIDEE: 'Validée',
    Statut.A_VALIDER: 'À valider',
    Statut.BROUILLON: 'Brouillon',
    Statut.ARCHIVEE: 'Archivée',
}

# Familles du thésaurus (colonne `thesaurus.reference`).
REF_DUREE = 'ref.duree'
REF_TYPE_MAT = 'ref.type_mat'
REF_TYPE_OUTIL = 'ref.type_outil'
REF_DIFFICULTE = 'ref.difficulte'
REF_THEMATIQUES = 'ref.thematiques'
REF_MODALITES = 'ref.modalites'
REF_APPROCHES = 'ref.approches'
REF_TYPE_SEQ = 'ref.type_seq'
REF_SAISON = 'ref.saison'
REF_PUBLIC = 'ref.public'
REF_LIEUX = 'ref.lieux'

# Types d'événements d'usage (colonne `evenement_usage.type`).
EVENT_CONNEXION = 'connexion'
EVENT_CONSULTATION = 'consultation'
EVENT_TELECHARGEMENT = 'telechargement'

# Ressources (colonnes `evenement_usage.ressource` et `proprietaire.ressource`).
RESSOURCE_ANIMATION = 'animation'
RESSOURCE_MEDIA = 'media'
RESSOURCE_OUTIL = 'outil'
