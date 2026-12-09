"""Outils facilitateurs ajoutés aux séquences (remplace rel_anim_outil, qui les liait à l'animation).

Revision ID: 0012_rel_outil_sequence
Revises: 0011_rel_anim_outil
"""
from alembic import op
import sqlalchemy as sa

revision = '0012_rel_outil_sequence'
down_revision = '0011_rel_anim_outil'
branch_labels = None
depends_on = None


def upgrade():
    """Remplace la relation `rel_anim_outil` par `rel_outil_sequence` (les liens existants ne sont pas repris).

    Retourne :
        rien.
    """
    op.drop_index('ix_rel_anim_outil_fk_outil_id', table_name='rel_anim_outil')
    op.drop_index('ix_rel_anim_outil_fk_anim_id', table_name='rel_anim_outil')
    op.drop_table('rel_anim_outil')
    op.create_table(
        'rel_outil_sequence',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('fk_outil_id', sa.Integer(), nullable=False),
        sa.Column('fk_sequence_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['fk_outil_id'], ['outil_facilitateur.id'], name='fk_rel_outil_sequence_fk_outil_id_outil_facilitateur'),
        sa.ForeignKeyConstraint(['fk_sequence_id'], ['sequence.id'], name='fk_rel_outil_sequence_fk_sequence_id_sequence'),
        sa.PrimaryKeyConstraint('id', name='pk_rel_outil_sequence'),
        sa.UniqueConstraint('fk_outil_id', 'fk_sequence_id', name='uq_rel_outil_sequence_pair'),
    )
    op.create_index('ix_rel_outil_sequence_fk_outil_id', 'rel_outil_sequence', ['fk_outil_id'])
    op.create_index('ix_rel_outil_sequence_fk_sequence_id', 'rel_outil_sequence', ['fk_sequence_id'])


def downgrade():
    """Recrée `rel_anim_outil` (vide) à la place de `rel_outil_sequence`.

    Retourne :
        rien (les migrations ne peuvent pas toujours être inversées : voir la levée d'erreur).
    """
    op.drop_index('ix_rel_outil_sequence_fk_sequence_id', table_name='rel_outil_sequence')
    op.drop_index('ix_rel_outil_sequence_fk_outil_id', table_name='rel_outil_sequence')
    op.drop_table('rel_outil_sequence')
    op.create_table(
        'rel_anim_outil',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('fk_anim_id', sa.String(length=40), nullable=False),
        sa.Column('fk_outil_id', sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(['fk_anim_id'], ['animation.id'], name='fk_rel_anim_outil_fk_anim_id_animation'),
        sa.ForeignKeyConstraint(['fk_outil_id'], ['outil_facilitateur.id'], name='fk_rel_anim_outil_fk_outil_id_outil_facilitateur'),
        sa.PrimaryKeyConstraint('id', name='pk_rel_anim_outil'),
        sa.UniqueConstraint('fk_anim_id', 'fk_outil_id', name='uq_rel_anim_outil_pair'),
    )
    op.create_index('ix_rel_anim_outil_fk_anim_id', 'rel_anim_outil', ['fk_anim_id'])
    op.create_index('ix_rel_anim_outil_fk_outil_id', 'rel_anim_outil', ['fk_outil_id'])
