"""Nettoyage des champs riches à la sortie (contenus historiques insérés hors API) et commande de nettoyage."""

from base import ApiTestCase
from sqlalchemy import select

from animmalle.cleanup import clean_stored_rich
from animmalle.models import Animation, Media, OutilFacilitateur, RelAnimSequence, Sequence
from animmalle.schemas import sanitize_rich

PIEGE = (
    '<p>Bonjour</p><script>alert(1)</script><img src=x onerror=alert(1)>'
    '<a href="javascript:alert(1)">lien</a><p style="position:fixed;color:red">style</p>'
)
INTERDITS = ('<script', 'onerror', 'javascript:', '<img', 'position')


class SanitizationTests(ApiTestCase):
    """Tests du nettoyage du contenu riche stocké ou saisi."""

    def seed(self):
        """Insère directement en base des contenus dangereux, comme une restauration du dump historique.

        Retourne :
            rien.
        """
        with self.db() as db:
            db.add(
                Animation(
                    id='hist1',
                    titre='Historique',
                    statut=1,
                    description=PIEGE,
                    auteurs='alice',
                    pre_anim=PIEGE,
                    post_anim=PIEGE,
                    objectifs=PIEGE,
                    public_specifique=PIEGE,
                )
            )
            db.add(
                Sequence(
                    id=900,
                    titre='Séquence',
                    objectifs=PIEGE,
                    description=PIEGE,
                    materiel_div=PIEGE,
                    fk_modalite_id=2,
                    fk_approche_id=3,
                    fk_type_seq_id=4,
                    duree_minutes=5,
                )
            )
            db.add(Media(id=900, fk_type_mat_id=6, nom='Média', description=PIEGE, url=''))
            db.add(
                OutilFacilitateur(
                    id=900, fk_type_outil_id=7, nom='Outil', description=PIEGE, variante=PIEGE, materiel=PIEGE, url=''
                )
            )
            db.flush()
            db.add(RelAnimSequence(fk_anim_id='hist1', fk_sequence_id=900))
            db.commit()

    def assertClean(self, payload):
        """Vérifie qu'une réponse ne contient aucun vecteur d'attaque mais garde le texte légitime.

        Paramètres :
            payload : contenu de la réponse (converti en texte).

        Retourne :
            rien.
        """
        text = str(payload)
        for vector in INTERDITS:
            self.assertNotIn(vector, text)
        self.assertIn('Bonjour', text)

    def test_stored_content_is_sanitized_on_output(self):
        """Un contenu stocké dangereux est nettoyé à la sortie de toutes les routes."""
        self.seed()
        self.assertClean(self.client.get('/api/animations/hist1').json)
        self.assertClean(self.client.get('/api/sequences').json)
        self.assertClean(self.client.get('/api/media/900').json)
        self.assertClean(self.client.get('/api/outils/900').json)

    def test_plain_text_is_unchanged_and_sanitizing_is_idempotent(self):
        """Le texte brut est inchangé et le nettoyage est idempotent."""
        plain = 'a < b & c\n\nsecond <img src=x> paragraphe'
        self.assertEqual(sanitize_rich(plain), plain)
        self.assertEqual(sanitize_rich(''), '')
        once = sanitize_rich(PIEGE)
        self.assertEqual(sanitize_rich(once), once)
        clean = '<p>Texte &lt;&amp;&gt;</p>'
        self.assertEqual(sanitize_rich(clean), clean)

    def test_cleanup_command_is_dry_run_by_default(self):
        """La commande de nettoyage est une simulation par défaut."""
        self.seed()
        with self.db() as db:
            expected = {'animation': 1, 'sequence': 1, 'media': 1, 'outil_facilitateur': 1}
            self.assertEqual(clean_stored_rich(db), expected)
            db.rollback()
            self.assertEqual(db.get(Media, 900).description, PIEGE)
            self.assertEqual(clean_stored_rich(db, apply=True), expected)
            db.commit()
        with self.db() as db:
            self.assertClean([row.description for row in db.scalars(select(Media))])
            self.assertClean(db.get(Animation, 'hist1').objectifs)
            self.assertEqual(clean_stored_rich(db, apply=True), dict.fromkeys(expected, 0))
