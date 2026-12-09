// Tests unitaires de `lib/user.mjs : noms, initiales et propositions de noms.
import assert from 'node:assert/strict'
import test from 'node:test'
import { firstName, initials, matchNames } from '../lib/user.mjs'

test('le prénom est le premier mot du nom', () => {
  assert.equal(firstName('Marie Dupont'), 'Marie')
  assert.equal(firstName('  Jean-Pierre   Martin '), 'Jean-Pierre')
  assert.equal(firstName('Marie'), 'Marie')
})

test('les initiales reprennent au plus les deux premiers mots, en majuscules', () => {
  assert.equal(initials('marie dupont'), 'MD')
  assert.equal(initials('  éloïse   de la Tour '), 'ÉD')
  assert.equal(initials('Marie'), 'M')
})

test('un nom absent donne un texte vide', () => {
  for (const name of ['', '   ', null, undefined]) {
    assert.equal(firstName(name), '')
    assert.equal(initials(name), '')
  }
})

test('les noms proposés sont triés par nom puis prénom, sans accents', () => {
  const names = ['Zoé Martin', 'Alice Durand', 'Émile Martin', 'Bob']
  assert.deepEqual(matchNames(names, ''), [
    'Bob',
    'Alice Durand',
    'Émile Martin',
    'Zoé Martin'
  ])
  assert.deepEqual(matchNames(names, ' emi '), ['Émile Martin'])
  assert.deepEqual(matchNames(names, 'Bob'), [])
  assert.deepEqual(matchNames(names, '', 2), ['Bob', 'Alice Durand'])
})
