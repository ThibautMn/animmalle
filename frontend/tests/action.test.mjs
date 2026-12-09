// Tests unitaires de `lib/action.mjs : indicateurs d'occupation et d'erreur.
import test from 'node:test'
import assert from 'node:assert/strict'
import { runAction } from '../lib/action.mjs'

// États de départ : non occupé, avec une ancienne erreur à effacer.
const state = () => ({ busy: { value: false }, error: { value: 'ancienne' } })

test('une action réussie retourne son résultat et efface l’erreur', async () => {
  const refs = state()
  const result = await runAction(refs, async () => {
    assert.equal(refs.busy.value, true)
    assert.equal(refs.error.value, '')
    return 42
  })
  assert.equal(result, 42)
  assert.equal(refs.busy.value, false)
})

test('une action en échec retourne undefined et garde le message', async () => {
  const refs = state()
  const result = await runAction(refs, async () => {
    throw new Error('Refusé')
  })
  assert.equal(result, undefined)
  assert.equal(refs.error.value, 'Refusé')
  assert.equal(refs.busy.value, false)
})
