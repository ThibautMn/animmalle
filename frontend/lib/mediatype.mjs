import { FILE_EXTENSIONS, fileExtension } from './files.mjs'
import { foldText } from './text.mjs'

// Plus large que FILE_EXTENSIONS.image : ces formats sont des photos sans avoir de vignette.
export const IMAGES = [
  ...FILE_EXTENSIONS.image,
  'bmp',
  'svg',
  'tif',
  'tiff',
  'heic',
  'heif',
  'avif'
]
export const { audio: AUDIOS, video: VIDEOS } = FILE_EXTENSIONS

/**
 * Propose un type de média d'après le format du fichier : photo, bande-son, vidéo, sinon support.
 *
 * @param {string} filename - Nom du fichier importé.
 * @param {Array<{id: number, label: string}>} types - Entrées `ref.type_mat` du thésaurus.
 * @returns {number | null} Identifiant du type, ou null si le type attendu ne figure pas dans le thésaurus.
 */
export function guessMediaType(filename, types) {
  const extension = fileExtension(filename)
  const wanted = IMAGES.includes(extension)
    ? 'photo'
    : AUDIOS.includes(extension)
      ? 'bande-son'
      : VIDEOS.includes(extension)
        ? 'video'
        : 'support'
  return types.find((type) => foldText(type.label) === wanted)?.id ?? null
}
