"""Rattachement des animations et commentaires au compte de leur auteur (et non plus au seul nom affiché).

Les lignes existantes gardent `fk_auteur_id` à NULL : le nom reste leur seul repère jusqu'au rattachement
explicite (`python -m animmalle.auteurs`, jamais lancé par la migration).

Revision ID: 0017_auteur_compte
Revises: 0016_tentative_connexion
"""
from alembic import op
import sqlalchemy as sa

revision = '0017_auteur_compte'
down_revision = '0016_tentative_connexion'
branch_labels = None
depends_on = None


def upgrade():
    """Ajoute le rattachement des animations et commentaires au compte de leur auteur (colonnes `fk_auteur_id`, laissées à NULL).

    Retourne :
        rien.
    """
    for table in ('animation', 'commentaire'):
        op.add_column(table, sa.Column('fk_auteur_id', sa.Integer(), nullable=True))
        op.create_foreign_key(
            op.f(f'fk_{table}_fk_auteur_id_utilisateur'), table, 'utilisateur', ['fk_auteur_id'], ['id'],
            ondelete='SET NULL',
        )
        op.create_index(op.f(f'ix_{table}_fk_auteur_id'), table, ['fk_auteur_id'], unique=False)


def downgrade():
    """Supprime le rattachement des animations et commentaires à un compte.

    Retourne :
        rien.
    """
    for table in ('commentaire', 'animation'):
        op.drop_index(op.f(f'ix_{table}_fk_auteur_id'), table_name=table)
        op.drop_constraint(op.f(f'fk_{table}_fk_auteur_id_utilisateur'), table, type_='foreignkey')
        op.drop_column(table, 'fk_auteur_id')
