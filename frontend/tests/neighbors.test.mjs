// Tests unitaires de `lib/neighbors.mjs : fiches précédente et suivante.
import test from 'node:test'
import assert from 'node:assert/strict'
import { findNeighbors } from '../lib/neighbors.mjs'

test('les voisins sont cherchés dans la dernière recherche', async () => {
  const criteria = { value: { q: 'forêt' } }
  const queries = []
  const result = await findNeighbors(async (query) => {
    queries.push(query)
    return { found: true }
  }, criteria)
  assert.deepEqual(result, { found: true })
  assert.deepEqual(queries, [{ q: 'forêt' }])
})

test('une fiche hors recherche revient à la liste complète', async () => {
  const criteria = { value: { q: 'forêt' } }
  const queries = []
  const result = await findNeighbors(async (query) => {
    queries.push(query)
    return { found: !query.q }
  }, criteria)
  assert.equal(criteria.value, null)
  assert.deepEqual(queries, [{ q: 'forêt' }, {}])
  assert.deepEqual(result, { found: true })
})

test('une fiche introuvable n’a pas de voisins', async () => {
  let count = 0
  const result = await findNeighbors(
    async () => {
      count++
      return { found: false }
    },
    { value: null }
  )
  assert.equal(result, null)
  assert.equal(count, 1)
})
