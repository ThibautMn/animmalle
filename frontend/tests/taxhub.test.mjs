// Tests unitaires de `lib/taxhub.mjs : médias TaxHub.
import test from 'node:test'
import assert from 'node:assert/strict'
import { mediaExtension, mediaKind, isPreviewType } from '../lib/taxhub.mjs'

test('type d’un média TaxHub d’après son URL', () => {
  assert.equal(mediaKind({ url: 'https://t.org/m/a%20b.JPG' }), 'image')
  assert.equal(mediaKind({ url: 'https://t.org/m/a.mp4?x=1' }), 'video')
  assert.equal(mediaKind({ url: 'https://t.org/m/a.pdf' }), 'pdf')
  assert.equal(
    mediaExtension({ url: 'https://t.org/m/sans-extension' }),
    'file'
  )
})

test('URL invalide, absente ou non http(s) : aucune exception', () => {
  for (const url of [
    '',
    'pas une url',
    undefined,
    null,
    'javascript:alert(1)//x.pdf',
    'data:image/png;base64,xx',
    'ftp://t.org/a.jpg'
  ])
    assert.equal(mediaKind({ url }), 'file', String(url))
  assert.equal(mediaKind(undefined), 'file')
})

test('http: reste lisible (la vérification d’hôte est faite par le serveur)', () => {
  assert.equal(mediaKind({ url: 'http://t.org/a.png' }), 'image')
})

test('types d’aperçu acceptés', () => {
  for (const type of [
    'image/png',
    'image/jpeg',
    'audio/mpeg',
    'video/mp4',
    'application/pdf'
  ])
    assert.ok(isPreviewType(type), type)
  for (const type of [
    'image/svg+xml',
    'text/html',
    'application/xml',
    '',
    null
  ])
    assert.ok(!isPreviewType(type), String(type))
})
