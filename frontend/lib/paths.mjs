// Adresse de la fiche d'une ressource. `kind` : 'animation', 'outil' ou 'media'.
export function resourcePath(kind, id, { edit = false } = {}) {
  const path = `/${kind === 'animation' ? 'animations' : 'materials'}/${id}`
  const query = [kind === 'outil' && 'kind=outil', edit && 'edit=1']
    .filter(Boolean)
    .join('&')
  return query ? `${path}?${query}` : path
}

// Chemin d'API de l'image d'une bannière.
export const bannerImagePath = (name) =>
  `/banners/${encodeURIComponent(name)}/image`
