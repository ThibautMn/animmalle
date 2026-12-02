// Libellé d'un groupe de mots-clés, désigné par son code (`ref.lieux`…).
export const groupLabel = (items, code, fallback = code.replace('ref.', '')) =>
  items.find((item) => item.code === code)?.label || fallback

// Identifiants qui n'appartiennent pas à la famille donnée du thésaurus.
export function withoutFamily(items, ids, family) {
  const excluded = new Set(
    items.filter((item) => item.reference === family).map((item) => item.id)
  )
  return ids.filter((id) => !excluded.has(id))
}
