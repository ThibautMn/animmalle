"""Contrats JSON : identifiants étrangers explicites, champs inconnus refusés."""

import re

import nh3
from marshmallow import EXCLUDE, Schema, ValidationError, fields, validate, validates_schema

from .constants import Statut
from .files import has_pictogram, label_error
from .models import ROLES
from .oidc import RE_VERIFIER

RICH_TAGS = {
    'span',
    'i',
    'hr',
    'table',
    'thead',
    'tbody',
    'tr',
    'th',
    'td',
    'colgroup',
    'col',
    'p',
    'br',
    'strong',
    'em',
    'u',
    's',
    'ul',
    'ol',
    'li',
    'a',
    'h1',
    'h2',
    'h3',
    'blockquote',
}


ICON_CLASS = re.compile(r'^pi pi-[a-z0-9-]+$')


def rich_attribute(tag, attribute, value):
    # une icône n'a que sa classe PrimeIcons ; les autres éléments, ni classe ni script
    if tag == 'i':
        return value if attribute == 'class' and ICON_CLASS.match(value) else None
    return value


# Même critère que `toRichHtml` (frontend/lib/richtext.mjs) : sans balise reconnue, le texte est du texte brut
# que le frontend échappe lui-même ; avec balise, il est injecté tel quel (v-html) et doit donc être nettoyé.
HTML_TAG = re.compile(r'<(p|br|ul|ol|li|strong|em|u|a|h[1-6]|b|i|table|hr)(\s[^>]*)?/?>', re.IGNORECASE)


def clean_rich(value):
    """HTML réduit aux éléments et attributs que produit l'éditeur WYSIWYG."""
    return nh3.clean(
        value,
        tags=RICH_TAGS,
        attributes={
            'a': {'href'},
            'i': {'class'},
            'table': {'style'},
            'col': {'style'},
            'th': {'colspan', 'rowspan', 'data-colwidth'},
            'td': {'colspan', 'rowspan', 'data-colwidth'},
            'span': {'style'},
            'p': {'style'},
            'h1': {'style'},
            'h2': {'style'},
            'h3': {'style'},
        },
        filter_style_properties={'color', 'text-align', 'font-size', 'width', 'min-width'},
        attribute_filter=rich_attribute,
        url_schemes={'http', 'https', 'mailto'},
        link_rel='noopener noreferrer',
    )


def sanitize_rich(value):
    """Nettoie un champ riche déjà stocké : le HTML est réduit, le texte brut (sans balise) reste inchangé.

    Idempotente sur un contenu déjà propre (pas de double échappement du texte brut).
    """
    if not isinstance(value, str) or not HTML_TAG.search(value):
        return value
    return clean_rich(value)


class RichText(fields.String):
    """Texte issu de l'éditeur WYSIWYG : HTML nettoyé à l'entrée et à la sortie ; le texte brut reste inchangé."""

    def _serialize(self, value, attr, obj, **kwargs):
        return sanitize_rich(super()._serialize(value, attr, obj, **kwargs))

    def _deserialize(self, value, attr, data, **kwargs):
        return clean_rich(super()._deserialize(value, attr, data, **kwargs))


def text_field(limit=100000, **kwargs):
    return fields.String(validate=validate.Length(max=limit), **kwargs)


def rich_field(limit=100000, **kwargs):
    return RichText(validate=validate.Length(max=limit), **kwargs)


def identifier(**kwargs):
    return fields.Integer(strict=True, validate=validate.Range(min=1), **kwargs)


class LoginSchema(Schema):
    login = fields.String(required=True, validate=validate.Length(min=1, max=254))
    password = fields.String(required=True, validate=validate.Length(min=1, max=1000), load_only=True)


class SequenceSchema(Schema):
    id = identifier()
    titre = text_field(100, required=True)
    objectifs = rich_field(load_default='')
    description = rich_field(load_default='')
    materiel_div = rich_field(load_default='')
    fk_modalite_id = identifier(required=True)
    fk_approche_id = identifier(required=True)
    duree_minutes = fields.Integer(strict=True, required=True, validate=validate.Range(min=1, max=1440))
    fk_type_seq_id = identifier(required=True)
    materiel = fields.List(identifier(), load_default=list, validate=validate.Length(max=1000))
    outils = fields.List(identifier(), load_default=list, validate=validate.Length(max=100))


class AnimationSchema(Schema):
    id = fields.String(dump_only=True)
    titre = fields.String(required=True, validate=validate.Length(min=1, max=100))
    statut = fields.Integer(strict=True, required=True, validate=validate.OneOf(list(Statut)))
    description = rich_field(load_default='')
    auteurs = text_field(dump_only=True)
    pre_anim = rich_field(load_default='')
    post_anim = rich_field(load_default='')
    objectifs = rich_field(load_default='')
    lieu = text_field(allow_none=True, load_default='')
    fk_duree_id = identifier(allow_none=True, load_default=None)
    public_specifique = rich_field(load_default='')
    date_modif = fields.Date(dump_only=True)
    sequences = fields.List(fields.Nested(SequenceSchema), load_default=list, validate=validate.Length(max=500))
    tags = fields.List(identifier(), load_default=list, validate=validate.Length(max=1000))


class MediaSchema(Schema):
    id = identifier(dump_only=True)
    nom = fields.String(required=True, validate=validate.Length(min=1, max=100))
    fk_type_mat_id = identifier(required=True)
    description = rich_field(load_default='')
    url = text_field(250, dump_only=True)
    date_modif = fields.Date(dump_only=True)
    thematiques = fields.List(identifier(), load_default=list, validate=validate.Length(max=1000))


class OutilSchema(Schema):
    id = identifier(dump_only=True)
    nom = fields.String(required=True, validate=validate.Length(min=1, max=100))
    fk_type_outil_id = identifier(required=True)
    description = rich_field(load_default='')
    variante = rich_field(load_default='')
    difficulte_id = identifier(allow_none=True, load_default=None)
    materiel = rich_field(load_default='')
    fk_type_mat_outil_id = identifier(allow_none=True, load_default=None)
    url = text_field(250, dump_only=True)
    date_modif = fields.Date(dump_only=True)


def validate_label(value):
    message = label_error(value)
    if message:
        raise ValidationError(message)


class ThesaurusSchema(Schema):
    id = identifier(dump_only=True)
    reference = text_field(200, required=True)
    label = fields.String(required=True, validate=[validate.Length(min=1, max=80), validate_label])
    code = text_field(200, load_default='')
    position = fields.Integer(dump_only=True)
    pictogramme = fields.Method('has_pictogram', dump_only=True)

    def has_pictogram(self, item):
        return has_pictogram(item)


class CommentSchema(Schema):
    id = identifier(dump_only=True)
    auteur = text_field(100, dump_only=True)
    date = fields.Date(dump_only=True)
    commentaire = fields.String(required=True, validate=validate.Length(min=1, max=100000))


class PageSchema(Schema):
    contenu = text_field(1000000, required=True)


class AuthorSchema(Schema):
    """Nouvel auteur : un compte existant, désigné par son identifiant ou, à défaut, par son nom exact."""

    utilisateur_id = fields.Integer(validate=validate.Range(min=1))
    auteurs = fields.String(validate=validate.Length(min=1, max=200))

    @validates_schema
    def one_of(self, data, **kwargs):
        if ('utilisateur_id' in data) == ('auteurs' in data):
            raise ValidationError('Indiquer soit utilisateur_id, soit auteurs.', 'utilisateur_id')


class RoleSchema(Schema):
    role = fields.String(required=True, validate=validate.OneOf(ROLES))


class AccountSchema(RoleSchema):
    """Compte extérieur : l'organisme est déduit et le mot de passe n'est jamais saisi par un administrateur."""

    nom = fields.String(required=True, validate=validate.Length(min=1, max=100))
    email = fields.String(required=True, validate=validate.Length(min=3, max=254))


class ForgotPasswordSchema(Schema):
    email = fields.String(required=True, validate=validate.Length(min=1, max=254))


class NewPasswordSchema(Schema):
    token = fields.String(required=True, validate=validate.Length(min=20, max=100))
    password = fields.String(
        required=True,
        load_only=True,
        validate=validate.Length(
            min=10, max=128, error='Le mot de passe doit contenir entre {min} et {max} caractères.'
        ),
    )


class LenientSchema(Schema):
    """Corps JSON dont les clés inconnues sont ignorées (contrat historique des routes à petit corps)."""

    class Meta:
        unknown = EXCLUDE


class BannerPositionSchema(LenientSchema):
    position = fields.Integer(
        strict=True,
        required=True,
        validate=validate.Range(min=0, max=100, error='Entier entre 0 et 100 requis.'),
        error_messages={
            'required': 'Entier entre 0 et 100 requis.',
            'null': 'Entier entre 0 et 100 requis.',
            'invalid': 'Entier entre 0 et 100 requis.',
        },
    )


class TagMoveSchema(LenientSchema):
    direction = fields.String(
        required=True,
        validate=validate.OneOf(('up', 'down'), error='Valeur attendue : up ou down.'),
        error_messages={
            'required': 'Valeur attendue : up ou down.',
            'null': 'Valeur attendue : up ou down.',
            'invalid': 'Valeur attendue : up ou down.',
        },
    )


class TaxhubImportSchema(LenientSchema):
    """`cd_ref` et `id_media` entiers ; l'erreur unique est portée par `id_media`, comme avant."""

    cd_ref = fields.Raw()
    id_media = fields.Raw()

    @validates_schema
    def _integers(self, data, **kwargs):
        if type(data.get('cd_ref')) is not int or type(data.get('id_media')) is not int:
            raise ValidationError('cd_ref et id_media requis.', 'id_media')


class OidcCallbackSchema(LenientSchema):
    code = fields.String(required=True, validate=validate.Length(min=1, max=2048))
    code_verifier = fields.String(required=True, validate=validate.Regexp(RE_VERIFIER))
