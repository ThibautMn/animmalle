// Tests unitaires de `lib/paths.mjs : adresses de fiches et chemins d'API.
import test from 'node:test'
import assert from 'node:assert/strict'
import {
  apiPath,
  bannerImagePath,
  isPageName,
  isResourceId,
  isAnimationId,
  resourcePath
} from '../lib/paths.mjs'

test('adresses des fiches', () => {
  assert.equal(resourcePath('animation', 3), '/animations/3')
  assert.equal(resourcePath('media', 3), '/materials/3')
  assert.equal(resourcePath('outil', 3), '/materials/3?kind=outil')
  assert.equal(
    resourcePath('outil', 3, { edit: true }),
    '/materials/3?kind=outil&edit=1'
  )
  assert.equal(resourcePath('media', 3, { edit: true }), '/materials/3?edit=1')
})

test('le nom d’une bannière est encodé', () => {
  assert.equal(
    bannerImagePath('été 1.jpg'),
    '/banners/%C3%A9t%C3%A9%201.jpg/image'
  )
})

test('apiPath encode chaque segment et accepte les entiers', () => {
  assert.equal(apiPath('animations', 12), '/animations/12')
  assert.equal(apiPath('animations', '12', 'file'), '/animations/12/file')
  assert.equal(
    apiPath('banners', 'été 1.jpg'),
    '/banners/%C3%A9t%C3%A9%201.jpg'
  )
})

test('apiPath refuse les traversées et les segments invalides', () => {
  for (const bad of [
    '../users/1',
    '..',
    '.',
    '',
    '%2e%2e',
    '..%2Fusers',
    '%252e%252e',
    'a/b',
    'a\\b',
    'a%2Fb',
    'a%5Cb',
    'a\nb',
    '%'
  ])
    assert.throws(() => apiPath('animations', bad), undefined, bad)
  for (const bad of [1.5, -1, NaN, null, undefined, {}])
    assert.throws(() => apiPath('animations', bad))
  assert.throws(() => apiPath())
})

test('identifiants et noms de page acceptés dans l’adresse', () => {
  for (const ok of ['1', '42', 'nouveau', '1234567890'])
    assert.ok(isResourceId(ok), ok)
  for (const bad of [
    '0',
    '01',
    '../users/1',
    '1/2',
    '-1',
    '12345678901',
    '',
    'x',
    ['1'],
    undefined
  ])
    assert.ok(!isResourceId(bad), String(bad))
  for (const ok of ['95b684e893334a07aadfc1a6e926e271', '7', 'nouveau'])
    assert.ok(isAnimationId(ok), ok)
  for (const bad of ['..', '../users/1', 'a/b', '', 'x'.repeat(41), undefined])
    assert.ok(!isAnimationId(bad), String(bad))
  for (const ok of ['accueil', 'a_b-C9']) assert.ok(isPageName(ok), ok)
  for (const bad of ['..', 'a/b', 'a b', '', 'x'.repeat(81), undefined])
    assert.ok(!isPageName(bad), String(bad))
})
