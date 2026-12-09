/**
 * Charge la vignette d'un média ou d'un outil ; refusée si ce n'est pas une image.
 *
 * @param {Function} api - Fonction d'appel de l'API.
 * @param {string} base - Point d'accès : '/media' ou '/outils'.
 * @param {number} id - Identifiant de la ressource.
 * @returns {Promise<Blob>} Le fichier image ; une erreur est levée si le format est incompatible.
 */
export async function fetchThumbnail(api, base, id) {
  const blob = await api(`${base}/${id}/thumbnail`, { responseType: 'blob' })
  if (!blob.type.startsWith('image/'))
    throw new Error('Format de fichier incompatible avec ce type de média.')
  return blob
}
