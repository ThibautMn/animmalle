export const IMAGES = ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'svg', 'tif', 'tiff', 'heic', 'heif', 'avif']
export const AUDIOS = ['mp3', 'wma', 'wav', 'ogg', 'm4a', 'aac', 'flac']
export const VIDEOS = ['mp4', 'm4v', 'mov', 'avi', 'wmv', 'mpg', 'mpeg', 'mkv', 'webm', 'flv', '3gp']

const normalize = (text) => text.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()

// Type de média proposé d'après le format : photo, bande-son, vidéo, sinon support.
// `types` : entrées `ref.type_mat` du thésaurus ; null si le type attendu n'y figure pas.
export function guessMediaType(filename, types) {
  const extension = filename.split('.').pop().toLowerCase()
  const wanted = IMAGES.includes(extension)
    ? 'photo'
    : AUDIOS.includes(extension)
      ? 'bande-son'
      : VIDEOS.includes(extension)
        ? 'video'
        : 'support'
  return types.find((type) => normalize(type.label) === wanted)?.id ?? null
}
