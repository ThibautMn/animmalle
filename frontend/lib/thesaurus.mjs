/**
 * Donne le libellé d'un groupe de mots-clés, désigné par son code (`ref.lieux`…).
 *
 * @param {Array} items - Entrées du thésaurus.
 * @param {string} code - Code du groupe.
 * @param {string} fallback - Libellé de secours (le code sans `ref.` par défaut).
 * @returns {string} Le libellé du groupe.
 */
export const groupLabel = (items, code, fallback = code.replace('ref.', '')) =>
  items.find((item) => item.code === code)?.label || fallback

/**
 * Retire d'une liste d'identifiants ceux qui appartiennent à une famille du thésaurus.
 *
 * @param {Array} items - Entrées du thésaurus.
 * @param {number[]} ids - Identifiants à filtrer.
 * @param {string} family - Famille à écarter.
 * @returns {number[]} Les identifiants qui n'appartiennent pas à la famille.
 */
export function withoutFamily(items, ids, family) {
  const excluded = new Set(
    items.filter((item) => item.reference === family).map((item) => item.id)
  )
  return ids.filter((id) => !excluded.has(id))
}
