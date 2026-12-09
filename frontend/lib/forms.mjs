// Champs de texte riche d'une animation : [clé, libellé].
export const animationFields = [
  ['description', 'Description'],
  ['objectifs', 'Objectifs'],
  ['pre_anim', 'Avant l’animation'],
  ['post_anim', 'Après l’animation'],
  ['public_specifique', 'Public spécifique']
]
// Champs de texte riche d'une séquence : [clé, libellé].
export const sequenceFields = [
  ['description', 'Déroulement'],
  ['objectifs', 'Objectifs'],
  ['materiel_div', 'Matériel complémentaire']
]
// Champs de texte riche d'un média : [clé, libellé].
export const mediaFields = [['description', 'Description / Consigne']]
// Champs de texte riche d'un outil : [clé, libellé].
export const outilFields = [
  ['description', 'Description / Consigne'],
  ['variante', 'Variante'],
  ['materiel', 'Matériel']
]
// Groupes de mots-clés d'une animation ; les filtres ajoutent la durée, saisie à part dans la fiche.
export const ANIMATION_TAG_GROUPS = [
  'ref.thematiques',
  'ref.lieux',
  'ref.saison',
  'ref.public'
]
// Groupes de mots-clés proposés comme filtres de la pédathèque.
export const ANIMATION_FILTER_GROUPS = [...ANIMATION_TAG_GROUPS, 'ref.duree']
// Listes de référence d'une séquence : [champ, famille du thésaurus, libellé].
export const sequenceRefs = [
  ['fk_type_seq_id', 'ref.type_seq', 'Partie'],
  ['fk_approche_id', 'ref.approches', 'Approche'],
  ['fk_modalite_id', 'ref.modalites', 'Modalité']
]
/**
 * Met une durée en forme lisible (« 45 min », « 2h », « 1h30 »).
 *
 * @param {number} minutes - Durée en minutes.
 * @returns {string} Le texte, ou une chaîne vide si la durée n'est pas un entier positif.
 */
export function formatMinutes(minutes) {
  if (!Number.isInteger(minutes) || minutes <= 0) return ''
  if (minutes < 60) return `${minutes} min`
  const rest = String(minutes % 60).padStart(2, '0')
  return `${Math.floor(minutes / 60)}h${minutes % 60 ? rest : ''}`
}
/**
 * Crée une fiche média vide.
 *
 * @returns {object} Média sans nom, type, description ni thématique.
 */
export function newMedia() {
  return { nom: '', fk_type_mat_id: null, description: '', thematiques: [] }
}
/**
 * Crée une fiche outil vide.
 *
 * @returns {object} Outil sans valeur renseignée.
 */
export function newOutil() {
  return {
    nom: '',
    fk_type_outil_id: null,
    description: '',
    variante: '',
    difficulte_id: null,
    materiel: '',
    fk_type_mat_outil_id: null
  }
}
/**
 * Crée une séquence vide.
 *
 * @returns {object} Séquence sans valeur, avec listes de matériel et d'outils vides.
 */
export function newSequence() {
  return {
    titre: '',
    description: '',
    objectifs: '',
    materiel_div: '',
    fk_type_seq_id: null,
    fk_approche_id: null,
    fk_modalite_id: null,
    duree_minutes: null,
    materiel: [],
    outils: []
  }
}
/**
 * Copie indépendamment une séquence existante : sans identifiant, elle sera créée à l'enregistrement.
 *
 * @param {object} source - Séquence à copier.
 * @returns {object} Nouvelle séquence dont les listes sont dupliquées.
 */
export function copySequence(source) {
  const copy = newSequence()
  for (const key of Object.keys(copy)) {
    const value = source[key]
    copy[key] = Array.isArray(value) ? [...value] : (value ?? copy[key])
  }
  return copy
}
/**
 * Extrait d'une animation les seuls champs envoyés à l'API (séquences comprises).
 *
 * @param {object} item - Animation en cours d'édition.
 * @returns {object} Corps de la requête d'enregistrement.
 */
export function animationPayload(item) {
  const keys = [
    'titre',
    'statut',
    'description',
    'objectifs',
    'pre_anim',
    'post_anim',
    'public_specifique',
    'lieu',
    'fk_duree_id',
    'tags'
  ]
  return {
    ...Object.fromEntries(keys.map((key) => [key, item[key]])),
    sequences: item.sequences.map((seq) =>
      Object.fromEntries(
        ['id', ...Object.keys(newSequence())]
          .filter((key) => seq[key] !== undefined)
          .map((key) => [key, seq[key]])
      )
    )
  }
}
/**
 * Extrait d'un média les seuls champs envoyés à l'API.
 *
 * @param {object} item - Média en cours d'édition.
 * @returns {object} Corps de la requête d'enregistrement.
 */
export function mediaPayload(item) {
  return Object.fromEntries(
    ['nom', 'fk_type_mat_id', 'description', 'thematiques'].map((key) => [
      key,
      item[key]
    ])
  )
}
/**
 * Extrait d'un outil les seuls champs envoyés à l'API.
 *
 * @param {object} item - Outil en cours d'édition.
 * @returns {object} Corps de la requête d'enregistrement.
 */
export function outilPayload(item) {
  return Object.fromEntries(
    [
      'nom',
      'fk_type_outil_id',
      'description',
      'variante',
      'difficulte_id',
      'materiel',
      'fk_type_mat_outil_id'
    ].map((key) => [key, item[key]])
  )
}
/**
 * Déplace un élément d'une liste, sur place, d'un ou plusieurs rangs.
 *
 * @param {Array} items - Liste modifiée directement.
 * @param {number} index - Position actuelle de l'élément.
 * @param {number} delta - Décalage : -1 vers le haut, +1 vers le bas.
 * @returns {void} Rien ; rien ne change si la destination est hors de la liste.
 */
export function moveSequence(items, index, delta) {
  const target = index + delta
  if (target < 0 || target >= items.length) return
  const [item] = items.splice(index, 1)
  items.splice(target, 0, item)
}

/**
 * Extrait le nom de fichier de l'en-tête `Content-Disposition` d'un téléchargement et le rend sûr (sans séparateur de dossier ni caractère de contrôle).
 *
 * @param {string | null} disposition - Valeur de l'en-tête.
 * @returns {string} Nom du fichier ; « ressource » s'il est absent.
 */
export function downloadFilename(disposition) {
  const encoded = /filename\*=UTF-8''([^;]+)/i.exec(disposition || '')
  const plain = /filename="([^"]+)"|filename=([^;]+)/i.exec(disposition || '')
  let name = plain?.[1] || plain?.[2] || 'ressource'
  if (encoded) {
    try {
      name = decodeURIComponent(encoded[1])
    } catch {
      /* Nom simple de secours */
    }
  }
  return name.replace(/[\\/\x00-\x1f]/g, '_').trim() || 'ressource'
}
