// Tests unitaires de `lib/oidc.mjs : garde du flux OpenID Connect.
import assert from 'node:assert/strict'
import test from 'node:test'
import { checkAuthorizationUrl, safeReturnPath } from '../lib/oidc.mjs'

test('chemin de retour : seuls les chemins internes sont acceptés', () => {
  for (const ok of ['/', '/animations/7', '/search?q=a%20b'])
    assert.equal(safeReturnPath(ok), ok)
  for (const bad of [
    '//evil',
    '/\\evil',
    '/a\\b',
    'https://evil',
    'javascript:alert(1)',
    '/oidc',
    '/oidc?code=1',
    '/a\nb',
    '',
    undefined,
    42
  ])
    assert.equal(safeReturnPath(bad), '/', String(bad))
})

const config = { authorization_origin: 'https://idp.test', allow_http: false }

test('adresse d’autorisation : https et origine annoncée', () => {
  const url = 'https://idp.test/authorize?state=x'
  assert.equal(checkAuthorizationUrl(url, config), url)
  for (const bad of [
    'javascript:alert(1)',
    'data:text/html,x',
    'https://evil.test/authorize',
    'https://idp.test.evil.test/a',
    'https://user:pw@idp.test/a',
    'http://idp.test/authorize',
    '//idp.test/a',
    'pas une url',
    undefined
  ])
    assert.throws(() => checkAuthorizationUrl(bad, config), String(bad))
})

test('adresse d’autorisation : http seulement si le backend l’autorise', () => {
  const dev = {
    authorization_origin: 'http://localhost:8080',
    allow_http: true
  }
  assert.ok(checkAuthorizationUrl('http://localhost:8080/a', dev))
  assert.throws(() =>
    checkAuthorizationUrl('http://localhost:8080/a', {
      ...dev,
      allow_http: false
    })
  )
  assert.throws(() =>
    checkAuthorizationUrl('https://idp.test/a', { authorization_origin: null })
  )
})
