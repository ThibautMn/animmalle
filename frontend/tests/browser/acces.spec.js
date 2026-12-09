// Tests de navigateur : accès à l'administration selon les droits de la session.
import { test, expect } from '@playwright/test'

// Origine du frontend servi pendant les tests.
const ORIGIN = 'http://127.0.0.1:3107'

/**
 * Simule l'API (session d'un utilisateur simple ou d'un éditeur du thésaurus) et note les appels et les erreurs de page.
 *
 * @param {Page} page - Page Playwright.
 * @param {object} session - Session renvoyée par `/auth/session`.
 * @returns {Promise<{ errors: string[], calls: string[] }>} Erreurs de page et chemins appelés.
 */
async function mock(page, session) {
  const errors = []
  const calls = []
  page.on('pageerror', (error) => errors.push(error.message))
  await page.route('https://api.animmalle.example.org/api/**', (route) => {
    const request = route.request()
    const path = new URL(request.url()).pathname.replace('/api', '')
    const headers = {
      'Access-Control-Allow-Origin': ORIGIN,
      'Access-Control-Allow-Credentials': 'true',
      'Access-Control-Allow-Headers': 'content-type,x-csrf-token',
      'Access-Control-Allow-Methods': 'GET,POST,PUT,DELETE,OPTIONS'
    }
    if (request.method() === 'OPTIONS')
      return route.fulfill({ status: 204, headers })
    calls.push(`${request.method()} ${path}`)
    const json = (data, status = 200) =>
      route.fulfill({ status, json: data, headers })
    if (path === '/auth/session')
      return json({
        user: { id: 2, name: 'Alice Martin' },
        role: 'animateur',
        is_admin: false,
        can_edit_thesaurus: false,
        csrf_token: 't',
        ...session
      })
    if (path === '/home')
      return json({ latest: null, comments: [], to_validate: null, mine: [] })
    if (path === '/thesaurus') return json({ items: [] })
    return json({ error: { message: 'Ressource introuvable.' } }, 404)
  })
  return { errors, calls }
}

test('Un utilisateur simple sur /administration revient à l’accueil sans appel d’administration', async ({
  page
}) => {
  const { errors, calls } = await mock(page, {})
  for (const url of [
    '/administration',
    '/administration?onglet=utilisateurs',
    '/thesaurus'
  ]) {
    await page.goto(url)
    await expect(page).toHaveURL(`${ORIGIN}/`)
    await expect(
      page.getByRole('heading', { name: 'Administration' })
    ).toHaveCount(0)
  }
  expect(calls.filter((c) => /^GET \/(accounts|banners)$/.test(c))).toEqual([])
  expect(errors).toEqual([])
})

test('Un éditeur du thésaurus accède à son seul onglet', async ({ page }) => {
  const { errors, calls } = await mock(page, { can_edit_thesaurus: true })
  await page.goto('/administration?onglet=utilisateurs')
  await expect(
    page.getByRole('heading', { name: 'Administration' })
  ).toBeVisible()
  await expect(page.getByRole('link', { name: 'Thésaurus' })).toBeVisible()
  await expect(page.getByRole('link', { name: 'Utilisateurs' })).toHaveCount(0)
  expect(calls.filter((c) => /^GET \/(accounts|banners)$/.test(c))).toEqual([])
  expect(errors).toEqual([])
})
