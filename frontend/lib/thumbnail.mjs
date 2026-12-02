// Vignette d'un média ou d'un outil ('/media' ou '/outils'), refusée si ce n'est pas une image.
export async function fetchThumbnail(api, base, id) {
  const blob = await api(`${base}/${id}/thumbnail`, { responseType: 'blob' })
  if (!blob.type.startsWith('image/'))
    throw new Error('Format de fichier incompatible avec ce type de média.')
  return blob
}
