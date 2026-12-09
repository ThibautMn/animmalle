// Tests de navigateur : recherches, filtres et pagination.
import { test, expect } from '@playwright/test'

// En-têtes CORS des réponses simulées de l'API.
const HEADERS = {
  'Access-Control-Allow-Origin': 'http://127.0.0.1:3107',
  'Access-Control-Allow-Credentials': 'true',
  'Access-Control-Allow-Headers': 'Content-Type,X-CSRF-Token',
  'Access-Control-Allow-Methods': 'GET,POST,PUT,DELETE'
}

/**
 * Simule l'API de recherche ; chaque résultat porte le numéro de la page demandée, pour suivre la pagination.
 *
 * @param {Page} page - Page Playwright.
 * @returns {Promise<object>} Erreurs de page et appels reçus.
 */
async function mock(page) {
  const errors = []
  const calls = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (message) => {
    if (message.type() === 'warning' && message.text().includes('[Vue warn]'))
      errors.push(message.text())
  })
  await page.route('https://api.animmalle.example.org/api/**', (route) => {
    const request = route.request()
    if (request.method() === 'OPTIONS')
      return route.fulfill({ status: 204, headers: HEADERS })
    const url = new URL(request.url())
    const path = url.pathname.replace('/api', '')
    const query = url.searchParams
    calls.push({ path, query })
    const json = (data) => route.fulfill({ json: data, headers: HEADERS })
    const number = Number(query.get('page'))
    if (path === '/auth/session')
      return json({
        user: { id: 1, name: 'Admin PNC' },
        role: 'administrateur',
        is_admin: true,
        csrf_token: 't'
      })
    if (path === '/animations')
      return json({
        items: [
          { id: number, titre: `Animation page ${number}`, statut: 1, tags: [] }
        ],
        total: 205,
        duree_min: 10,
        duree_max: 90
      })
    if (path === '/search')
      return json({
        items: [
          { id: number, titre: `Castor page ${number}`, statut: 1, tags: [] }
        ],
        total: 45,
        counts: { animations: 45, outils: 0, media: 0 }
      })
    if (path === '/sequences')
      return json({
        items: [
          {
            id: number,
            titre: `Séquence page ${number}`,
            animation: { titre: 'Animation source' }
          }
        ],
        total: 45
      })
    if (path === '/media')
      return json({
        items: [{ id: number, nom: `Média page ${number}`, extension: 'pdf' }],
        total: 30
      })
    if (path === '/files/config') return json({ allowed_extensions: ['pdf'] })
    return json({ items: [] })
  })
  // Appels reçus pour un chemin d'API.
  const callsTo = (path) => calls.filter((call) => call.path === path)
  // Paramètres du dernier appel pour un chemin d'API.
  const lastQuery = (path) => callsTo(path).at(-1).query
  return { errors, callsTo, lastQuery }
}

test('Catalogue des animations : pagination et retour en page 1 au filtrage', async ({
  page
}) => {
  const { errors, callsTo, lastQuery } = await mock(page)
  await page.goto('/animations')
  await expect(
    page.getByRole('link', { name: 'Animation page 1', exact: true })
  ).toBeVisible()
  // Attente au-delà de l'anti-rebond : l'initialisation des bornes de durée ne relance pas la recherche.
  await page.waitForTimeout(600)
  expect(callsTo('/animations')).toHaveLength(1)

  await page
    .getByRole('button', { name: 'Page 11', exact: true })
    .first()
    .click()
  await expect(
    page.getByRole('link', { name: 'Animation page 11', exact: true })
  ).toBeVisible()
  expect(lastQuery('/animations').get('page')).toBe('11')

  await page.locator('.search-field input').fill('  castor ')
  await expect(
    page.getByRole('link', { name: 'Animation page 1', exact: true })
  ).toBeVisible()
  expect(lastQuery('/animations').getAll('q')).toEqual(['castor'])
  expect(errors).toEqual([])
})

test('Page de recherche : pagination, compteurs et filtre de statut', async ({
  page
}) => {
  const { errors, lastQuery } = await mock(page)
  await page.goto('/search?q=castor')
  await expect(page.getByRole('link', { name: 'Castor page 1' })).toBeVisible()
  await expect(page.getByRole('tab', { name: 'Animations' })).toContainText(
    '45'
  )

  await page.getByRole('button', { name: 'Suivante' }).first().click()
  await expect(page.getByRole('link', { name: 'Castor page 2' })).toBeVisible()

  await page.locator('.status-box').getByRole('checkbox').first().click()
  await expect(page.getByRole('link', { name: 'Castor page 1' })).toBeVisible()
  expect(lastQuery('/search').getAll('statut')).toEqual(['1'])
  expect(errors).toEqual([])
})

test('Séquences existantes : pagination et mots recherchés séparément', async ({
  page
}) => {
  const { errors, lastQuery } = await mock(page)
  await page.goto('/animations/nouveau')
  await page
    .getByRole('button', { name: 'Ajouter une séquence existante' })
    .click()
  const picker = page.getByRole('dialog', {
    name: 'Ajouter une séquence existante'
  })
  await expect(picker.getByText('Séquence page 1')).toBeVisible()

  await picker.getByRole('button', { name: 'Suivante' }).click()
  await expect(picker.getByText('Séquence page 2')).toBeVisible()

  await picker.getByRole('searchbox').fill('loutre  rivière')
  await expect(picker.getByText('Séquence page 1')).toBeVisible()
  expect(lastQuery('/sequences').getAll('q')).toEqual(['loutre', 'rivière'])
  expect(errors).toEqual([])
})

test('Médiathèque d’une séquence : pagination, recherche et remise à zéro à la fermeture', async ({
  page
}) => {
  const { errors, callsTo, lastQuery } = await mock(page)
  await page.goto('/animations/nouveau')
  await page
    .getByRole('button', { name: 'Ajouter une séquence', exact: true })
    .click()
  const dialog = page.getByRole('dialog', { name: 'Ajouter un média' })
  // Ouvre la fenêtre d'ajout de média et l'onglet de la médiathèque.
  const openLibrary = async () => {
    await page.getByText('Ajouter un média').first().click()
    await dialog.getByRole('tab', { name: 'Médiathèque Anim’Malle' }).click()
  }

  await openLibrary()
  await expect(dialog.getByText('Média page 1').first()).toBeVisible()
  await dialog.getByRole('button', { name: 'Page suivante' }).first().click()
  await expect(dialog.getByText('Média page 2').first()).toBeVisible()
  await dialog.getByRole('searchbox').fill('loutre')
  await expect(dialog.getByText('Média page 1').first()).toBeVisible()
  expect(lastQuery('/media').get('q')).toBe('loutre')

  await dialog
    .getByRole('button', { name: 'Fermer', exact: true })
    .first()
    .click()
  const before = callsTo('/media').length
  await openLibrary()
  await expect(dialog.getByText('Média page 1').first()).toBeVisible()
  expect(callsTo('/media')).toHaveLength(before + 1)
  expect(lastQuery('/media').get('q')).toBe('')
  expect(errors).toEqual([])
})
