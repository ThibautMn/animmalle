// Familles de formats reconnues par l'interface (icônes, vignettes, aperçus).
export const FILE_EXTENSIONS = {
  image: ['jpg', 'jpeg', 'png', 'gif', 'webp'],
  video: [
    'mp4',
    'm4v',
    'mov',
    'avi',
    'wmv',
    'mpg',
    'mpeg',
    'mkv',
    'webm',
    'flv',
    '3gp'
  ],
  audio: ['mp3', 'wma', 'wav', 'ogg', 'm4a', 'aac', 'flac'],
  pdf: ['pdf'],
  presentation: ['ppt', 'pptx', 'odp'],
  document: ['doc', 'docx', 'odt', 'rtf', 'txt'],
  spreadsheet: ['xls', 'xlsx', 'ods', 'csv'],
  archive: ['zip']
}

/**
 * Extrait l'extension d'un nom de fichier, en minuscules. Un nom sans point est renvoyé en entier.
 *
 * @param {string} name - Nom du fichier.
 * @returns {string} L'extension sans point.
 */
export const fileExtension = (name) =>
  String(name || '')
    .split('.')
    .pop()
    .toLowerCase()

/**
 * Détermine la famille d'un format de fichier.
 *
 * @param {string} extension - Extension sans point.
 * @returns {string} Famille (image, video, audio, pdf, presentation, document, spreadsheet, archive) ou 'file' si elle est inconnue.
 */
export function fileKind(extension) {
  const wanted = String(extension || '').toLowerCase()
  return (
    Object.keys(FILE_EXTENSIONS).find((kind) =>
      FILE_EXTENSIONS[kind].includes(wanted)
    ) || 'file'
  )
}

/**
 * Met une taille en forme lisible (o, Ko, Mo, virgule décimale).
 *
 * @param {number | null} bytes - Taille en octets.
 * @returns {string} Le texte, ou une chaîne vide si la taille est inconnue.
 */
export function formatFileSize(bytes) {
  if (bytes == null) return ''
  if (bytes < 1024) return `${bytes} o`
  // Met un nombre à une décimale, avec la virgule française.
  const decimal = (value) => value.toFixed(1).replace('.', ',')
  if (bytes < 1024 * 1024) return `${decimal(bytes / 1024)} Ko`
  return `${decimal(bytes / 1024 / 1024)} Mo`
}

// Mots des libellés de types de médias du thésaurus, par famille.
const LABEL_PATTERNS = {
  image: /image|photo/i,
  video: /vid[ée]o|film/i,
  audio: /son|audio|musique/i
}
// Pour choisir un type à partir d'un format, un PDF a aussi ses libellés.
const TYPE_PATTERNS = { ...LABEL_PATTERNS, pdf: /pdf|document|texte/i }

/**
 * Déduit la famille d'un média du libellé de son type, quand l'extension ne dit rien.
 *
 * @param {string} label - Libellé du type dans le thésaurus.
 * @returns {string} 'image', 'video', 'audio' ou 'file'.
 */
export function kindFromTypeLabel(label) {
  return (
    Object.keys(LABEL_PATTERNS).find((kind) =>
      LABEL_PATTERNS[kind].test(label || '')
    ) || 'file'
  )
}

/**
 * Choisit le type du thésaurus le plus proche d'une famille de fichier ; le premier par défaut.
 *
 * @param {string} kind - Famille de fichier.
 * @param {Array<{id: number, label: string}>} types - Types du thésaurus.
 * @returns {number | undefined} Identifiant du type retenu.
 */
export function typeIdForKind(kind, types) {
  const found = types.find((type) => TYPE_PATTERNS[kind]?.test(type.label))
  return (found || types[0])?.id
}
