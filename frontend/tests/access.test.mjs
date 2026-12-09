// Tests unitaires de `lib/access.mjs : droits d'accès à l'administration.
import assert from 'node:assert/strict'
import test from 'node:test'
import { canAdminister } from '../lib/access.mjs'

test('l’administration est ouverte aux administrateurs et aux éditeurs du thésaurus', () => {
  assert.equal(
    canAdminister({ is_admin: true, can_edit_thesaurus: true }),
    true
  )
  assert.equal(
    canAdminister({ is_admin: true, can_edit_thesaurus: false }),
    true
  )
  assert.equal(
    canAdminister({ is_admin: false, can_edit_thesaurus: true }),
    true
  )
})

test('un utilisateur simple, une session vide ou une valeur approximative sont refusés', () => {
  assert.equal(
    canAdminister({ is_admin: false, can_edit_thesaurus: false }),
    false
  )
  assert.equal(
    canAdminister({ is_admin: 'true', can_edit_thesaurus: 1 }),
    false
  )
  assert.equal(canAdminister({}), false)
  assert.equal(canAdminister(null), false)
})
