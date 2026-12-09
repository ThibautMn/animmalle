// Tests unitaires de `lib/object-urls.mjs : registre d'URL « blob: ».
import test from 'node:test'
import assert from 'node:assert/strict'
import { createObjectUrls } from '../lib/object-urls.mjs'

/**
 * Crée un faux fournisseur d'URL « blob: » qui numérote les URL créées et garde la liste des URL révoquées.
 *
 * @returns {{ revoked: string[], createObjectURL: Function, revokeObjectURL: Function }} Le fournisseur de test.
 */
function fakeUrl() {
  const revoked = []
  let count = 0
  return {
    revoked,
    createObjectURL: () => `blob:${++count}`,
    revokeObjectURL: (url) => revoked.push(url)
  }
}

test('remplacer ou vider une clé révoque l’ancienne URL', () => {
  const api = fakeUrl()
  const registry = createObjectUrls({}, api)
  assert.equal(registry.set('a', {}), 'blob:1')
  assert.equal(registry.set('a', {}), 'blob:2')
  assert.equal(registry.set('a', null), '')
  assert.deepEqual(api.revoked, ['blob:1', 'blob:2'])
  assert.deepEqual(registry.urls, {})
})

test('après dispose, tout est révoqué et plus rien n’est créé', () => {
  const api = fakeUrl()
  const registry = createObjectUrls({}, api)
  registry.set('a', {})
  registry.set('b', {})
  registry.dispose()
  assert.equal(registry.set('c', {}), '')
  assert.deepEqual(api.revoked, ['blob:1', 'blob:2'])
})
