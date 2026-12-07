// Pédathèque, outils facilitateurs et médiathèque : ce qui les distingue, leurs filtres et leur tri.
import { ANIMATION_FILTER_GROUPS } from './forms.mjs'
import { searchTerms } from './search.mjs'
import { STATUSES } from './status.mjs'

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

// Filtres vides ; `?auteur=` et `?statut=2` (liens de l'accueil) les présélectionnent.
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

// Paramètres d'API d'une recherche, sans la pagination.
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

export function toggleSort(filters, mode) {
  if (filters.sortMode === mode) filters.sortDesc = !filters.sortDesc
  else {
    filters.sortMode = mode
    // Nom de A à Z, date la plus récente d'abord.
    filters.sortDesc = mode === 'date'
  }
}

export function sortArrow(sortMode, sortDesc, mode) {
  if (sortMode !== mode) return ''
  return (mode === 'date') === sortDesc ? '↓' : '↑'
}

// Bornes de durée par défaut : la plus courte et la plus longue animation, reprises du premier
// résultat. Elles ne changent pas la liste : la modification qu'elles causent ne doit pas relancer
// la recherche.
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
