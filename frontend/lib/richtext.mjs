import createDOMPurify from 'dompurify'

// Détecte un contenu déjà écrit en HTML (balises produites par l'éditeur).
const HTML_TAG =
  /<(p|br|ul|ol|li|strong|em|u|a|h[1-6]|b|i|table|hr)(\s[^>]*)?\/?>/i
/**
 * Échappe les caractères spéciaux du HTML.
 *
 * @param {string} text - Texte brut.
 * @returns {string} Texte sans balise active.
 */
const escapeHtml = (text) =>
  text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')

// Profils de nettoyage : liste blanche de balises et d'attributs.
// Profil « riche » : identique à celle de nh3 (backend/animmalle/schemas.py).
const PROFILES = {
  rich: {
    tags: [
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
      'blockquote'
    ],
    attributes: {
      a: ['href'],
      i: ['class'],
      table: ['style'],
      col: ['style'],
      th: ['colspan', 'rowspan', 'data-colwidth'],
      td: ['colspan', 'rowspan', 'data-colwidth'],
      span: ['style'],
      p: ['style'],
      h1: ['style'],
      h2: ['style'],
      h3: ['style']
    }
  },
  // Profil « page » : HTML produit par Markdown (images, code, titres) ; ni style, ni classe, ni identifiant.
  page: {
    tags: [
      'p',
      'br',
      'hr',
      'strong',
      'em',
      'b',
      'i',
      'u',
      's',
      'del',
      'ins',
      'sub',
      'sup',
      'code',
      'pre',
      'blockquote',
      'ul',
      'ol',
      'li',
      'dl',
      'dt',
      'dd',
      'a',
      'img',
      'h1',
      'h2',
      'h3',
      'h4',
      'h5',
      'h6',
      'table',
      'thead',
      'tbody',
      'tfoot',
      'tr',
      'th',
      'td',
      'span',
      'div'
    ],
    attributes: {
      a: ['href', 'title'],
      img: ['src', 'alt', 'title', 'width', 'height'],
      th: ['colspan', 'rowspan'],
      td: ['colspan', 'rowspan'],
      ol: ['start']
    }
  }
}
for (const profile of Object.values(PROFILES)) {
  profile.attrNames = [...new Set(Object.values(profile.attributes).flat())]
}
// Seules les classes d'icônes PrimeIcons sont conservées.
const ICON_CLASS = /^pi pi-[a-z0-9-]+$/
// Propriétés de style autorisées.
const STYLE_PROPERTIES = new Set([
  'color',
  'text-align',
  'font-size',
  'width',
  'min-width'
])
// Valeur d'une propriété de style : pas de fonction (url(), expression()), pas d'échappement ni de commentaire.
const STYLE_VALUE = /^[#a-z0-9\s.,%-]+$/i

/**
 * Ne garde d'un attribut `style` que les propriétés et valeurs autorisées.
 *
 * @param {string} style - Contenu de l'attribut `style`.
 * @returns {string} Déclarations conservées, séparées par « ; » (vide s'il n'en reste aucune).
 */
export function cleanStyle(style) {
  return String(style)
    .split(';')
    .map((declaration) => {
      const index = declaration.indexOf(':')
      if (index < 0) return ''
      const name = declaration.slice(0, index).trim().toLowerCase()
      const value = declaration.slice(index + 1).trim()
      return STYLE_PROPERTIES.has(name) && STYLE_VALUE.test(value)
        ? `${name}: ${value}`
        : ''
    })
    .filter(Boolean)
    .join('; ')
}

/**
 * Crée un nettoyeur de HTML lié à une fenêtre (celle du navigateur ; un DOM simulé dans les tests).
 *
 * @param {Window} win - Fenêtre fournissant le DOM.
 * @param {string} profile - Profil de la liste blanche : 'rich' ou 'page'.
 * @returns {(html: string) => string} Fonction qui renvoie le HTML réduit à la liste blanche.
 */
export function createRichSanitizer(win, profile = 'rich') {
  const { tags, attributes, attrNames } = PROFILES[profile]
  const purifier = createDOMPurify(win)
  purifier.addHook('uponSanitizeAttribute', (node, data) => {
    const tag = node.nodeName.toLowerCase()
    const name = data.attrName
    if (!(attributes[tag] || []).includes(name)) {
      data.keepAttr = false
    } else if (name === 'class' && !ICON_CLASS.test(data.attrValue)) {
      data.keepAttr = false
    } else if (name === 'style') {
      const style = cleanStyle(data.attrValue)
      data.attrValue = style
      data.keepAttr = style !== ''
    }
  })
  purifier.addHook('afterSanitizeAttributes', (node) => {
    if (node.nodeName.toLowerCase() === 'a' && node.hasAttribute('href')) {
      node.setAttribute('rel', 'noopener noreferrer')
    }
  })
  return (html) =>
    purifier.sanitize(String(html), {
      ALLOWED_TAGS: tags,
      ALLOWED_ATTR: attrNames,
      ALLOW_DATA_ATTR: false,
      ALLOW_ARIA_ATTR: false,
      // http, https, mailto et URL relatives (comme nh3) ; tout autre schéma est refusé
      ALLOWED_URI_REGEXP:
        /^(?:(?:https?|mailto):|[^a-z]|[a-z+.-]+(?:[^a-z+.:-]|$))/i,
      ALLOW_UNKNOWN_PROTOCOLS: false,
      SANITIZE_DOM: true,
      SANITIZE_NAMED_PROPS: true,
      KEEP_CONTENT: true
    })
}

// Nettoyeurs déjà créés, par profil.
const sanitizers = {}
/**
 * Réduit un HTML à la liste blanche du profil ; à utiliser avant tout `v-html`. Demande un navigateur.
 *
 * @param {string} html - HTML à nettoyer.
 * @param {string} profile - Profil : 'rich' (par défaut) ou 'page'.
 * @returns {string} HTML sûr, vide si l'entrée est vide.
 */
export function sanitizeRichHtml(html, profile = 'rich') {
  if (!html) return ''
  if (!sanitizers[profile]) {
    if (typeof window === 'undefined') {
      throw new Error('sanitizeRichHtml demande un navigateur')
    }
    sanitizers[profile] = createRichSanitizer(window, profile)
  }
  return sanitizers[profile](html)
}

/**
 * Prépare un texte pour l'affichage ou l'édition. Les textes historiques sont du texte brut : ils sont convertis en HTML (échappé, sauts de ligne conservés) ; le HTML déjà produit par l'éditeur est nettoyé et conservé.
 *
 * @param {string} text - Texte brut ou HTML.
 * @returns {string} HTML sûr.
 */
export function toRichHtml(text) {
  if (!text) return ''
  if (HTML_TAG.test(text)) return sanitizeRichHtml(text)
  return text
    .split(/\n{2,}/)
    .map(
      (paragraph) => `<p>${escapeHtml(paragraph).replace(/\n/g, '<br>')}</p>`
    )
    .join('')
}

/**
 * Extrait le texte brut d'un contenu (recherche surlignée, aperçus).
 *
 * @param {string} text - Texte brut ou HTML.
 * @returns {string} Texte sans balises, avec un saut de ligne par paragraphe.
 */
export function toPlainText(text) {
  if (!text || !HTML_TAG.test(text)) return text || ''
  return text
    .replace(/<\/(p|li|h[1-6])>|<br\s*\/?>/gi, '\n')
    .replace(/<[^>]+>/g, '')
    .replace(/&nbsp;/g, ' ')
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&amp;/g, '&')
    .trim()
}
