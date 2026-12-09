"""Compteurs de limitation de débit : échecs de connexion et requêtes coûteuses.

Revision ID: 0016_tentative_connexion
Revises: 0015_suppression_taxon_media
"""
from alembic import op
import sqlalchemy as sa

revision = '0016_tentative_connexion'
down_revision = '0015_suppression_taxon_media'
branch_labels = None
depends_on = None


def upgrade():
    """Crée la table des compteurs de limitation de débit.

    Retourne :
        rien.
    """
    op.create_table('tentative_connexion',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('cle', sa.String(length=80), nullable=False),
    sa.Column('date', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_tentative_connexion'))
    )
    op.create_index('ix_tentative_connexion_cle_date', 'tentative_connexion', ['cle', 'date'], unique=False)


def downgrade():
    """Supprime la table des compteurs de limitation de débit.

    Retourne :
        rien.
    """
    op.drop_index('ix_tentative_connexion_cle_date', table_name='tentative_connexion')
    op.drop_table('tentative_connexion')
