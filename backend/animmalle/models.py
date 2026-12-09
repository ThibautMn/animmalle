"""Schéma métier historique adapté à PostgreSQL, sans connexion implicite."""

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    false,
    text,
)
from sqlalchemy.orm import DeclarativeBase, mapped_column, relationship

from .search import searchable


def search_column(*names):
    """Colonne générée (stockée) du texte replié des colonnes `names`, pour la recherche ; jamais chargée d'office.

    Paramètres :
        *names : noms des colonnes dont le contenu est concaténé et replié (sans accents ni majuscules).

    Retourne :
        la colonne SQLAlchemy calculée par la base (`Computed`, persistée, différée).
    """
    return mapped_column(Text, Computed(searchable(*names), persisted=True), deferred=True)


class Base(DeclarativeBase):
    """Base déclarative de tous les modèles ; impose une convention de nommage stable des contraintes et index
    (utile à Alembic)."""

    metadata = MetaData(
        naming_convention={
            'pk': 'pk_%(table_name)s',
            'fk': 'fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s',
            'uq': 'uq_%(table_name)s_%(column_0_name)s',
            'ix': 'ix_%(table_name)s_%(column_0_name)s',
        }
    )


class Thesaurus(Base):
    """Terme du thésaurus (durées, modalités, approches, types de séquence, étiquettes…), regroupé par `reference`."""

    __tablename__ = 'thesaurus'
    __table_args__ = (UniqueConstraint('label'),)

    id = mapped_column(Integer, primary_key=True)
    reference = mapped_column(Text, nullable=True, default='', server_default=text("''"))
    label = mapped_column(String(80), nullable=True)
    code = mapped_column(Text, nullable=True, default='', server_default=text("''"))
    # Ordre d'affichage parmi les termes de même référence (formulaires, listes de cases à cocher).
    position = mapped_column(Integer, nullable=False, default=0, server_default=text('0'))


class Animation(Base):
    """Fiche d'animation : titre, auteur, textes, durée, séquences, étiquettes et commentaires."""

    __tablename__ = 'animation'
    __table_args__ = (
        Index(
            'ix_animation_recherche_trgm',
            'recherche',
            postgresql_using='gin',
            postgresql_ops={'recherche': 'gin_trgm_ops'},
        ),
        Index(
            'ix_animation_recherche_liste_trgm',
            'recherche_liste',
            postgresql_using='gin',
            postgresql_ops={'recherche_liste': 'gin_trgm_ops'},
        ),
    )

    id = mapped_column(String(40), primary_key=True)
    titre = mapped_column(String(100), nullable=False)
    statut = mapped_column(Integer, nullable=False)
    description = mapped_column(Text, nullable=False)
    auteurs = mapped_column(Text, nullable=False)
    # Compte auteur (droits) ; `auteurs` n'est que le nom affiché. Absent pour les lignes historiques :
    # le nom fait alors foi.
    fk_auteur_id = mapped_column(Integer, ForeignKey('utilisateur.id', ondelete='SET NULL'), index=True, nullable=True)
    pre_anim = mapped_column(Text, nullable=False)
    post_anim = mapped_column(Text, nullable=False)
    objectifs = mapped_column(Text, nullable=False)
    lieu = mapped_column(Text, nullable=True)
    fk_duree_id = mapped_column(Integer, ForeignKey('thesaurus.id'), index=True, nullable=True)
    public_specifique = mapped_column(Text, nullable=False)
    date_modif = mapped_column(Date, nullable=True, server_default=text('CURRENT_DATE'))
    fk_duree = relationship('Thesaurus', foreign_keys=[fk_duree_id])
    sequences = relationship('Sequence', secondary='rel_anim_sequence', viewonly=True, order_by='RelAnimSequence.id')
    tags = relationship('Thesaurus', secondary='rel_anim_tag', viewonly=True)
    commentaires = relationship('Commentaire', back_populates='fk_id_anim', passive_deletes='all')
    # Textes repliés de la recherche générale (tout le contenu) et de la liste (titre, description, objectifs).
    recherche = search_column(
        'titre', 'description', 'objectifs', 'pre_anim', 'post_anim', 'lieu', 'public_specifique', 'auteurs'
    )
    recherche_liste = search_column('titre', 'description', 'objectifs')


class Sequence(Base):
    """Séquence d'une animation : modalité, approche, type, durée, matériel (médias) et outils facilitateurs."""

    __tablename__ = 'sequence'
    __table_args__ = (
        Index(
            'ix_sequence_recherche_trgm',
            'recherche',
            postgresql_using='gin',
            postgresql_ops={'recherche': 'gin_trgm_ops'},
        ),
    )

    id = mapped_column(Integer, primary_key=True)
    titre = mapped_column(String(100), nullable=False)
    objectifs = mapped_column(Text, nullable=False)
    fk_modalite_id = mapped_column(Integer, ForeignKey('thesaurus.id'), index=True, nullable=False)
    fk_approche_id = mapped_column(Integer, ForeignKey('thesaurus.id'), index=True, nullable=False)
    description = mapped_column(Text, nullable=False)
    materiel_div = mapped_column(Text, nullable=False)
    duree_minutes = mapped_column(Integer, nullable=False)
    fk_type_seq_id = mapped_column(Integer, ForeignKey('thesaurus.id'), index=True, nullable=False)
    fk_modalite = relationship('Thesaurus', foreign_keys=[fk_modalite_id])
    fk_approche = relationship('Thesaurus', foreign_keys=[fk_approche_id])
    fk_type_seq = relationship('Thesaurus', foreign_keys=[fk_type_seq_id])
    materiel = relationship('Media', secondary='rel_media_sequence', viewonly=True)
    outils = relationship(
        'OutilFacilitateur', secondary='rel_outil_sequence', viewonly=True, order_by='RelOutilSequence.id'
    )
    recherche = search_column('titre', 'objectifs', 'description', 'materiel_div')


class Media(Base):
    """Média de la médiathèque (image, vidéo, document…), issu des lignes `ref.type_mat` de `mat_peda`."""

    __tablename__ = 'media'
    __table_args__ = (
        Index(
            'ix_media_recherche_trgm', 'recherche', postgresql_using='gin', postgresql_ops={'recherche': 'gin_trgm_ops'}
        ),
    )

    id = mapped_column(Integer, primary_key=True)
    fk_type_mat_id = mapped_column(Integer, ForeignKey('thesaurus.id'), index=True, nullable=False)
    nom = mapped_column(String(100), nullable=False)
    description = mapped_column(Text, nullable=False)
    url = mapped_column(String(250), nullable=False)
    date_modif = mapped_column(Date, nullable=True, server_default=text('CURRENT_DATE'))
    fk_type_mat = relationship('Thesaurus', foreign_keys=[fk_type_mat_id])
    sequence = relationship('Sequence', secondary='rel_media_sequence', viewonly=True)
    thematiques = relationship('Thesaurus', secondary='rel_media_thematique', viewonly=True)
    recherche = search_column('nom', 'description')


class OutilFacilitateur(Base):
    """Outil facilitateur, issu des lignes `ref.type_outil` de `mat_peda`."""

    __tablename__ = 'outil_facilitateur'
    __table_args__ = (
        Index(
            'ix_outil_facilitateur_recherche_trgm',
            'recherche',
            postgresql_using='gin',
            postgresql_ops={'recherche': 'gin_trgm_ops'},
        ),
    )

    id = mapped_column(Integer, primary_key=True)
    fk_type_outil_id = mapped_column(Integer, ForeignKey('thesaurus.id'), index=True, nullable=False)
    nom = mapped_column(String(100), nullable=False)
    description = mapped_column(Text, nullable=False)
    url = mapped_column(String(250), nullable=False)
    variante = mapped_column(Text, nullable=False)
    difficulte_id = mapped_column(Integer, ForeignKey('thesaurus.id'), index=True, nullable=True)
    materiel = mapped_column(Text, nullable=False)
    date_modif = mapped_column(Date, nullable=True, server_default=text('CURRENT_DATE'))
    # Type du média (ref.type_mat) associé à l'outil quand il a un fichier.
    fk_type_mat_outil_id = mapped_column(Integer, ForeignKey('thesaurus.id'), index=True, nullable=True)
    fk_type_outil = relationship('Thesaurus', foreign_keys=[fk_type_outil_id])
    difficulte = relationship('Thesaurus', foreign_keys=[difficulte_id])
    fk_type_mat_outil = relationship('Thesaurus', foreign_keys=[fk_type_mat_outil_id])
    recherche = search_column('nom', 'description', 'variante', 'materiel')


class Commentaire(Base):
    """Commentaire laissé sur une animation, avec le nom de son auteur et, si connu, son compte."""

    __tablename__ = 'commentaire'

    id = mapped_column(Integer, primary_key=True)
    fk_id_anim_id = mapped_column(String(40), ForeignKey('animation.id'), index=True, nullable=False)
    date = mapped_column(Date, nullable=False)
    auteur = mapped_column(String(100), nullable=False)
    fk_auteur_id = mapped_column(Integer, ForeignKey('utilisateur.id', ondelete='SET NULL'), index=True, nullable=True)
    commentaire = mapped_column(Text, nullable=False)
    fk_id_anim = relationship('Animation', foreign_keys=[fk_id_anim_id], back_populates='commentaires')


class RelAnimSequence(Base):
    """Relation animation ↔ séquence (l'identifiant de la relation fixe l'ordre des séquences)."""

    __tablename__ = 'rel_anim_sequence'
    __table_args__ = (UniqueConstraint('fk_anim_id', 'fk_sequence_id', name='uq_rel_anim_sequence_pair'),)

    id = mapped_column(Integer, primary_key=True)
    fk_anim_id = mapped_column(String(40), ForeignKey('animation.id'), index=True, nullable=False)
    fk_sequence_id = mapped_column(Integer, ForeignKey('sequence.id'), index=True, nullable=False)
    fk_anim = relationship('Animation', foreign_keys=[fk_anim_id])
    fk_sequence = relationship('Sequence', foreign_keys=[fk_sequence_id])


class RelAnimTag(Base):
    """Relation animation ↔ étiquette du thésaurus."""

    __tablename__ = 'rel_anim_tag'
    __table_args__ = (UniqueConstraint('fk_anim_id', 'fk_thes_id', name='uq_rel_anim_tag_pair'),)

    id = mapped_column(Integer, primary_key=True)
    fk_anim_id = mapped_column(String(40), ForeignKey('animation.id'), index=True, nullable=False)
    fk_thes_id = mapped_column(Integer, ForeignKey('thesaurus.id'), index=True, nullable=False)
    fk_anim = relationship('Animation', foreign_keys=[fk_anim_id])
    fk_thes = relationship('Thesaurus', foreign_keys=[fk_thes_id])


class RelMediaSequence(Base):
    """Relation média ↔ séquence (matériel utilisé par la séquence)."""

    __tablename__ = 'rel_media_sequence'
    __table_args__ = (UniqueConstraint('fk_media_id', 'fk_sequence_id', name='uq_rel_media_sequence_pair'),)

    id = mapped_column(Integer, primary_key=True)
    fk_media_id = mapped_column(Integer, ForeignKey('media.id'), index=True, nullable=False)
    fk_sequence_id = mapped_column(Integer, ForeignKey('sequence.id'), index=True, nullable=False)
    fk_media = relationship('Media', foreign_keys=[fk_media_id])
    fk_sequence = relationship('Sequence', foreign_keys=[fk_sequence_id])


class RelMediaThematique(Base):
    """Relation média ↔ thématique du thésaurus."""

    __tablename__ = 'rel_media_thematique'
    __table_args__ = (UniqueConstraint('fk_media_id', 'fk_thes_id', name='uq_rel_media_thematique_pair'),)

    id = mapped_column(Integer, primary_key=True)
    fk_media_id = mapped_column(Integer, ForeignKey('media.id'), index=True, nullable=False)
    fk_thes_id = mapped_column(Integer, ForeignKey('thesaurus.id'), index=True, nullable=False)
    fk_media = relationship('Media', foreign_keys=[fk_media_id])
    fk_thes = relationship('Thesaurus', foreign_keys=[fk_thes_id])


# Tables propres à la nouvelle application : absentes du dump historique, donc ignorées par la restauration.
APPLICATION_TABLES = frozenset(
    {'evenement_usage', 'rel_outil_sequence', 'utilisateur', 'proprietaire', 'tentative_connexion', 'session_revoquee'}
)

ROLES = ('administrateur', 'animateur', 'visiteur')


class EvenementUsage(Base):
    """Connexion, consultation ou téléchargement, pour les statistiques (aucune donnée personnelle)."""

    __tablename__ = 'evenement_usage'

    id = mapped_column(Integer, primary_key=True)
    date = mapped_column(DateTime, nullable=False, index=True, server_default=text('CURRENT_TIMESTAMP'))
    type = mapped_column(String(20), nullable=False)  # EVENT_* de constants.py
    ressource = mapped_column(String(20), nullable=True)  # RESSOURCE_* de constants.py
    ressource_id = mapped_column(String(40), nullable=True)


class RelOutilSequence(Base):
    """Outil facilitateur ajouté à une séquence ; l'ordre est porté par l'identifiant de la relation."""

    __tablename__ = 'rel_outil_sequence'
    __table_args__ = (UniqueConstraint('fk_outil_id', 'fk_sequence_id', name='uq_rel_outil_sequence_pair'),)

    id = mapped_column(Integer, primary_key=True)
    fk_outil_id = mapped_column(Integer, ForeignKey('outil_facilitateur.id'), index=True, nullable=False)
    fk_sequence_id = mapped_column(Integer, ForeignKey('sequence.id'), index=True, nullable=False)
    fk_outil = relationship('OutilFacilitateur', foreign_keys=[fk_outil_id])
    fk_sequence = relationship('Sequence', foreign_keys=[fk_sequence_id])


class Utilisateur(Base):
    """Compte connu de l'application : personne de l'annuaire déjà connectée, ou compte extérieur."""

    __tablename__ = 'utilisateur'
    __table_args__ = (
        UniqueConstraint('origine', 'identifiant', name='uq_utilisateur_origine_identifiant'),
        UniqueConstraint('email'),
        UniqueConstraint('jeton_hash'),
        CheckConstraint("origine IN ('annuaire', 'externe')", name='ck_utilisateur_origine'),
        CheckConstraint("role IN ('administrateur', 'animateur', 'visiteur')", name='ck_utilisateur_role'),
    )

    id = mapped_column(Integer, primary_key=True)
    origine = mapped_column(String(10), nullable=False)  # annuaire (organisme PNC) | externe
    identifiant = mapped_column(String(254), nullable=False)  # login de l'annuaire, ou e-mail du compte extérieur
    nom = mapped_column(String(100), nullable=False)
    email = mapped_column(String(254), nullable=True)  # en minuscules ; absent si l'annuaire n'en fournit pas
    role = mapped_column(String(20), nullable=False, default='animateur', server_default=text("'animateur'"))
    # Membre d'un groupe `auth.admin_groups` à sa dernière connexion : administrateur quel que soit `role`.
    admin_annuaire = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    # Comptes extérieurs uniquement : mot de passe haché et lien à usage unique (empreinte seule) pour le définir.
    mot_de_passe = mapped_column(String(255), nullable=True)
    jeton_hash = mapped_column(String(64), nullable=True)
    jeton_expiration = mapped_column(DateTime, nullable=True)
    jeton_envoi = mapped_column(DateTime, nullable=True)
    # Incrémentée à chaque changement de mot de passe : les sessions antérieures sont refusées.
    version_session = mapped_column(Integer, nullable=False, default=0, server_default=text('0'))
    date_creation = mapped_column(DateTime, nullable=False, server_default=text('CURRENT_TIMESTAMP'))
    derniere_connexion = mapped_column(DateTime, nullable=True)


class Proprietaire(Base):
    """Compte ayant créé un média ou un outil facilitateur ; sans ligne, seul un administrateur le modifie."""

    __tablename__ = 'proprietaire'
    __table_args__ = (UniqueConstraint('ressource', 'ressource_id', name='uq_proprietaire_ressource'),)

    id = mapped_column(Integer, primary_key=True)
    fk_utilisateur_id = mapped_column(
        Integer, ForeignKey('utilisateur.id', ondelete='CASCADE'), index=True, nullable=False
    )
    ressource = mapped_column(String(20), nullable=False)  # media | outil
    ressource_id = mapped_column(Integer, nullable=False)


class TentativeConnexion(Base):
    """Échec de connexion ou requête coûteuse récente, pour limiter le débit (voir `ratelimit.py`).

    `cle` ne contient jamais de login ni de mot de passe en clair : préfixe de portée + IP ou empreinte.
    """

    __tablename__ = 'tentative_connexion'
    __table_args__ = (Index('ix_tentative_connexion_cle_date', 'cle', 'date'),)

    id = mapped_column(Integer, primary_key=True)
    cle = mapped_column(String(80), nullable=False)
    date = mapped_column(DateTime, nullable=False)


class SessionRevoquee(Base):
    """Session fermée par l'utilisateur avant son expiration : le cookie signé rejoué est alors refusé.

    `sid` est l'identifiant aléatoire porté par la session ; la ligne n'est utile que jusqu'à `expire`
    (fin de la durée absolue de la session), puis purgée.
    """

    __tablename__ = 'session_revoquee'

    sid = mapped_column(String(43), primary_key=True)
    expire = mapped_column(DateTime, nullable=False, index=True)
