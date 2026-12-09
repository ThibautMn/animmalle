import { foldText } from '~~/lib/text.mjs'
import * as thesaurus from '~~/lib/thesaurus.mjs'

/**
 * Donne accès au thésaurus partagé (store `catalog`) et à des aides de lecture.
 *
 * @returns {object} `items` (entrées, réactif) ; `load(options)` ; `family(nom)` (entrées d'une famille) ; `label(id)` (libellé d'une entrée) ; `groupLabel(code, secours)` ; `withoutFamily(ids, nom)` ; `sequenceKind(séquence)` (classe CSS d'une partie : introduction, développement ou conclusion).
 */
export function useCatalog() {
  const store = useCatalogStore()
  const { items } = storeToRefs(store)
  /**
   * Charge le thésaurus (voir le store `catalog`).
   *
   * @param {{ force?: boolean }} options - `force` : recharger même si le cache est rempli.
   * @returns {Promise<void>} Rien.
   */
  const load = (options) => store.load(options)
  /**
   * Liste les entrées d'une famille du thésaurus.
   *
   * @param {string} name - Code de la famille (par exemple `ref.lieux`).
   * @returns {Array} Entrées de cette famille.
   */
  const family = (name) => items.value.filter((item) => item.reference === name)
  /**
   * Donne le libellé d'une entrée du thésaurus.
   *
   * @param {number} id - Identifiant de l'entrée.
   * @returns {string} Libellé, ou une chaîne vide si l'entrée est inconnue.
   */
  const label = (id) => items.value.find((item) => item.id === id)?.label || ''
  /**
   * Donne la classe CSS d'une séquence selon sa partie (introduction, développement, conclusion).
   *
   * @param {{ fk_type_seq_id: number }} seq - Séquence.
   * @returns {string} 'seq-intro', 'seq-dvp', 'seq-conclu' ou une chaîne vide.
   */
  const sequenceKind = (seq) => {
    const name = foldText(label(seq.fk_type_seq_id))
    if (name.startsWith('intro')) return 'seq-intro'
    if (name.startsWith('developpement')) return 'seq-dvp'
    if (name.startsWith('conclu')) return 'seq-conclu'
    return ''
  }
  /**
   * Donne le libellé d'un groupe de mots-clés.
   *
   * @param {string} code - Code du groupe.
   * @param {string} fallback - Libellé de secours.
   * @returns {string} Libellé du groupe.
   */
  const groupLabel = (code, fallback) =>
    thesaurus.groupLabel(items.value, code, fallback)
  /**
   * Retire d'une liste d'identifiants ceux d'une famille du thésaurus.
   *
   * @param {number[]} ids - Identifiants à filtrer.
   * @param {string} name - Code de la famille à écarter.
   * @returns {number[]} Identifiants restants.
   */
  const withoutFamily = (ids, name) =>
    thesaurus.withoutFamily(items.value, ids, name)
  return { items, load, family, label, groupLabel, withoutFamily, sequenceKind }
}
