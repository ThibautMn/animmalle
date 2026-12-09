// Tests unitaires de `lib/mediatype.mjs : type de média proposé d'après le format.
import test from 'node:test'
import assert from 'node:assert/strict'
import { guessMediaType } from '../lib/mediatype.mjs'

// Types de médias du thésaurus de test.
const types = ['Image', 'Photo', 'Vidéo', 'Bande-son', 'Support', 'Contes'].map(
  (label, id) => ({ id, label })
)

test('le type de média est déduit de l’extension du fichier', () => {
  const cases = {
    'a.JPG': 1,
    'b.png': 1,
    'c.mov': 2,
    'd.mp3': 3,
    'e.pdf': 4,
    'f.docx': 4,
    'g.zip': 4,
    sans_extension: 4
  }
  for (const [name, id] of Object.entries(cases))
    assert.equal(guessMediaType(name, types), id, name)
})

test('aucun type proposé si le thésaurus ne le contient pas', () => {
  assert.equal(guessMediaType('a.jpg', []), null)
})
