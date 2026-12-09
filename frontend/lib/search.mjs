/**
 * Découpe une saisie en mots : séparés par un ou plusieurs espaces, ils doivent tous être trouvés (ET). Les doublons (à la casse près) sont retirés.
 *
 * @param {string | string[]} values - Saisie ou liste de saisies.
 * @returns {string[]} Les mots, dans l'ordre.
 */
export function splitTerms(values) {
  const list = Array.isArray(values) ? values : [values]
  const seen = new Set()
  const terms = []
  for (const value of list) {
    for (const word of String(value ?? '').split(/\s+/)) {
      const key = word.toLocaleLowerCase('fr')
      if (word && !seen.has(key)) {
        seen.add(key)
        terms.push(word)
      }
    }
  }
  return terms
}

/**
 * Retire l'accent et la majuscule d'un caractère, en gardant un seul caractère (même règle que `fold` côté backend).
 *
 * @param {string} char - Un caractère.
 * @returns {string} Le caractère replié.
 */
function foldChar(char) {
  const base = char.normalize('NFD')[0].toLowerCase()
  return base.length === 1 ? base : char
}

/**
 * Replie un texte (sans accents ni majuscules) en conservant sa longueur : les positions trouvées s'appliquent au texte affiché.
 *
 * @param {string} text - Texte d'origine.
 * @returns {string} Texte replié de même longueur.
 */
export function fold(text) {
  let folded = ''
  for (let index = 0; index < text.length; index++)
    folded += foldChar(text[index])
  return folded
}

/**
 * Découpe un texte en segments ; ceux qui contiennent un terme recherché (sans tenir compte de la casse ni des accents) sont marqués.
 *
 * @param {string} text - Texte à découper.
 * @param {string[]} terms - Termes recherchés.
 * @returns {Array<{text: string, hit: boolean}>} Segments successifs ; `hit` vaut vrai pour les passages à surligner.
 */
export function highlightParts(text, terms) {
  const value = text || ''
  const sorted = [...new Set(terms.filter(Boolean).map(fold))].sort(
    (a, b) => b.length - a.length
  )
  if (!value || !sorted.length)
    return value ? [{ text: value, hit: false }] : []
  const pattern = new RegExp(
    sorted.map((term) => term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|'),
    'g'
  )
  const folded = fold(value)
  const parts = []
  let last = 0
  for (const match of folded.matchAll(pattern)) {
    if (match.index > last)
      parts.push({ text: value.slice(last, match.index), hit: false })
    last = match.index + match[0].length
    parts.push({ text: value.slice(match.index, last), hit: true })
  }
  if (last < value.length) parts.push({ text: value.slice(last), hit: false })
  return parts
}

/**
 * Détermine les numéros de pages affichés : première, dernière, page courante et ses voisines.
 *
 * @param {number} page - Page courante.
 * @param {number} last - Dernière page.
 * @returns {Array<number | null>} Numéros de pages ; null marque une coupure (« … »).
 */
export function pageEntries(page, last) {
  const wanted = new Set([1, last])
  for (let n = page - 1; n <= page + 1; n++)
    if (n >= 1 && n <= last) wanted.add(n)
  const entries = []
  let previous = 0
  for (const n of [...wanted].sort((a, b) => a - b)) {
    if (n - previous === 2) entries.push(previous + 1)
    else if (n - previous > 2) entries.push(null)
    entries.push(n)
    previous = n
  }
  return entries
}

/**
 * Nettoie les champs de recherche saisis : chacun est un critère, les champs vides sont ignorés.
 *
 * @param {string[]} values - Champs saisis.
 * @returns {string[]} Critères non vides.
 */
export function searchTerms(values) {
  return values.map((value) => value.trim()).filter(Boolean)
}

/**
 * Retire la pagination d'une requête, pour rejouer les critères ailleurs (flèches précédente/suivante).
 *
 * @param {object} query - Paramètres de requête, dont `page` et `page_size`.
 * @returns {object} Les autres paramètres.
 */
export function withoutPaging(query) {
  const { page, page_size, ...filters } = query
  return filters
}
