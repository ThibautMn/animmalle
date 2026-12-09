// Tests de navigateur : retour du flux OpenID Connect.
import { test, expect } from '@playwright/test'

// En-têtes CORS des réponses simulées de l'API.
const CORS = {
  'Access-Control-Allow-Origin': 'http://127.0.0.1:3107',
  'Access-Control-Allow-Credentials': 'true'
}

/**
 * Simule l'API OpenID Connect et note les chemins appelés.
 *
 * @param {Page} page - Page Playwright.
 * @param {{ authorizeUrl: string, calls: string[] }} options - Adresse d'autorisation renvoyée et liste des appels, complétée.
 * @returns {Promise<void>} Rien.
 */
async function mockApi(page, { authorizeUrl, calls }) {
  await page.route('https://api.animmalle.example.org/api/**', (route) => {
    const path = new URL(route.request().url()).pathname.replace('/api', '')
    calls.push(path)
    const response = (json) => route.fulfill({ json, headers: CORS })
    if (path === '/auth/oidc/config')
      return response({
        enabled: true,
        provider: 'Test',
        only: false,
        authorization_origin: 'https://idp.example.org',
        allow_http: false
      })
    if (path === '/auth/session')
      return response({ user: null, csrf_token: 'token' })
    if (path === '/auth/oidc/authorize') return response({ url: authorizeUrl })
    return route.fulfill({
      status: 404,
      json: { error: { message: 'Ressource introuvable.' } },
      headers: CORS
    })
  })
}

for (const authorizeUrl of [
  'javascript:window.__xss=1',
  'https://evil.example.net/authorize'
]) {
  test(`URL d’autorisation refusée : ${authorizeUrl}`, async ({ page }) => {
    const calls = []
    await mockApi(page, { authorizeUrl, calls })
    await page.goto('/')
    await page.getByRole('button', { name: /Connexion via/ }).click()
    await expect(page.getByRole('alert')).toContainText('invalide')
    await expect(page).toHaveURL(/127\.0\.0\.1:3107\/$/)
    expect(await page.evaluate(() => window.__xss)).toBeUndefined()
    expect(
      await page.evaluate(() => sessionStorage.getItem('animmalle:oidc'))
    ).toBeNull()
  })
}

test('retour OIDC avec un état différent : aucun échange du code', async ({
  page
}) => {
  const calls = []
  await mockApi(page, { authorizeUrl: 'https://idp.example.org/a', calls })
  await page.addInitScript(() =>
    sessionStorage.setItem(
      'animmalle:oidc',
      JSON.stringify({
        state: 'attendu',
        verifier: 'v',
        back: '/',
        silent: false
      })
    )
  )
  await page.goto('/oidc?code=secret&state=autre')
  await expect(page.getByRole('alert')).toContainText('refusée ou a expiré')
  expect(calls).not.toContain('/auth/oidc/callback')
  expect(page.url()).not.toContain('code=')
})
