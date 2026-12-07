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

// Un nom sans point est renvoyé en entier.
export const fileExtension = (name) =>
  String(name || '')
    .split('.')
    .pop()
    .toLowerCase()

// Famille d'une extension (sans point), 'file' si elle est inconnue.
export function fileKind(extension) {
  const wanted = String(extension || '').toLowerCase()
  return (
    Object.keys(FILE_EXTENSIONS).find((kind) =>
      FILE_EXTENSIONS[kind].includes(wanted)
    ) || 'file'
  )
}

export function formatFileSize(bytes) {
  if (bytes == null) return ''
  if (bytes < 1024) return `${bytes} o`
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

// Famille déduite du libellé d'un type, quand l'extension ne dit rien.
export function kindFromTypeLabel(label) {
  return (
    Object.keys(LABEL_PATTERNS).find((kind) =>
      LABEL_PATTERNS[kind].test(label || '')
    ) || 'file'
  )
}

// Type du thésaurus le plus proche d'une famille ; le premier par défaut.
export function typeIdForKind(kind, types) {
  const found = types.find((type) => TYPE_PATTERNS[kind]?.test(type.label))
  return (found || types[0])?.id
}
