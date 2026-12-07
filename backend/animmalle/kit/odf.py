"""Fiche ODT : conversion du texte riche, tableaux, blocs et assemblage du document."""

import io
import re
from html.parser import HTMLParser
from xml.sax.saxutils import escape, quoteattr
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

from werkzeug.exceptions import HTTPException

from .. import files
from .images import IMAGE_ERRORS
from .styles import ACCENTS, OUTIL, PRIMARY, STATIC_STYLES, block_styles, sequence_styles, text_styles

# Guillemets des citations, comme les « “ » et « ” » de la bulle à l'écran.
QUOTE_OPEN = '<text:span text:style-name="Guillemet">“</text:span> '
QUOTE_CLOSE = ' <text:span text:style-name="Guillemet">”</text:span>'


class RichConverter(HTMLParser):
    """HTML nettoyé (issu de Markdown ou de l'éditeur) vers paragraphes ODF."""

    INLINE = {'strong': 'B', 'b': 'B', 'em': 'I', 'i': 'I', 'u': 'U', 'code': 'C', 's': 'S', 'del': 'S'}

    def __init__(self, para_style='Corps'):
        super().__init__(convert_charrefs=True)
        self.base = para_style
        self.out = []
        self.styles = []  # pile de styles de caractères
        self.lists = []  # pile ('ul'|'ol')
        self.open_p = False
        self.pending_href = []
        self.item_counter = []
        self.quote = 0
        self.quote_pending = False  # guillemet ouvrant à placer au début du prochain paragraphe

    def para_style(self):
        if self.quote:
            return 'Citation'
        return self.base

    def start_paragraph(self, style=None):
        self.end_paragraph()
        self.out.append(f'<text:p text:style-name="{style or self.para_style()}">' + self.take_quote_open())
        self.open_p = True

    def take_quote_open(self):
        if not self.quote_pending:
            return ''
        self.quote_pending = False
        return QUOTE_OPEN

    def close_quote(self):
        """Guillemet fermant à la fin du dernier paragraphe de la citation."""
        if self.open_p:
            self.out.append(QUOTE_CLOSE)
        elif self.out and self.out[-1] == '</text:p>':
            self.out.insert(len(self.out) - 1, QUOTE_CLOSE)

    def end_paragraph(self):
        if self.open_p:
            self.out.append('</text:p>')
            self.open_p = False

    def span_open(self):
        if self.styles:
            self.out.append(f'<text:span text:style-name="T{"".join(sorted(set(self.styles)))}">')

    def span_close(self):
        if self.styles:
            self.out.append('</text:span>')

    def handle_starttag(self, tag, attrs):
        if tag in ('p', 'div'):
            if not self.lists:
                self.start_paragraph()
        elif tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            self.start_paragraph('SousTitre')
        elif tag == 'br':
            if not self.open_p:
                self.start_paragraph()
            self.out.append('<text:line-break/>')
        elif tag in ('ul', 'ol'):
            self.end_paragraph()
            self.lists.append(tag)
            self.item_counter.append(0)
        elif tag == 'li':
            self.end_paragraph()
            self.item_counter[-1] += 1 if self.item_counter else 0
            depth = len(self.lists)
            marker = f'{self.item_counter[-1]}.' if self.lists and self.lists[-1] == 'ol' else '•'
            self.out.append(f'<text:p text:style-name="Puce{min(depth, 3)}">' + self.take_quote_open())
            self.out.append(f'{marker}<text:s text:c="2"/>')
            self.open_p = True
        elif tag == 'blockquote':
            self.end_paragraph()
            self.quote += 1
            self.quote_pending = True
        elif tag == 'hr':
            self.end_paragraph()
        elif tag == 'a':
            href = dict(attrs).get('href')
            self.pending_href.append(href)
            if href and not self.open_p:
                self.start_paragraph()
            if href:
                self.out.append(f'<text:a xlink:type="simple" xlink:href={quoteattr(href)}>')
        elif tag in self.INLINE:
            self.span_close() if self.open_p else None
            self.styles.append(self.INLINE[tag])
            if self.open_p:
                self.span_open()

    def handle_endtag(self, tag):
        if tag in ('p', 'div', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6'):
            self.end_paragraph()
        elif tag in ('ul', 'ol'):
            self.end_paragraph()
            if self.lists:
                self.lists.pop()
                self.item_counter.pop()
        elif tag == 'li':
            self.end_paragraph()
        elif tag == 'blockquote':
            if self.quote_pending:
                self.quote_pending = False  # citation vide : pas de guillemets
            else:
                self.close_quote()
            self.end_paragraph()
            self.quote = max(0, self.quote - 1)
        elif tag == 'a':
            if self.pending_href and self.pending_href.pop():
                self.out.append('</text:a>')
        elif tag in self.INLINE and self.styles:
            if self.open_p:
                self.span_close()
            self.styles.pop()
            if self.open_p:
                self.span_open()

    def handle_data(self, data):
        if not data.strip() and not self.open_p:
            return
        if not self.open_p:
            self.start_paragraph()
            self.span_open()
        if (
            self.out
            and self.out[-1].endswith('<text:s text:c="2"/>')
            or self.out
            and self.out[-1].startswith('<text:p')
        ):
            data = data.lstrip()
        text = escape(data.replace('\n', ' '))
        text = re.sub(r' {2,}', lambda m: f' <text:s text:c="{len(m.group()) - 1}"/>', text)
        if self.styles and not self.out[-1].startswith('<text:span'):
            self.span_open()
        self.out.append(text)

    def result(self):
        self.end_paragraph()
        return ''.join(self.out)


def rich(text, style='Corps'):
    """Texte Markdown/HTML de la fiche converti en paragraphes ODF."""
    value = str(text or '').strip()
    if not value:
        return ''
    converter = RichConverter(style)
    converter.feed(files.render(value))
    converter.close()
    return converter.result()


def block(builder, label, text, accent, width='', white=False):
    """Bloc coloré, comme les <fieldset> de la fiche.

    Sans `width` ni `white` : bordure gauche épaisse et fond teinté (animation). Pour un outil facilitateur
    (`width` = 'F', 'L' ou 'R') : bordure fine tout autour, fond teinté ou blanc (`white`), comme `.tool-block`.
    """
    body = rich(text)
    if not body:
        return ''
    key = accent[1:]
    tool = width not in ('', 'S')
    cell = (f'CW{key}' if tool else f'CF{key}') if white else (f'CT{key}' if tool else f'CB{key}')
    return (
        f'<table:table table:name="Bloc{builder.next_id()}" table:style-name="TB{width}{key}">'
        f'<table:table-column table:style-name="Pleine{width}"/>'
        f'<table:table-row><table:table-cell table:style-name="{cell}" office:value-type="string">'
        f'<text:p text:style-name="Legende{key}">{escape(label.upper())}</text:p>{body}'
        '</table:table-cell></table:table-row></table:table><text:p text:style-name="Espace"/>'
    )


def chips(values, duration):
    parts = [f'<text:span text:style-name="Chip"> {escape(v)} </text:span>' for v in values if v]
    if duration:
        parts.append(f'<text:span text:style-name="ChipDuree"> {escape(duration)} </text:span>')
    return '<text:s/>'.join(parts)


def facts_table(facts):
    if not facts:
        return ''
    cells = ''.join(
        '<table:table-cell table:style-name="CFaits" office:value-type="string">'
        f'<text:p text:style-name="FaitLabel">{escape(label.upper())}</text:p>'
        f'<text:p text:style-name="FaitValeur">{escape(value)}</text:p></table:table-cell>'
        for label, value in facts
    )
    columns = ''.join('<table:table-column/>' for _ in facts)
    return (
        f'<table:table table:name="Faits" table:style-name="TFaits">{columns}'
        f'<table:table-row>{cells}</table:table-row></table:table><text:p text:style-name="Espace"/>'
    )


def tag_groups_xml(groups, builder):
    out = []
    separator = '<text:s text:c="4"/>'
    for label, tags in groups:
        if not tags:
            continue
        items = []
        for tag in tags:
            image = ''
            try:
                image = builder.frame(files.pictogram_path(tag))
            except HTTPException:
                pass
            items.append(f'{image}{escape(tag.label or "")}')
        out.append(
            f'<text:p text:style-name="Etiquette">{escape(label.upper())}</text:p>'
            f'<text:p text:style-name="Tags">{separator.join(items)}</text:p>'
        )
    return ''.join(out)


MEDIA_COLUMNS = 4


def media_list(entries, builder, narrow=''):
    """Grille de vignettes légendées ; `entries` = [(titre, octets de vignette ou None)].

    `narrow` vaut « S » dans la carte d'une séquence.
    """
    if not entries:
        return ''
    rows = []
    for start in range(0, len(entries), MEDIA_COLUMNS):
        cells = []
        for label, thumb in entries[start : start + MEDIA_COLUMNS]:
            image = ''
            if thumb:
                try:
                    size = 3.5 if narrow else 4.0
                    image = f'<text:p text:style-name="VignetteImage">{builder.thumbnail(thumb, size)}</text:p>'
                except IMAGE_ERRORS:
                    image = ''
            cells.append(
                '<table:table-cell table:style-name="CMedia" office:value-type="string">'
                f'{image}<text:p text:style-name="VignetteLegende">{escape(label)}</text:p></table:table-cell>'
            )
        cells += [
            '<table:table-cell table:style-name="CMedia" office:value-type="string"><text:p/></table:table-cell>'
        ] * (MEDIA_COLUMNS - len(cells))
        rows.append(f'<table:table-row>{"".join(cells)}</table:table-row>')
    # Dans une séquence, largeur explicite : Writer répartit sinon les colonnes inégalement.
    column = '<table:table-column table:style-name="ColMediaS"/>' if narrow else '<table:table-column/>'
    columns = column * MEDIA_COLUMNS
    return (
        '<text:p text:style-name="Etiquette">MÉDIAS</text:p>'
        f'<table:table table:name="Medias{builder.next_id()}" table:style-name="TFaits{narrow}">'
        f'{columns}{"".join(rows)}</table:table>'
        '<text:p text:style-name="Espace"/>'
    )


def outil_sheet(outil, builder, narrow=''):
    """Encart d'un outil facilitateur, comme `OutilSheet` à l'écran : fond lavande, bordure violette,
    pastilles type/difficulté ; à gauche description (fond blanc) et variante (orange), à droite
    la vignette du fichier et le matériel."""
    badges = '<text:s/>'.join(
        f'<text:span text:style-name="ChipOutil"> {escape(v)} </text:span>' for v in outil['badges'] if v
    )
    inner = [
        '<text:p text:style-name="OutilEtiquette">OUTIL FACILITATEUR</text:p>',
        f'<text:p text:style-name="OutilTitre">{escape(outil["titre"])}</text:p>',
    ]
    if outil.get('meta'):
        inner.append(f'<text:p text:style-name="Meta">{escape(outil["meta"])}</text:p>')
    if badges:
        inner.append(f'<text:p text:style-name="OutilPuces">{badges}</text:p>')
    texts = {key: text for key, _, text in outil['blocks']}
    labels = {key: label for key, label, _ in outil['blocks']}
    side = ''
    if outil.get('thumb'):
        try:
            image = builder.thumbnail(outil['thumb'], 5 if narrow else 5.4)
            side += f'<text:p text:style-name="VignetteImage">{image}</text:p>'
            side += f'<text:p text:style-name="VignetteLegende">{escape(outil.get("fichier", ""))}</text:p>'
            side += '<text:p text:style-name="Espace"/>'
        except IMAGE_ERRORS:
            side = ''
    side += block(builder, labels['materiel'], texts.get('materiel'), OUTIL, narrow + 'R')
    columns = narrow + ('L' if side else 'F')
    left = block(
        builder, labels['description'], texts.get('description') or 'Non renseigné', OUTIL, columns, white=True
    ) + block(builder, labels['variante'], texts.get('variante'), ACCENTS['variante'], columns)
    if side:
        inner.append(
            f'<table:table table:name="OutilCorps{builder.next_id()}" table:style-name="TOutilCorps{narrow}">'
            f'<table:table-column table:style-name="ColOutil{narrow}G"/>'
            f'<table:table-column table:style-name="ColOutil{narrow}D"/>'
            '<table:table-row>'
            f'<table:table-cell table:style-name="COutil{narrow}G" office:value-type="string">{left}</table:table-cell>'
            f'<table:table-cell table:style-name="COutilD" office:value-type="string">{side}</table:table-cell>'
            '</table:table-row></table:table>'
        )
    else:
        inner.append(left)
    return (
        f'<table:table table:name="Outil{builder.next_id()}" table:style-name="TOutil{narrow}">'
        f'<table:table-column table:style-name="Pleine{narrow}"/>'
        '<table:table-row><table:table-cell table:style-name="COutil" office:value-type="string">'
        f'{"".join(inner)}</table:table-cell></table:table-row></table:table><text:p text:style-name="Espace"/>'
    )


def sequence_table(index, seq, builder):
    """Une séquence comme à l'écran : bande colorée à gauche, carte bordée à droite.

    La ligne peut se poursuivre sur la page suivante ; la bande et la carte continuent alors.
    """
    key = seq['color'][1:]
    card = [
        f'<text:p text:style-name="SeqTitre">{escape(seq["titre"])}</text:p>',
        f'<text:p text:style-name="Puces">{chips(seq["chips"], seq["duree"])}</text:p>',
    ]
    for name, label, text in seq['blocks']:
        # « Déroulement » sur fond blanc, les autres blocs gardent leur fond teinté.
        card.append(block(builder, label, text, ACCENTS.get(name, PRIMARY), 'S', white=(name == 'description')))
    card.extend(outil_sheet(outil, builder, 'S') for outil in seq.get('outils', []))
    card.append(media_list(seq['medias'], builder, 'S'))
    return (
        f'<table:table table:name="Sequence{builder.next_id()}" table:style-name="TSequence">'
        '<table:table-column table:style-name="ColRail"/><table:table-column table:style-name="ColEcart"/>'
        '<table:table-column table:style-name="ColCarte"/>'
        '<table:table-row table:style-name="LigneSequence">'
        f'<table:table-cell table:style-name="CRail{key}" office:value-type="string">'
        f'<text:p text:style-name="Rail">{builder.rail(index, seq["partie"], seq["color"])}</text:p></table:table-cell>'
        '<table:table-cell table:style-name="CEcart"><text:p text:style-name="Rail"/></table:table-cell>'
        f'<table:table-cell table:style-name="CCarte{key}" office:value-type="string">'
        f'{"".join(card)}</table:table-cell>'
        '</table:table-row></table:table><text:p text:style-name="Espace"/>'
    )


def build_odt(fiche, builder):
    """`fiche` : dict décrit par `animation_fiche` / `media_fiche` / `outil_fiche`."""
    body = [f'<text:p text:style-name="Titre">{escape(fiche["titre"])}</text:p>']
    if fiche.get('meta'):
        body.append(f'<text:p text:style-name="Meta">{escape(fiche["meta"])}</text:p>')
    body.append(facts_table(fiche.get('facts', [])))
    groups_xml = tag_groups_xml(fiche.get('tag_groups', []), builder)
    body.append(groups_xml)
    if groups_xml:
        body.append('<text:p text:style-name="EspaceGrand"/>')
    accents = set(ACCENTS.values())
    accents.add(OUTIL)
    for key, label, text in fiche.get('blocks', []):
        body.append(block(builder, label, text, ACCENTS.get(key, PRIMARY)))
    sequences = fiche.get('sequences', [])
    if sequences:
        body.append('<text:p text:style-name="Titre2">Les séquences</text:p>')
    for index, seq in enumerate(sequences, 1):
        accents.add(seq['color'])
        body.append(sequence_table(index, seq, builder))
    body.append(media_list(fiche.get('medias', []), builder))
    seq_styles = sequence_styles({seq['color'] for seq in sequences})
    static = STATIC_STYLES.replace('\n', '')
    namespaces = (
        'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
        'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
        'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
        'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
        'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
        'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
        'xmlns:xlink="http://www.w3.org/1999/xlink" '
        'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/"'
    )
    content = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<office:document-content {namespaces} office:version="1.2">'
        f'<office:automatic-styles>{static}{block_styles(accents)}{text_styles()}{seq_styles}</office:automatic-styles>'
        f'<office:body><office:text>{"".join(body)}</office:text></office:body></office:document-content>'
    )
    styles = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        f'<office:document-styles {namespaces} office:version="1.2">'
        '<office:styles><style:default-style style:family="paragraph"><style:text-properties '
        'fo:font-family="\'Liberation Sans\', Arial, sans-serif" fo:font-size="10.5pt" '
        'fo:language="fr" fo:country="FR"/>'
        '</style:default-style></office:styles>'
        '<office:automatic-styles><style:page-layout style:name="pm1"><style:page-layout-properties '
        'fo:page-width="21cm" fo:page-height="29.7cm" fo:margin-top="1.6cm" fo:margin-bottom="1.6cm" '
        'fo:margin-left="1.8cm" fo:margin-right="1.8cm"/></style:page-layout></office:automatic-styles>'
        '<office:master-styles><style:master-page style:name="Standard" style:page-layout-name="pm1"/>'
        '</office:master-styles></office:document-styles>'
    )
    manifest_entries = ''.join(
        f'<manifest:file-entry manifest:full-path="{name}" manifest:media-type="{mime}"/>'
        for name, (_, mime) in builder.entries.items()
    )
    manifest = (
        '<?xml version="1.0" encoding="UTF-8"?><manifest:manifest '
        'xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">'
        '<manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.text"/>'
        '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>'
        '<manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/>'
        f'{manifest_entries}</manifest:manifest>'
    )
    output = io.BytesIO()
    with ZipFile(output, 'w') as archive:
        archive.writestr('mimetype', 'application/vnd.oasis.opendocument.text', compress_type=ZIP_STORED)
        archive.writestr('content.xml', content, compress_type=ZIP_DEFLATED)
        archive.writestr('styles.xml', styles, compress_type=ZIP_DEFLATED)
        for name, (data, _) in builder.entries.items():
            archive.writestr(name, data, compress_type=ZIP_DEFLATED)
        archive.writestr('META-INF/manifest.xml', manifest, compress_type=ZIP_DEFLATED)
    return output.getvalue()
