// Tests de navigateur : un contenu riche piégé n'exécute aucun script.
import { test, expect } from '@playwright/test'

// En-têtes CORS des réponses simulées de l'API.
const CORS = {
  'Access-Control-Allow-Origin': 'http://127.0.0.1:3107',
  'Access-Control-Allow-Credentials': 'true'
}
const ATTACK =
  '<p>texte</p><img src=x onerror="window.__xss=1"><a href="javascript:window.__xss=2">lien</a><a href="https://exemple.fr">ok</a>'

test('Un contenu riche piégé n’exécute aucun script', async ({ page }) => {
  await page.route('https://api.animmalle.example.org/api/**', (route) => {
    const path = new URL(route.request().url()).pathname.replace('/api', '')
    const response = (json) => route.fulfill({ json, headers: CORS })
    if (path === '/auth/oidc/config')
      return response({ enabled: false, provider: 'OpenID', only: false })
    if (path === '/auth/session')
      return response({
        user: { name: 'Alice', groups: [] },
        is_admin: false,
        can_edit_thesaurus: false,
        csrf_token: 'token'
      })
    if (path === '/thesaurus') return response({ items: [] })
    if (path === '/pages/xss')
      return response({ contenu: '', html: ATTACK, documents: [] })
    return route.fulfill({
      status: 404,
      json: { error: { message: 'Ressource introuvable.' } },
      headers: CORS
    })
  })
  await page.goto('/pages/xss')
  const view = page.locator('.page-html')
  await expect(view).toContainText('texte')
  await expect(view.locator('img[onerror]')).toHaveCount(0)
  await expect(view.locator('a[href^="javascript"]')).toHaveCount(0)
  await expect(view.locator('a[href="https://exemple.fr"]')).toHaveAttribute(
    'rel',
    'noopener noreferrer'
  )
  await page.waitForTimeout(300)
  expect(await page.evaluate(() => window.__xss)).toBeUndefined()
})
