// Tests unitaires de `lib/text.mjs : repli et extrait de texte.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { excerpt, foldText } from '../lib/text.mjs'

test('Le repli ignore accents et majuscules', () => {
  assert.equal(foldText('Développement Élève'), 'developpement eleve')
  assert.equal(foldText(null), '')
})

test('L’extrait retire le balisage et tient sur une ligne', () => {
  assert.equal(
    excerpt('<p>Un&nbsp;<strong>essai</strong></p><p>suite &amp; fin</p>', 140),
    'Un essai suite & fin'
  )
  assert.equal(excerpt('ligne 1\n\n  ligne 2', 140), 'ligne 1 ligne 2')
  assert.equal(excerpt(undefined, 140), '')
})

test('L’extrait n’est suivi de … que s’il est coupé', () => {
  assert.equal(excerpt('abcdef', 6), 'abcdef')
  assert.equal(excerpt('abcdefg', 6), 'abcdef…')
})
