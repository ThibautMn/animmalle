"""Suppression de la table taxon_media : TaxHub filtre désormais les taxons illustrés (have-media).

Revision ID: 0015_suppression_taxon_media
Revises: 0014_utilisateurs
"""
from alembic import op
import sqlalchemy as sa

revision = '0015_suppression_taxon_media'
down_revision = '0014_utilisateurs'
branch_labels = None
depends_on = None


def upgrade():
    """Supprime la table `taxon_media`, remplacée par le filtre `have_media` de TaxHub.

    Retourne :
        rien.
    """
    op.drop_table('taxon_media')


def downgrade():
    """Recrée la table `taxon_media` (vide).

    Retourne :
        rien.
    """
    op.create_table('taxon_media',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('cd_ref', sa.Integer(), nullable=False),
    sa.Column('lb_nom', sa.String(length=250), nullable=False),
    sa.Column('nom_vern', sa.Text(), nullable=True),
    sa.Column('nom_valide', sa.Text(), nullable=True),
    sa.Column('group2_inpn', sa.String(length=100), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_taxon_media')),
    sa.UniqueConstraint('cd_ref', name=op.f('uq_taxon_media_cd_ref'))
    )
