import { foldText } from '../../lib/text.mjs'
import * as thesaurus from '../../lib/thesaurus.mjs'

export function useCatalog() {
  const items = useState('thesaurus', () => [])
  const api = useApi()
  const load = async () => {
    items.value = (await api('/thesaurus')).items
  }
  const family = (name) => items.value.filter((item) => item.reference === name)
  const label = (id) => items.value.find((item) => item.id === id)?.label || ''
  const sequenceKind = (seq) => {
    const name = foldText(label(seq.fk_type_seq_id))
    if (name.startsWith('intro')) return 'seq-intro'
    if (name.startsWith('developpement')) return 'seq-dvp'
    if (name.startsWith('conclu')) return 'seq-conclu'
    return ''
  }
  const groupLabel = (code, fallback) =>
    thesaurus.groupLabel(items.value, code, fallback)
  const withoutFamily = (ids, name) =>
    thesaurus.withoutFamily(items.value, ids, name)
  return { items, load, family, label, groupLabel, withoutFamily, sequenceKind }
}
