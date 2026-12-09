// Tests de navigateur : identifiants de route piégés (traversée de chemin).
import { test, expect } from '@playwright/test'

// En-têtes CORS des réponses simulées de l'API.
const CORS = {
  'Access-Control-Allow-Origin': 'http://127.0.0.1:3107',
  'Access-Control-Allow-Credentials': 'true'
}

test('Un identifiant de route piégé donne une 404 sans requête détournée', async ({
  page
}) => {
  const requests = []
  await page.route('https://api.animmalle.example.org/api/**', (route) => {
    const path = new URL(route.request().url()).pathname.replace('/api', '')
    requests.push(`${route.request().method()} ${path}`)
    const response = (json) => route.fulfill({ json, headers: CORS })
    if (path === '/auth/oidc/config')
      return response({ enabled: false, provider: 'OpenID', only: false })
    if (path === '/auth/session')
      return response({
        user: { name: 'Alice', groups: [] },
        is_admin: true,
        can_edit_thesaurus: true,
        csrf_token: 'token'
      })
    if (path === '/thesaurus') return response({ items: [] })
    return route.fulfill({
      status: 404,
      json: { error: { message: 'Ressource introuvable.' } },
      headers: CORS
    })
  })
  for (const url of [
    '/animations/..%2Fusers%2F1',
    '/materials/..%2Fusers%2F1',
    '/materials/..%2Faccounts%2F1?kind=outil',
    '/pages/..%2Fusers'
  ]) {
    await page.goto(url)
    await page.waitForTimeout(400)
    await expect(page.locator('body')).toContainText(/404|introuvable/i)
  }
  expect(requests.filter((r) => /users|accounts|\.\./.test(r))).toEqual([])
  expect(
    requests.filter((r) =>
      /^(GET) \/(animations|materials|outils|pages)\//.test(r)
    )
  ).toEqual([])
})
