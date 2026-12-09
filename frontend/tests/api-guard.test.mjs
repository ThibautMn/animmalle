// Tests unitaires de `lib/api-guard.mjs : contrôle des chemins d'API, jeton CSRF et messages d'erreur.
import test from 'node:test'
import assert from 'node:assert/strict'
import {
  buildApiUrl,
  checkApiPath,
  csrfHeaders,
  errorMessage
} from '../lib/api-guard.mjs'

test('chemins refusés', () => {
  for (const bad of [
    'https://evil',
    '//evil',
    '/\\evil',
    '/a/../b',
    '/a/%2e%2e/b',
    '/a/%252e%252e/b',
    '/a/%2fb',
    '/a/./b',
    'animations/1',
    '',
    null,
    '/a\\b',
    '/a%5Cb'
  ])
    assert.throws(() => checkApiPath(bad), undefined, String(bad))
})

test('chemins acceptés', () => {
  for (const ok of [
    '/animations/12',
    '/animations/12/file?natif=1',
    '/thesaurus/3/pictogram?v=a/../b',
    '/banners/%C3%A9t%C3%A9.jpg/image'
  ])
    assert.equal(checkApiPath(ok), ok)
  assert.equal(buildApiUrl('http://x/api', '/a/1'), 'http://x/api/a/1')
  assert.throws(() => buildApiUrl('http://x/api', '//evil'))
})

test('jeton CSRF réservé aux méthodes non sûres', () => {
  assert.deepEqual(csrfHeaders(undefined, 't'), {})
  assert.deepEqual(csrfHeaders('get', 't'), {})
  assert.deepEqual(csrfHeaders('POST', 't'), { 'X-CSRF-Token': 't' })
  assert.deepEqual(csrfHeaders('delete', 't'), { 'X-CSRF-Token': 't' })
  assert.deepEqual(csrfHeaders('POST', ''), {})
})

test('message d’erreur borné et sans balise', () => {
  assert.match(errorMessage(null), /inaccessible/)
  assert.equal(errorMessage({ message: 'a<b>c</b>' }), 'ac')
  assert.equal(errorMessage({ message: 'x'.repeat(1000) }).length, 300)
  assert.match(errorMessage({ message: 'm', fields: { a: 1 } }), /— \{"a":1\}/)
})
