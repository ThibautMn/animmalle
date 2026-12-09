// Tests unitaires de `lib/thesaurus.mjs : groupes du thésaurus.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { groupLabel, withoutFamily } from '../lib/thesaurus.mjs'

const items = [
  { id: 1, code: 'ref.lieux', label: 'Lieux', reference: '' },
  { id: 2, label: '1 heure', reference: 'ref.duree' },
  { id: 3, label: 'Forêt', reference: 'ref.lieux' }
]

test('Le libellé d’un groupe a un repli, par défaut le code sans « ref. »', () => {
  assert.equal(groupLabel(items, 'ref.lieux'), 'Lieux')
  assert.equal(groupLabel(items, 'ref.saison'), 'saison')
  assert.equal(groupLabel(items, 'ref.saison', ''), '')
  assert.equal(groupLabel(items, 'ref.saison', 'ref.saison'), 'ref.saison')
})

test('Les identifiants d’une famille sont retirés, les autres conservés', () => {
  assert.deepEqual(withoutFamily(items, [3, 2, 99], 'ref.duree'), [3, 99])
})
