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

// Type de média proposé d'après le format : photo, bande-son, vidéo, sinon support.
// `types` : entrées `ref.type_mat` du thésaurus ; null si le type attendu n'y figure pas.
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
