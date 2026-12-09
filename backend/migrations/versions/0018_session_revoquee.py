"""Sessions révoquées à la déconnexion (cookie signé rejoué refusé jusqu'à l'expiration absolue).

Revision ID: 0018_session_revoquee
Revises: 0017_auteur_compte
"""
from alembic import op
import sqlalchemy as sa

revision = '0018_session_revoquee'
down_revision = '0017_auteur_compte'
branch_labels = None
depends_on = None


def upgrade():
    """Crée la table des sessions révoquées à la déconnexion.

    Retourne :
        rien.
    """
    op.create_table('session_revoquee',
    sa.Column('sid', sa.String(length=43), nullable=False),
    sa.Column('expire', sa.DateTime(), nullable=False),
    sa.PrimaryKeyConstraint('sid', name=op.f('pk_session_revoquee'))
    )
    op.create_index(op.f('ix_session_revoquee_expire'), 'session_revoquee', ['expire'], unique=False)


def downgrade():
    """Supprime la table des sessions révoquées.

    Retourne :
        rien.
    """
    op.drop_index(op.f('ix_session_revoquee_expire'), table_name='session_revoquee')
    op.drop_table('session_revoquee')
