"""Recherche générale : découpage en mots (ET) et extraits entourant les termes trouvés."""

import html
import operator
import re
import unicodedata
from functools import reduce

from marshmallow import ValidationError
from sqlalchemy import String, Text, column, event, func, literal_column
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.expression import FunctionElement

MAX_TERM_LENGTH = 100
MAX_TERMS = 10
SNIPPET_RADIUS = 70
MAX_SNIPPETS = 5

_BLOCK_END = re.compile(r'</(p|li|h[1-6]|tr|blockquote)>|<br\s*/?>', re.IGNORECASE)
_TAG = re.compile(r'<[^>]+>')
_SPACES = re.compile(r'\s+')


def _fold_char(char):
    base = unicodedata.normalize('NFD', char)[0].lower()
    return base if len(base) == 1 else char


def fold(text):
    """Texte sans accents ni majuscules, de même longueur (positions conservées)."""
    return ''.join(_fold_char(char) for char in text)


# Lettres latines accentuées (U+00C0-U+017F) que `fold` ramène à une lettre ASCII : table de `translate` en SQL.
_ACCENTED = ''.join(char for char in map(chr, range(0xC0, 0x180)) if fold(char) != char and fold(char).isascii())
_PLAIN = fold(_ACCENTED)


class folded(FunctionElement):
    """Colonne ramenée en minuscules sans accents (équivalent SQL de `fold`)."""

    type = String()
    inherit_cache = True
    name = 'folded'


def searchable(*names):
    """Texte de recherche d'une table : colonnes `names` séparées par une espace, puis repliées.

    Sert d'expression aux colonnes générées `recherche` (calculées à l'écriture, indexées en trigrammes sur
    PostgreSQL) : la recherche compare le motif replié à ce texte sans recalculer `translate` à chaque requête.
    Un mot recherché ne contenant pas d'espace, il n'est jamais trouvé à cheval sur deux champs.
    Modifier ces colonnes ou `fold` exige une migration (le test du schéma compare au SQL figé).
    """
    parts = []
    for name in names:
        if parts:
            parts.append(literal_column("' '", Text))
        parts.append(func.coalesce(column(name, Text), literal_column("''", Text)))
    return folded(reduce(operator.add, parts))


def contains(column_, pattern):
    """`column_` (texte déjà replié, comme une colonne `recherche`) contient le motif de `like_pattern`."""
    return column_.like(pattern, escape='\\')


@compiles(folded)
def _folded_default(element, compiler, **kw):
    column = compiler.process(element.clauses, **kw)
    return f"lower(translate({column}, '{_ACCENTED}', '{_PLAIN}'))"


@compiles(folded, 'sqlite')
def _folded_sqlite(element, compiler, **kw):
    return f'fold({compiler.process(element.clauses, **kw)})'


def _register_fold(connection, _record, _proxy):
    connection.create_function('fold', 1, lambda value: None if value is None else fold(value), deterministic=True)


def install(engine):
    """SQLite (développement, tests) : déclare `fold`, absente du moteur ; sans effet sur PostgreSQL.

    À appeler avant de créer les tables : leurs colonnes `recherche` utilisent `fold`.
    """
    if engine.dialect.name == 'sqlite' and not event.contains(engine, 'checkout', _register_fold):
        event.listen(engine, 'checkout', _register_fold)


def split_terms(values):
    """Mots d'une ou plusieurs saisies : séparés par des espaces, sans doublon (casse ignorée).

    Tous les mots doivent être trouvés (ET), sans ordre ni adjacence imposés.
    """
    terms = []
    seen = set()
    for value in values:
        for word in value.split():
            if len(word) > MAX_TERM_LENGTH:
                raise ValidationError({'q': [f'{MAX_TERM_LENGTH} caractères maximum par mot.']})
            if fold(word) not in seen:
                seen.add(fold(word))
                terms.append(word)
    if len(terms) > MAX_TERMS:
        raise ValidationError({'q': [f'{MAX_TERMS} mots maximum.']})
    return terms


def like_pattern(term):
    escaped = fold(term).replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
    return f'%{escaped}%'


def like(column_, pattern):
    """`column_` repliée correspond au motif de `like_pattern`."""
    return folded(column_).like(pattern, escape='\\')


def term_patterns(values):
    """Motifs LIKE échappés de chaque mot (ET) : (motif, motif d'extension de fichier `%.mot`)."""
    for word in split_terms(values):
        pattern = like_pattern(word)
        yield pattern, f'%.{pattern[1:-1]}'


def _strip_tags(value):
    """Contenu sans balises : une fin de bloc (</p>, <br>…) devient un saut de ligne, les autres balises une espace."""
    return _TAG.sub(' ', _BLOCK_END.sub('\n', value)) if '<' in value else value


def plain_text(value):
    """Texte brut d'un contenu éventuellement issu de l'éditeur riche."""
    if not value:
        return ''
    return _SPACES.sub(' ', html.unescape(_strip_tags(value))).strip()


def first_lines(value, lines=4, limit=400):
    """Début d'un contenu : ses premières lignes (paragraphes), tronquées à `limit` caractères."""
    if not value:
        return ''
    rows = [_SPACES.sub(' ', row).strip() for row in html.unescape(_strip_tags(value)).split('\n')]
    text = '\n'.join([row for row in rows if row][:lines])
    if len(text) > limit:
        cut = text.rfind(' ', 0, limit)
        text = text[: cut if cut > 0 else limit].rstrip() + '…'
    return text


def after_start(value, start):
    """Texte brut de `value` privé de son début déjà affiché (`start`, issu de first_lines)."""
    full = plain_text(value)
    shown = plain_text(start.removesuffix('…'))
    return full[len(shown) :].strip() if shown and full.startswith(shown) else full


def _window(text, start, end):
    """Fenêtre de `text` autour de [start, end), coupée aux limites de mots."""
    left = max(0, start - SNIPPET_RADIUS)
    right = min(len(text), end + SNIPPET_RADIUS)
    if left > 0:
        space = text.find(' ', left, start)
        left = space + 1 if space != -1 else left
    if right < len(text):
        space = text.rfind(' ', end, right)
        right = space if space != -1 else right
    return ('…' if left > 0 else '') + text[left:right].strip() + ('…' if right < len(text) else '')


def snippet(text, terms):
    """Extrait autour de la première occurrence ; renvoie (extrait, nombre de mots distincts trouvés)."""
    plain = fold(text)
    found = [(plain.find(fold(term)), term) for term in terms]
    found = [(position, term) for position, term in found if position != -1]
    if not found:
        return None, 0
    position, term = min(found)
    return _window(text, position, position + len(term)), len(found)


def build_snippets(fields, terms, limit=MAX_SNIPPETS):
    """Extraits des champs (source, contenu) : d'abord ceux qui contiennent le plus de mots recherchés."""
    if not terms:
        return []
    ranked = []
    for order, (source, content) in enumerate(fields):
        text = plain_text(content)
        extract, count = snippet(text, terms) if text else (None, 0)
        if extract:
            ranked.append((-count, order, {'source': source, 'text': extract}))
    return [item for _, _, item in sorted(ranked, key=lambda entry: entry[:2])[:limit]]
