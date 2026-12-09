"""Comptes utilisateurs, droits et propriétaires des médias et outils facilitateurs.

Revision ID: 0014_utilisateurs
Revises: 0013_index_recherche_replie
"""
from alembic import op
import sqlalchemy as sa

revision = '0014_utilisateurs'
down_revision = '0013_index_recherche_replie'
branch_labels = None
depends_on = None


def upgrade():
    """Crée les tables des comptes utilisateurs et des propriétaires de médias et d'outils.

    Retourne :
        rien.
    """
    op.create_table(
        'utilisateur',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('origine', sa.String(length=10), nullable=False),
        sa.Column('identifiant', sa.String(length=254), nullable=False),
        sa.Column('nom', sa.String(length=100), nullable=False),
        sa.Column('email', sa.String(length=254), nullable=True),
        sa.Column('role', sa.String(length=20), server_default=sa.text("'animateur'"), nullable=False),
        sa.Column('admin_annuaire', sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column('mot_de_passe', sa.String(length=255), nullable=True),
        sa.Column('jeton_hash', sa.String(length=64), nullable=True),
        sa.Column('jeton_expiration', sa.DateTime(), nullable=True),
        sa.Column('jeton_envoi', sa.DateTime(), nullable=True),
        sa.Column('version_session', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('date_creation', sa.DateTime(), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
        sa.Column('derniere_connexion', sa.DateTime(), nullable=True),
        sa.CheckConstraint("origine IN ('annuaire', 'externe')", name=op.f('ck_utilisateur_origine')),
        sa.CheckConstraint("role IN ('administrateur', 'animateur', 'visiteur')", name=op.f('ck_utilisateur_role')),
        sa.PrimaryKeyConstraint('id', name='pk_utilisateur'),
        sa.UniqueConstraint('origine', 'identifiant', name='uq_utilisateur_origine_identifiant'),
        sa.UniqueConstraint('email', name='uq_utilisateur_email'),
        sa.UniqueConstraint('jeton_hash', name='uq_utilisateur_jeton_hash'),
    )
    op.create_table(
        'proprietaire',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('fk_utilisateur_id', sa.Integer(), nullable=False),
        sa.Column('ressource', sa.String(length=20), nullable=False),
        sa.Column('ressource_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['fk_utilisateur_id'], ['utilisateur.id'],
                                name='fk_proprietaire_fk_utilisateur_id_utilisateur', ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name='pk_proprietaire'),
        sa.UniqueConstraint('ressource', 'ressource_id', name='uq_proprietaire_ressource'),
    )
    op.create_index('ix_proprietaire_fk_utilisateur_id', 'proprietaire', ['fk_utilisateur_id'])


def downgrade():
    """Supprime les tables des propriétaires et des comptes utilisateurs.

    Retourne :
        rien.
    """
    op.drop_index('ix_proprietaire_fk_utilisateur_id', table_name='proprietaire')
    op.drop_table('proprietaire')
    op.drop_table('utilisateur')
