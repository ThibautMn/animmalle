// Tests unitaires de `lib/resources.mjs : chargement des fiches liées.
import test from 'node:test'
import assert from 'node:assert/strict'
import { ensureResources } from '../lib/resources.mjs'

test('chaque fiche est chargée une fois, avec repli en cas d’échec', async () => {
  const calls = []
  const cache = { 9: { id: 9 } }
  await ensureResources(
    [1, 2, 1],
    cache,
    async (id) => {
      calls.push(id)
      if (id === 2) throw new Error('absente')
      return { id, nom: 'Jeu' }
    },
    'Outil indisponible'
  )
  assert.deepEqual(calls, [1, 2])
  assert.deepEqual(cache, {
    1: { id: 1, nom: 'Jeu' },
    2: { id: 2, nom: 'Outil indisponible' },
    9: { id: 9 }
  })
})
