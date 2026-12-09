"""Couleurs et styles ODF de la fiche.

Les couleurs reprennent celles du CSS du frontend (`frontend/`) : simple renvoi, aucun code partagé.
"""

from itertools import combinations

PRIMARY = '#ed8b00'
MUTED = '#7a7167'
OUTIL = '#6a55b8'
LINE = '#efe6da'
QUOTE_BG = '#f7f7f7'
QUOTE_LINE = '#dcdcdc'
# Couleurs des blocs, reprises de la fiche (id de bloc -> accent)
ACCENTS = {
    'description': PRIMARY,
    'objectifs': '#1f8a70',
    'pre_anim': '#3a6fc4',
    'post_anim': '#8a4fc0',
    'public_specifique': MUTED,
    'materiel': '#b07a1a',
    'variante': '#d9822b',
    'outil': OUTIL,
}
SEQUENCE_COLORS = {'intro': '#1f8a70', 'developpement': '#8a4fc0', 'conclu': '#c4366b'}


def mix(color, ratio, base=(255, 255, 255)):
    """Équivalent de color-mix(in srgb, color ratio, base) : mélange une couleur avec du blanc (ou une autre base).

    Paramètres :
        color : couleur au format `#rrggbb`.
        ratio : part de `color` dans le mélange (0 à 1).
        base : couleur de mélange (R, V, B), blanc par défaut.

    Retourne :
        la couleur obtenue au format `#rrggbb`.
    """
    channels = [int(color[i : i + 2], 16) for i in (1, 3, 5)]
    return '#' + ''.join(f'{round(c * ratio + b * (1 - ratio)):02x}' for c, b in zip(channels, base, strict=True))


def sequence_color(label):
    """Couleur d'une séquence selon son type (introduction, développement, conclusion).

    Paramètres :
        label : libellé du type de séquence.

    Retourne :
        la couleur `#rrggbb` ; la couleur principale si le type est inconnu.
    """
    name = (label or '').lower()
    name = name.replace('é', 'e').replace('è', 'e')
    for prefix, color in SEQUENCE_COLORS.items():
        if name.startswith(prefix):
            return color
    return PRIMARY


# Largeurs des tableaux de blocs : pleine page, colonne gauche ou droite de l'encart d'un outil ;
# le préfixe « S » désigne les mêmes emplacements dans la carte d'une séquence, à droite de la bande.
BLOCK_WIDTHS = {
    '': '17.4cm',
    'F': '16.3cm',
    'L': '10.4cm',
    'R': '5.4cm',
    'S': '15.5cm',
    'SF': '14.6cm',
    'SL': '9.3cm',
    'SR': '5cm',
}
# Bande d'une séquence (pastille numérotée et nom de la partie), espace, puis carte : 17,4 cm au total.
RAIL_WIDTH, RAIL_HEIGHT = 0.95, 4.8


def block_styles(accents):
    """Styles ODF des blocs (tableaux, cellules, légendes) pour chaque couleur d'accent.

    Paramètres :
        accents : couleurs d'accent `#rrggbb` utilisées dans le document.

    Retourne :
        le XML des styles.
    """
    styles = []
    for accent in sorted(set(accents)):
        key = accent[1:]
        for width, size in BLOCK_WIDTHS.items():
            align = 'left' if width else 'margins'
            styles.append(
                f'<style:style style:name="TB{width}{key}" style:family="table"><style:table-properties '
                f'style:width="{size}" table:align="{align}" fo:margin-top="0cm" fo:margin-bottom="0.1cm"/></style:style>'
            )
        border = f'0.75pt solid {mix(accent, 0.45)}'
        styles.append(
            f'<style:style style:name="CB{key}" style:family="table-cell"><style:table-cell-properties '
            f'fo:padding="0.2cm" fo:padding-left="0.35cm" fo:background-color="{mix(accent, 0.07)}" '
            f'fo:border="0.5pt solid {mix(accent, 0.45)}" fo:border-left="3pt solid {accent}"/></style:style>'
            f'<style:style style:name="CF{key}" style:family="table-cell"><style:table-cell-properties '
            f'fo:padding="0.2cm" fo:padding-left="0.35cm" fo:background-color="#ffffff" '
            f'fo:border="0.5pt solid {mix(accent, 0.45)}" fo:border-left="3pt solid {accent}"/></style:style>'
            f'<style:style style:name="CT{key}" style:family="table-cell"><style:table-cell-properties '
            f'fo:padding="0.2cm" fo:padding-left="0.3cm" fo:background-color="{mix(accent, 0.07)}" fo:border="{border}"/></style:style>'
            f'<style:style style:name="CW{key}" style:family="table-cell"><style:table-cell-properties '
            f'fo:padding="0.2cm" fo:padding-left="0.3cm" fo:background-color="#ffffff" fo:border="{border}"/></style:style>'
            f'<style:style style:name="Legende{key}" style:family="paragraph" style:parent-style-name="Corps">'
            '<style:paragraph-properties fo:margin-top="0cm" fo:margin-bottom="0.15cm" fo:keep-with-next="always"/>'
            f'<style:text-properties fo:font-size="9.5pt" fo:font-weight="bold" fo:letter-spacing="0.05cm" '
            f'fo:color="{mix(accent, 0.75, (0, 0, 0))}"/></style:style>'
        )
    return ''.join(styles)


STATIC_STYLES = f'''
<style:style style:name="PleineS" style:family="table-column"><style:table-column-properties style:column-width="15.5cm"/></style:style>
<style:style style:name="PleineSF" style:family="table-column"><style:table-column-properties style:column-width="14.6cm"/></style:style>
<style:style style:name="PleineSL" style:family="table-column"><style:table-column-properties style:column-width="9.3cm"/></style:style>
<style:style style:name="PleineSR" style:family="table-column"><style:table-column-properties style:column-width="5cm"/></style:style>
<style:style style:name="ColOutilSG" style:family="table-column"><style:table-column-properties style:column-width="9.6cm"/></style:style>
<style:style style:name="ColOutilSD" style:family="table-column"><style:table-column-properties style:column-width="5cm"/></style:style>
<style:style style:name="TOutilCorpsS" style:family="table"><style:table-properties style:width="14.6cm" table:align="left"/></style:style>
<style:style style:name="COutilSG" style:family="table-cell"><style:table-cell-properties fo:padding="0cm" fo:padding-right="0.3cm" fo:border="none"/></style:style>
<style:style style:name="TOutilS" style:family="table"><style:table-properties style:width="15.5cm" table:align="left" fo:margin-top="0cm" fo:margin-bottom="0.1cm"/></style:style>
<style:style style:name="ColMediaS" style:family="table-column"><style:table-column-properties style:column-width="3.875cm"/></style:style>
<style:style style:name="TFaitsS" style:family="table"><style:table-properties style:width="15.5cm" table:align="left" fo:margin-bottom="0.2cm"/></style:style>
<style:style style:name="TSequence" style:family="table"><style:table-properties style:width="17.4cm" table:align="margins" fo:margin-top="0cm" fo:margin-bottom="0cm" style:may-break-between-rows="true"/></style:style>
<style:style style:name="ColRail" style:family="table-column"><style:table-column-properties style:column-width="{RAIL_WIDTH}cm"/></style:style>
<style:style style:name="ColEcart" style:family="table-column"><style:table-column-properties style:column-width="0.35cm"/></style:style>
<style:style style:name="ColCarte" style:family="table-column"><style:table-column-properties style:column-width="16.1cm"/></style:style>
<style:style style:name="LigneSequence" style:family="table-row"><style:table-row-properties style:min-row-height="{RAIL_HEIGHT}cm" fo:keep-together="auto"/></style:style>
<style:style style:name="CEcart" style:family="table-cell"><style:table-cell-properties fo:padding="0cm" fo:border="none"/></style:style>
<style:style style:name="Rail" style:family="paragraph"><style:paragraph-properties fo:margin="0cm" fo:line-height="100%"/><style:text-properties fo:font-size="2pt"/></style:style>
<style:style style:name="SeqTitre" style:family="paragraph"><style:paragraph-properties fo:margin-top="0.3cm" fo:margin-bottom="0.15cm" fo:keep-with-next="always"/><style:text-properties fo:font-size="13pt" fo:font-weight="bold" fo:color="#26221e"/></style:style>
<style:style style:name="Pleine" style:family="table-column"><style:table-column-properties style:column-width="17.4cm"/></style:style>
<style:style style:name="PleineF" style:family="table-column"><style:table-column-properties style:column-width="16.3cm"/></style:style>
<style:style style:name="PleineL" style:family="table-column"><style:table-column-properties style:column-width="10.4cm"/></style:style>
<style:style style:name="PleineR" style:family="table-column"><style:table-column-properties style:column-width="5.4cm"/></style:style>
<style:style style:name="ColOutilG" style:family="table-column"><style:table-column-properties style:column-width="10.9cm"/></style:style>
<style:style style:name="ColOutilD" style:family="table-column"><style:table-column-properties style:column-width="5.4cm"/></style:style>
<style:style style:name="ColOutil" style:family="table-column"><style:table-column-properties style:column-width="16.3cm"/></style:style>
<style:style style:name="TOutilCorps" style:family="table"><style:table-properties style:width="16.3cm" table:align="left"/></style:style>
<style:style style:name="COutilG" style:family="table-cell"><style:table-cell-properties fo:padding="0cm" fo:padding-right="0.5cm" fo:border="none"/></style:style>
<style:style style:name="COutilD" style:family="table-cell"><style:table-cell-properties fo:padding="0cm" fo:border="none"/></style:style>
<style:style style:name="TOutil" style:family="table"><style:table-properties style:width="17.4cm" table:align="margins" fo:margin-top="0cm" fo:margin-bottom="0.1cm"/></style:style>
<style:style style:name="COutil" style:family="table-cell"><style:table-cell-properties fo:padding="0.25cm" fo:padding-left="0.4cm" fo:background-color="#f5f3fb" fo:border="0.75pt solid #d6cfee" fo:border-left="6pt solid {OUTIL}"/></style:style>
<style:style style:name="OutilEtiquette" style:family="paragraph"><style:paragraph-properties fo:margin="0cm" fo:keep-with-next="always"/><style:text-properties fo:font-size="8pt" fo:font-weight="bold" fo:letter-spacing="0.04cm" fo:color="{OUTIL}"/></style:style>
<style:style style:name="OutilTitre" style:family="paragraph"><style:paragraph-properties fo:margin-top="0.05cm" fo:margin-bottom="0.1cm" fo:keep-with-next="always"/><style:text-properties fo:font-size="13pt" fo:font-weight="bold" fo:color="#26221e"/></style:style>
<style:style style:name="OutilPuces" style:family="paragraph"><style:paragraph-properties fo:margin-bottom="0.2cm" fo:keep-with-next="always"/></style:style>
<style:style style:name="ChipOutil" style:family="text"><style:text-properties fo:font-size="9pt" fo:color="#4a3f7a" fo:background-color="#e6e1f6"/></style:style>
<style:style style:name="Corps" style:family="paragraph"><style:paragraph-properties fo:margin-top="0cm" fo:margin-bottom="0.12cm" fo:line-height="125%"/><style:text-properties fo:font-size="10.5pt" fo:color="#26221e"/></style:style>
<style:style style:name="Espace" style:family="paragraph"><style:paragraph-properties fo:margin="0cm"/><style:text-properties fo:font-size="5pt"/></style:style>
<style:style style:name="EspaceGrand" style:family="paragraph"><style:paragraph-properties fo:margin="0cm"/><style:text-properties fo:font-size="14pt"/></style:style>
<style:style style:name="Titre" style:family="paragraph"><style:paragraph-properties fo:margin-top="0cm" fo:margin-bottom="0.15cm" fo:border-bottom="1.5pt solid {PRIMARY}" fo:padding-bottom="0.15cm" fo:keep-with-next="always"/><style:text-properties fo:font-size="22pt" fo:font-weight="bold" fo:color="#26221e"/></style:style>
<style:style style:name="Meta" style:family="paragraph"><style:paragraph-properties fo:margin-top="0.1cm" fo:margin-bottom="0.35cm"/><style:text-properties fo:font-size="9.5pt" fo:color="{MUTED}"/></style:style>
<style:style style:name="Badge" style:family="text"><style:text-properties fo:font-weight="bold" fo:color="#ffffff" fo:background-color="{PRIMARY}"/></style:style>
<style:style style:name="Titre2" style:family="paragraph"><style:paragraph-properties fo:margin-top="0.5cm" fo:margin-bottom="0.25cm" fo:keep-with-next="always"/><style:text-properties fo:font-size="15pt" fo:font-weight="bold" fo:color="{PRIMARY}"/></style:style>
<style:style style:name="SousTitre" style:family="paragraph" style:parent-style-name="Corps"><style:paragraph-properties fo:margin-top="0.15cm" fo:keep-with-next="always"/><style:text-properties fo:font-weight="bold"/></style:style>
<style:style style:name="Citation" style:family="paragraph" style:parent-style-name="Corps"><style:paragraph-properties fo:margin-top="0.1cm" fo:margin-bottom="0.15cm" fo:padding="0.2cm" fo:padding-left="0.4cm" fo:padding-right="0.4cm" fo:background-color="{QUOTE_BG}" fo:border="0.75pt solid {QUOTE_LINE}" style:join-border="true"/><style:text-properties fo:font-style="italic" fo:color="#4d4d4d"/></style:style>
<style:style style:name="Guillemet" style:family="text"><style:text-properties fo:font-family="Georgia, 'Liberation Serif', serif" fo:font-size="16pt" fo:font-style="normal" fo:color="#000000"/></style:style>
<style:style style:name="Puce1" style:family="paragraph" style:parent-style-name="Corps"><style:paragraph-properties fo:margin-left="0.9cm" fo:text-indent="-0.5cm" fo:margin-bottom="0.05cm"><style:tab-stops><style:tab-stop style:position="0cm"/></style:tab-stops></style:paragraph-properties></style:style>
<style:style style:name="Puce2" style:family="paragraph" style:parent-style-name="Puce1"><style:paragraph-properties fo:margin-left="1.5cm"><style:tab-stops><style:tab-stop style:position="0cm"/></style:tab-stops></style:paragraph-properties></style:style>
<style:style style:name="Puce3" style:family="paragraph" style:parent-style-name="Puce1"><style:paragraph-properties fo:margin-left="2.1cm"><style:tab-stops><style:tab-stop style:position="0cm"/></style:tab-stops></style:paragraph-properties></style:style>
<style:style style:name="Etiquette" style:family="paragraph"><style:paragraph-properties fo:margin-top="0.2cm" fo:margin-bottom="0.1cm" fo:keep-with-next="always"/><style:text-properties fo:font-size="8.5pt" fo:font-weight="bold" fo:letter-spacing="0.04cm" fo:color="{MUTED}"/></style:style>
<style:style style:name="Tags" style:family="paragraph"><style:paragraph-properties fo:margin-bottom="0.1cm"/><style:text-properties fo:font-size="10pt"/></style:style>
<style:style style:name="FaitLabel" style:family="paragraph"><style:paragraph-properties fo:margin="0cm"/><style:text-properties fo:font-size="8pt" fo:color="{MUTED}" fo:letter-spacing="0.03cm"/></style:style>
<style:style style:name="FaitValeur" style:family="paragraph"><style:paragraph-properties fo:margin="0cm"/><style:text-properties fo:font-size="11pt" fo:font-weight="bold"/></style:style>
<style:style style:name="CMedia" style:family="table-cell"><style:table-cell-properties fo:padding="0.15cm" fo:border="none"/></style:style>
<style:style style:name="VignetteImage" style:family="paragraph"><style:paragraph-properties fo:margin="0cm" fo:keep-with-next="always"/></style:style>
<style:style style:name="VignetteLegende" style:family="paragraph"><style:paragraph-properties fo:margin="0cm"/><style:text-properties fo:font-size="8.5pt" fo:color="#26221e"/></style:style>
<style:style style:name="Medias" style:family="paragraph" style:parent-style-name="Puce1"/>
<style:style style:name="Image" style:family="graphic"><style:graphic-properties style:vertical-pos="middle" style:vertical-rel="text" style:horizontal-pos="from-left" style:horizontal-rel="paragraph" fo:margin-right="0.1cm"/></style:style>
<style:style style:name="ImageBande" style:family="graphic"><style:graphic-properties style:vertical-pos="top" style:vertical-rel="baseline" style:horizontal-pos="from-left" style:horizontal-rel="paragraph" fo:margin="0cm" fo:padding="0cm" fo:border="none"/></style:style>
<style:style style:name="TFaits" style:family="table"><style:table-properties style:width="17.4cm" table:align="margins" fo:margin-bottom="0.2cm"/></style:style>
<style:style style:name="CFaits" style:family="table-cell"><style:table-cell-properties fo:padding="0.25cm" fo:background-color="#fffaf3" fo:border="0.5pt solid {LINE}"/></style:style>
<style:style style:name="Chip" style:family="text"><style:text-properties fo:font-size="9pt" fo:color="#b25f00" fo:background-color="#fff4e3"/></style:style>
<style:style style:name="ChipDuree" style:family="text"><style:text-properties fo:font-size="9pt" fo:font-weight="bold" fo:color="#b25f00" fo:background-color="#ffe6c4"/></style:style>
<style:style style:name="Puces" style:family="paragraph"><style:paragraph-properties fo:margin-bottom="0.25cm" fo:padding-bottom="0.2cm" fo:border-bottom="0.5pt solid {LINE}"/></style:style>
'''


def text_styles():
    """Styles de caractères pour toutes les combinaisons utiles (gras, italique, souligné, code, barré).

    Retourne :
        le XML des styles.
    """
    letters = 'BCISU'
    out = []
    for size in range(1, len(letters) + 1):
        for combo in combinations(sorted(letters), size):
            name = ''.join(combo)
            props = []
            if 'B' in combo:
                props.append('fo:font-weight="bold"')
            if 'I' in combo:
                props.append('fo:font-style="italic"')
            if 'U' in combo:
                props.append(
                    'style:text-underline-style="solid" style:text-underline-width="auto" '
                    'style:text-underline-color="font-color"'
                )
            if 'S' in combo:
                props.append('style:text-line-through-style="solid"')
            if 'C' in combo:
                props.append('style:font-name="Liberation Mono"')
            out.append(
                f'<style:style style:name="T{name}" style:family="text"><style:text-properties '
                f'{" ".join(props)}/></style:style>'
            )
    return ''.join(out)


def sequence_styles(colors):
    # Pas de marge haute dans la carte : en DOCX elle s'applique à toute la ligne et décale la pastille
    # de la bande. L'espace est porté par le titre de la séquence (SeqTitre).
    """Styles ODF de la bande et de la carte des séquences, pour chaque couleur utilisée.

    Paramètres :
        colors : couleurs `#rrggbb` des séquences du document.

    Retourne :
        le XML des styles.
    """
    return ''.join(
        f'<style:style style:name="CRail{c[1:]}" style:family="table-cell"><style:table-cell-properties '
        f'fo:padding="0cm" fo:border="none" fo:background-color="{mix(c, 0.18)}"/></style:style>'
        f'<style:style style:name="CCarte{c[1:]}" style:family="table-cell"><style:table-cell-properties '
        f'fo:padding="0.3cm" fo:padding-top="0cm" fo:border="0.75pt solid {mix(c, 0.35, (239, 230, 218))}"/></style:style>'
        for c in sorted(colors)
    )
