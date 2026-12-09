// Tests unitaires de `lib/catalog.mjs : filtres, requêtes et tri des catalogues.
import assert from 'node:assert/strict'
import test from 'node:test'
import {
  CATALOG_KINDS,
  catalogQuery,
  createDurationBounds,
  newCatalogFilters,
  sortArrow,
  toggleSort
} from '../lib/catalog.mjs'
import { resourcePath } from '../lib/paths.mjs'

test('les filtres sont présélectionnés par l’adresse', () => {
  const filters = newCatalogFilters({ auteur: 'Alice', statut: ['2', '9'] })
  assert.equal(filters.author, 'Alice')
  assert.deepEqual(filters.statuses, ['2'])
  assert.deepEqual(newCatalogFilters().statuses, [])
})

test('les critères envoyés dépendent du type de ressource', () => {
  const filters = {
    ...newCatalogFilters({ auteur: 'Alice', statut: '1' }),
    text: ' castor ',
    extraTerms: ['', 'loutre'],
    tags: [1],
    types: [2],
    difficulties: [3],
    durationMin: 10,
    durationMax: ''
  }
  assert.deepEqual(catalogQuery('animation', filters), {
    tag: [1],
    non_tag: [],
    auteur: 'Alice',
    statut: ['1'],
    duree_min: 10,
    q: ['castor', 'loutre']
  })
  assert.deepEqual(catalogQuery('media', filters), {
    tag: [1],
    non_tag: [],
    type: [2],
    non_type: [],
    q: ['castor', 'loutre']
  })
  assert.deepEqual(catalogQuery('outil', filters).difficulte, [3])
})

test('le tri s’inverse au second clic et la date commence par la plus récente', () => {
  const filters = newCatalogFilters()
  toggleSort(filters, 'date')
  assert.deepEqual([filters.sortMode, filters.sortDesc], ['date', true])
  assert.equal(sortArrow('date', true, 'date'), '↓')
  assert.equal(catalogQuery('media', filters).ordre, 'desc')
  toggleSort(filters, 'date')
  assert.equal(filters.sortDesc, false)
  toggleSort(filters, 'nom')
  assert.deepEqual([filters.sortMode, filters.sortDesc], ['nom', false])
  assert.equal(sortArrow('nom', false, 'nom'), '↓')
  assert.equal(sortArrow('nom', false, 'date'), '')
})

test('les bornes de durée sont remplies une seule fois', () => {
  const bounds = createDurationBounds()
  const filters = newCatalogFilters()
  bounds.apply(filters, { duree_min: 10, duree_max: 90 })
  assert.deepEqual([filters.durationMin, filters.durationMax], [10, 90])
  assert.equal(bounds.consumeFill(), true)
  assert.equal(bounds.consumeFill(), false)
  filters.durationMax = null
  bounds.apply(filters, { duree_min: 10, duree_max: 90 })
  assert.equal(filters.durationMax, null)
})

test('sans durée connue ou avec une borne saisie, rien n’est rempli', () => {
  for (const [saisie, result] of [
    [null, { duree_max: 0 }],
    [30, { duree_min: 10, duree_max: 90 }]
  ]) {
    const bounds = createDurationBounds()
    const filters = { ...newCatalogFilters(), durationMax: saisie }
    bounds.apply(filters, result)
    assert.equal(filters.durationMax, saisie)
    assert.equal(filters.durationMin, null)
    assert.equal(bounds.consumeFill(), false)
  }
})

test('chaque type a une adresse de création cohérente avec ses fiches', () => {
  assert.equal(CATALOG_KINDS.outil.createPath, resourcePath('outil', 'nouveau'))
  assert.equal(
    CATALOG_KINDS.animation.createPath,
    resourcePath('animation', 'nouveau')
  )
})
