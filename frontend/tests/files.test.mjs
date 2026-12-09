// Tests unitaires de `lib/files.mjs : familles de fichiers et tailles.
import test from 'node:test'
import assert from 'node:assert/strict'
import {
  fileExtension,
  fileKind,
  formatFileSize,
  kindFromTypeLabel,
  typeIdForKind
} from '../lib/files.mjs'

test('extension en minuscules, nom entier sans point', () => {
  assert.equal(fileExtension('Photo.du.PARC.JPG'), 'jpg')
  assert.equal(fileExtension('sans_extension'), 'sans_extension')
  assert.equal(fileExtension('/media/'), '/media/')
  assert.equal(fileExtension(undefined), '')
})

test('famille d’une extension', () => {
  const cases = {
    JPG: 'image',
    mkv: 'video',
    flac: 'audio',
    pdf: 'pdf',
    odp: 'presentation',
    txt: 'document',
    csv: 'spreadsheet',
    zip: 'archive',
    tif: 'file',
    '': 'file'
  }
  for (const [extension, kind] of Object.entries(cases))
    assert.equal(fileKind(extension), kind, extension)
  assert.equal(fileKind(null), 'file')
})

test('taille lisible d’un fichier', () => {
  assert.equal(formatFileSize(undefined), '')
  assert.equal(formatFileSize(0), '0 o')
  assert.equal(formatFileSize(1023), '1023 o')
  assert.equal(formatFileSize(1536), '1,5 Ko')
  assert.equal(formatFileSize(5 * 1024 * 1024), '5,0 Mo')
})

test('famille déduite du libellé d’un type', () => {
  const cases = {
    Photo: 'image',
    VIDÉO: 'video',
    Film: 'video',
    'Bande-son': 'audio',
    Document: 'file',
    '': 'file'
  }
  for (const [label, kind] of Object.entries(cases))
    assert.equal(kindFromTypeLabel(label), kind, label)
})

test('type du thésaurus proche d’une famille, premier type par défaut', () => {
  const types = ['Support', 'Photo', 'Vidéo', 'Bande-son', 'Document'].map(
    (label, id) => ({ id, label })
  )
  const cases = { image: 1, video: 2, audio: 3, pdf: 4, archive: 0, file: 0 }
  for (const [kind, id] of Object.entries(cases))
    assert.equal(typeIdForKind(kind, types), id, kind)
  assert.equal(typeIdForKind('image', []), undefined)
})
