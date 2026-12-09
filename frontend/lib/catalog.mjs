// Pédathèque, outils facilitateurs et médiathèque : ce qui les distingue, leurs filtres et leur tri.
import { ANIMATION_FILTER_GROUPS } from './forms.mjs'
import { searchTerms } from './search.mjs'
import { STATUSES } from './status.mjs'

// Description de chaque catalogue : point d'accès API, textes de l'interface, filtres disponibles.
export const CATALOG_KINDS = {
  animation: {
    endpoint: '/animations',
    heading: 'La pédathèque',
    createLabel: 'Créer une animation',
    createPath: '/animations/nouveau',
    searchPlaceholder: 'Titre, description ou objectifs…',
    filterGroups: ANIMATION_FILTER_GROUPS
  },
  outil: {
    endpoint: '/outils',
    heading: 'Les outils facilitateurs',
    createLabel: 'Créer un outil',
    createPath: '/materials/nouveau?kind=outil',
    searchPlaceholder: 'Nom, description, type, thématique, matériel…',
    typeFamily: 'ref.type_outil',
    typeLegend: "Type d'outil",
    filterGroups: []
  },
  media: {
    endpoint: '/media',
    heading: 'La médiathèque',
    createLabel: 'Importer une ressource',
    createPath: '/materials/nouveau?kind=media',
    searchPlaceholder: 'Nom, description, type, thématique, matériel…',
    typeFamily: 'ref.type_mat',
    typeLegend: 'Types de ressources',
    filterGroups: ['ref.thematiques']
  }
}

/**
 * Crée l'état des filtres d'un catalogue, vide ou présélectionné par les liens de l'accueil (`?auteur=`, `?statut=2`).
 *
 * @param {object} routeQuery - Paramètres de l'adresse de la page (`auteur`, `statut`).
 * @returns {object} Les filtres : auteur, texte, critères requis et exclus, bornes de durée, tri.
 */
export function newCatalogFilters(routeQuery = {}) {
  const wanted = [].concat(routeQuery.statut || [])
  return {
    author: routeQuery.auteur || '',
    text: '',
    // Critères de recherche supplémentaires : tous doivent être remplis (ET).
    extraTerms: [],
    statuses: STATUSES.map(([id]) => String(id)).filter((id) =>
      wanted.includes(id)
    ),
    tags: [],
    types: [],
    difficulties: [],
    // Critères exclus (cases cochées en « - »).
    nonStatuses: [],
    nonTags: [],
    nonTypes: [],
    nonDifficulties: [],
    durationMin: null,
    durationMax: null,
    // Sans tri choisi, l'ordre par défaut du serveur (pertinence puis nom).
    sortMode: null,
    sortDesc: false
  }
}

/**
 * Traduit les filtres en paramètres de requête pour l'API, sans la pagination.
 *
 * @param {string} kind - Type de catalogue : 'animation', 'outil' ou 'media'.
 * @param {object} filters - Filtres issus de `newCatalogFilters`.
 * @returns {object} Paramètres de requête (tableaux et valeurs simples) ; seuls les critères renseignés y figurent.
 */
export function catalogQuery(kind, filters) {
  const query = { tag: filters.tags, non_tag: filters.nonTags }
  if (filters.sortMode) {
    query.tri = filters.sortMode
    query.ordre = filters.sortDesc ? 'desc' : 'asc'
  }
  if (kind === 'animation') {
    if (filters.author) query.auteur = filters.author
    if (filters.statuses.length) query.statut = filters.statuses
    if (filters.nonStatuses.length) query.non_statut = filters.nonStatuses
    // Champ numérique vidé = null ou chaîne vide : borne ignorée.
    if (Number.isInteger(filters.durationMin))
      query.duree_min = filters.durationMin
    if (Number.isInteger(filters.durationMax))
      query.duree_max = filters.durationMax
  } else {
    query.type = filters.types
    query.non_type = filters.nonTypes
    if (kind === 'outil') {
      query.difficulte = filters.difficulties
      query.non_difficulte = filters.nonDifficulties
    }
  }
  const terms = searchTerms([filters.text, ...filters.extraTerms])
  if (terms.length) query.q = terms
  return query
}

/**
 * Bascule le tri : un second clic sur le même critère inverse le sens, un autre critère le remplace.
 *
 * @param {object} filters - Filtres modifiés sur place (`sortMode`, `sortDesc`).
 * @param {string} mode - Critère choisi : 'nom' ou 'date'.
 * @returns {void} Rien ; les filtres sont modifiés directement.
 */
export function toggleSort(filters, mode) {
  if (filters.sortMode === mode) filters.sortDesc = !filters.sortDesc
  else {
    filters.sortMode = mode
    // Nom de A à Z, date la plus récente d'abord.
    filters.sortDesc = mode === 'date'
  }
}

/**
 * Donne la flèche indiquant le sens du tri pour un critère.
 *
 * @param {string | null} sortMode - Critère de tri actif.
 * @param {boolean} sortDesc - Vrai si le tri est décroissant.
 * @param {string} mode - Critère dont on veut la flèche.
 * @returns {string} « ↑ » ou « ↓ », ou une chaîne vide si ce critère n'est pas actif.
 */
export function sortArrow(sortMode, sortDesc, mode) {
  if (sortMode !== mode) return ''
  return (mode === 'date') === sortDesc ? '↓' : '↑'
}

/**
 * Crée le gestionnaire des bornes de durée par défaut : la plus courte et la plus longue animation, reprises du premier résultat.
 * Ces bornes ne changent pas la liste : la modification qu'elles causent ne doit pas relancer la recherche.
 *
 * @returns {{ apply: Function, consumeFill: Function }} `apply(filters, result)` remplit les bornes une seule fois ; `consumeFill()` vaut vrai une seule fois, pour la modification due au remplissage.
 */
export function createDurationBounds() {
  let ready = false
  let filled = false
  return {
    apply(filters, result) {
      if (ready) return
      ready = true
      if (result.duree_max > 0 && filters.durationMax === null) {
        filled = true
        filters.durationMax = result.duree_max
        if (filters.durationMin === null) filters.durationMin = result.duree_min
      }
    },
    // Vrai une seule fois, pour la modification due au remplissage.
    consumeFill() {
      const value = filled
      filled = false
      return value
    }
  }
}
