// Tests unitaires de `lib/paged-search.mjs : recherche paginée, anti-rebond et réponses obsolètes.
import assert from 'node:assert/strict'
import test from 'node:test'
import {
  createDebounce,
  createLatest,
  createPagedSearch,
  pageCountFor
} from '../lib/paged-search.mjs'

/**
 * Crée les états (refs simulées) d'une recherche paginée.
 *
 * @returns {object} Objets `{ value }` : items, total, page, busy, error.
 */
const makeState = () => ({
  items: { value: [] },
  total: { value: 0 },
  page: { value: 1 },
  busy: { value: false },
  error: { value: '' }
})

/**
 * Crée un faux appel d'API dont le test choisit l'ordre des réponses.
 *
 * @returns {{ calls: Array, fetch: Function }} Les requêtes en attente (avec `resolve` et `reject`) et la fonction d'appel.
 */
function makeFetch() {
  const calls = []
  const fetch = (endpoint, { query }) =>
    new Promise((resolve, reject) =>
      calls.push({ endpoint, query, resolve, reject })
    )
  return { calls, fetch }
}

/**
 * Prépare une recherche paginée de test.
 *
 * @param {object} options - Options qui remplacent celles par défaut.
 * @returns {object} États, requêtes en attente et actions de la recherche.
 */
function setup(options = {}) {
  const state = makeState()
  const { calls, fetch } = makeFetch()
  const actions = createPagedSearch({
    state,
    fetch,
    endpoint: '/media',
    buildQuery: () => ({ q: 'a' }),
    pageSize: 10,
    ...options
  })
  return { state, calls, ...actions }
}

test('seule la dernière requête reste courante', () => {
  const latest = createLatest()
  const first = latest()
  assert.equal(first(), true)
  const second = latest()
  assert.equal(first(), false)
  assert.equal(second(), true)
})

test('l’anti-rebond n’exécute que la dernière tâche, sauf annulation', (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  const done = []
  const debounce = createDebounce(300)
  debounce.schedule(() => done.push(1))
  debounce.schedule(() => done.push(2))
  t.mock.timers.tick(299)
  assert.deepEqual(done, [])
  t.mock.timers.tick(1)
  assert.deepEqual(done, [2])
  debounce.schedule(() => done.push(3))
  debounce.cancel()
  t.mock.timers.tick(300)
  assert.deepEqual(done, [2])
})

test('il y a toujours au moins une page', () => {
  assert.equal(pageCountFor(0, 20), 1)
  assert.equal(pageCountFor(20, 20), 1)
  assert.equal(pageCountFor(21, 20), 2)
})

test('une réponse obsolète est ignorée', async () => {
  const seen = []
  const { state, calls, search } = setup({
    onResult: (result) => seen.push(result.total)
  })
  const first = search()
  const second = search()
  calls[1].resolve({ items: ['récent'], total: 1 })
  await second
  calls[0].resolve({ items: ['ancien'], total: 9 })
  await first
  assert.deepEqual(state.items.value, ['récent'])
  assert.equal(state.total.value, 1)
  assert.equal(state.busy.value, false)
  assert.deepEqual(seen, [1])
})

test('une réponse obsolète ne libère pas l’indicateur d’occupation', async () => {
  const { state, calls, search } = setup()
  const first = search()
  search()
  calls[0].reject(new Error('ancienne'))
  await first
  assert.equal(state.busy.value, true)
  assert.equal(state.error.value, '')
})

test('en cas d’erreur, les résultats sont conservés sauf demande contraire', async () => {
  for (const clearOnError of [false, true]) {
    const { state, calls, search } = setup({ clearOnError })
    state.items.value = ['a']
    state.total.value = 1
    const done = search()
    calls[0].reject(new Error('panne'))
    await done
    assert.equal(state.error.value, 'panne')
    assert.equal(state.busy.value, false)
    assert.deepEqual(state.items.value, clearOnError ? [] : ['a'])
    assert.equal(state.total.value, clearOnError ? 0 : 1)
  }
})

test('sans critères, les résultats sont vidés sans requête', async () => {
  let cleared = false
  const { state, calls, search } = setup({
    buildQuery: () => null,
    onClear: () => (cleared = true)
  })
  state.items.value = ['a']
  state.total.value = 1
  await search()
  assert.equal(calls.length, 0)
  assert.deepEqual(state.items.value, [])
  assert.equal(state.total.value, 0)
  assert.equal(cleared, true)
})

test('le changement de page reste dans les limites', async () => {
  const { state, calls, go, search } = setup()
  state.total.value = 25
  assert.equal(await go(0), false)
  assert.equal(await go(4), false)
  assert.equal(await go(1), false)
  assert.equal(calls.length, 0)
  const moved = go(3)
  assert.deepEqual(calls[0].query, { page: 3, page_size: 10, q: 'a' })
  calls[0].resolve({ items: [], total: 25 })
  assert.equal(await moved, true)
  search(true)
  assert.equal(calls[1].query.page, 1)
})

test('la remise à zéro abandonne la recherche en attente ou en cours', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  const { state, calls, search, searchSoon, reset } = setup()
  const running = search()
  searchSoon()
  reset()
  t.mock.timers.tick(300)
  assert.equal(calls.length, 1)
  assert.equal(state.busy.value, false)
  calls[0].resolve({ items: ['tard'], total: 1 })
  await running
  assert.deepEqual(state.items.value, [])
})

test('la remise à zéro ne libère pas un indicateur occupé par une autre tâche', () => {
  const { state, reset } = setup()
  state.busy.value = true
  reset()
  assert.equal(state.busy.value, true)
})
