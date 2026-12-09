// Tests unitaires de `lib/status.mjs : statuts des animations.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { STATUSES, statusLabel } from '../lib/status.mjs'

test('Les statuts sont listés dans l’ordre, archivée comprise', () => {
  assert.deepEqual(
    STATUSES.map(([id]) => id),
    [1, 2, 3, 4]
  )
})

test('Le libellé se lit avec un numéro ou une chaîne', () => {
  assert.equal(statusLabel(2), 'À valider')
  assert.equal(statusLabel('4'), 'Archivée')
  assert.equal(statusLabel(undefined), '')
  assert.equal(statusLabel(9), '')
})
