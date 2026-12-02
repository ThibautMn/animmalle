import assert from 'node:assert/strict'
import test from 'node:test'
import { firstName, initials } from '../lib/user.mjs'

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
