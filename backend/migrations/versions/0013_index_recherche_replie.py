"""Texte de recherche replié (minuscules, sans accents) stocké et indexé en trigrammes.

Les index 0002, 0006 et 0009 portaient sur les colonnes brutes alors que la recherche filtre sur
`lower(translate(...))` : PostgreSQL ne pouvait pas les utiliser et recalculait `translate` sur chaque ligne
à chaque recherche (environ 0,3 ms par séquence). Les colonnes générées `recherche` portent ce texte, calculé
à l'écriture ; chacune a un index GIN trigramme. Leur expression doit rester identique à celle des modèles
(`animmalle.search.searchable`), ce que vérifie le test du schéma.

Revision ID: 0013_index_recherche_replie
Revises: 0012_rel_outil_sequence
"""
from alembic import op
import sqlalchemy as sa

revision = '0013_index_recherche_replie'
down_revision = '0012_rel_outil_sequence'
branch_labels = None
depends_on = None

# Copie figée de animmalle.search._ACCENTED et _PLAIN.
ACCENTED = ('ÀÁÂÃÄÅÇÈÉÊËÌÍÎÏÑÒÓÔÕÖÙÚÛÜÝàáâãäåçèéêëìíîïñòóôõöùúûüýÿĀāĂăĄąĆćĈĉĊċČčĎďĒēĔĕĖėĘęĚěĜĝĞğĠġĢģĤĥĨĩĪīĬĭĮįİĴĵĶķ'
            'ĹĺĻļĽľŃńŅņŇňŌōŎŏŐőŔŕŖŗŘřŚśŜŝŞşŠšŢţŤťŨũŪūŬŭŮůŰűŲųŴŵŶŷŸŹźŻżŽž')
PLAIN = ('aaaaaaceeeeiiiinooooouuuuyaaaaaaceeeeiiiinooooouuuuyyaaaaaaccccccccddeeeeeeeeeegggggggghhiiiiiiiiijjkk'
         'llllllnnnnnnoooooorrrrrrssssssssttttuuuuuuuuuuuuwwyyyzzzzzz')

# (table, colonne générée) : colonnes concaténées. Copie figée des colonnes `recherche*` des modèles.
SEARCH_COLUMNS = {
    ('animation', 'recherche'): ('titre', 'description', 'objectifs', 'pre_anim', 'post_anim', 'lieu',
                                 'public_specifique', 'auteurs'),
    ('animation', 'recherche_liste'): ('titre', 'description', 'objectifs'),
    ('sequence', 'recherche'): ('titre', 'objectifs', 'description', 'materiel_div'),
    ('outil_facilitateur', 'recherche'): ('nom', 'description', 'variante', 'materiel'),
    ('media', 'recherche'): ('nom', 'description'),
}

# Index des colonnes brutes, inutilisables par la recherche : (nom, table, colonne).
RAW_INDEXES = [
    ('ix_animation_titre_trgm', 'animation', 'titre'),
    ('ix_animation_description_trgm', 'animation', 'description'),
    ('ix_animation_objectifs_trgm', 'animation', 'objectifs'),
    ('ix_media_nom_trgm', 'media', 'nom'),
    ('ix_media_description_trgm', 'media', 'description'),
    ('ix_outil_facilitateur_nom_trgm', 'outil_facilitateur', 'nom'),
    ('ix_outil_facilitateur_description_trgm', 'outil_facilitateur', 'description'),
    ('ix_outil_facilitateur_variante_trgm', 'outil_facilitateur', 'variante'),
    ('ix_outil_facilitateur_materiel_trgm', 'outil_facilitateur', 'materiel'),
]


def folded_expression(columns):
    """SQL PostgreSQL de `searchable(*columns)` : texte des colonnes concaténé, minuscule et sans accents.

    Paramètres :
        columns : noms des colonnes à concaténer.

    Retourne :
        l'expression SQL (texte).
    """
    text = " || ' ' || ".join(f"coalesce({column}, '')" for column in columns)
    return f"lower(translate({text}, '{ACCENTED}', '{PLAIN}'))"


def index_name(table, column):
    """Nom de l'index trigramme d'une colonne de recherche.

    Paramètres :
        table : nom de la table.
        column : nom de la colonne.

    Retourne :
        le nom de l'index (`ix_<table>_<colonne>_trgm`).
    """
    return f'ix_{table}_{column}_trgm'


def upgrade():
    """Ajoute les colonnes générées de texte replié et leurs index trigramme, puis supprime les index des colonnes brutes.

    Retourne :
        rien.
    """
    op.execute('CREATE EXTENSION IF NOT EXISTS pg_trgm')
    for (table, column), columns in SEARCH_COLUMNS.items():
        op.add_column(table, sa.Column(column, sa.Text(), sa.Computed(sa.text(folded_expression(columns)), persisted=True),
                                       nullable=True))
        op.create_index(index_name(table, column), table, [column], unique=False, postgresql_using='gin',
                        postgresql_ops={column: 'gin_trgm_ops'})
    for name, _table, _column in RAW_INDEXES:
        op.execute(f'DROP INDEX IF EXISTS {name}')


def downgrade():
    """Recrée les index des colonnes brutes puis supprime les colonnes générées de texte replié.

    Retourne :
        rien.
    """
    for name, table, column in RAW_INDEXES:
        op.execute(f'CREATE INDEX {name} ON {table} USING gin ({column} gin_trgm_ops)')
    for (table, column) in SEARCH_COLUMNS:
        op.drop_index(index_name(table, column), table_name=table)
        op.drop_column(table, column)
