import test from 'node:test'
import assert from 'node:assert/strict'
import { bannerImagePath, resourcePath } from '../lib/paths.mjs'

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
