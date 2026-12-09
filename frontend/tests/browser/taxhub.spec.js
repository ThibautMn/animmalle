// Tests de navigateur : médiathèque du PNC (TaxHub relayé par l'API).
import { test, expect } from '@playwright/test'

// PNG d'un pixel, pour les aperçus.
const PIXEL = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
  'base64'
)
// En-têtes CORS des réponses simulées de l'API.
const CORS = {
  'Access-Control-Allow-Origin': 'http://127.0.0.1:3107',
  'Access-Control-Allow-Credentials': 'true'
}

const tags = [
  ['ref.type_seq', 'Partie'],
  ['ref.approches', 'Approche'],
  ['ref.modalites', 'Modalité'],
  ['ref.duree', 'Durée totale'],
  ['ref.type_mat', 'Photo'],
  ['ref.type_outil', 'Débats'],
  ['ref.difficulte', 'Facile'],
  ['ref.thematiques', 'Faune']
].map(([reference, label], index) => ({
  id: index + 1,
  reference,
  label,
  code: ''
}))

test('Médiathèque PNC : URL invalide tolérée, aperçu relayé par l’API, jamais TaxHub', async ({
  page
}) => {
  const external = []
  const calls = []
  page.on('request', (request) => {
    const url = new URL(request.url())
    if (!['127.0.0.1', 'api.animmalle.example.org'].includes(url.hostname))
      if (url.protocol.startsWith('http')) external.push(request.url())
  })
  await page.route('https://api.animmalle.example.org/api/**', (route) => {
    const path = new URL(route.request().url()).pathname.replace('/api', '')
    calls.push(path)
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
    if (path === '/thesaurus') return response({ items: tags })
    if (path === '/taxhub/taxa') return response({ items: [taxon()] })
    if (path === '/taxhub/taxa/92') return response(taxon())
    if (path === '/taxhub/taxa/92/media')
      return response({
        items: [
          media(5, 'Salamandre', 'https://taxhub.example.org/m/a.png'),
          media(6, 'Cassé', 'pas une url'),
          media(7, 'Piégé', 'javascript:alert(1)//x.pdf')
        ]
      })
    if (path === '/taxhub/taxa/92/media/5/preview')
      return route.fulfill({
        body: PIXEL,
        contentType: 'image/png',
        headers: CORS
      })
    if (path.endsWith('/preview'))
      return route.fulfill({
        status: 422,
        json: { error: { message: 'Aperçu indisponible.' } },
        headers: CORS
      })
    return route.fulfill({ status: 404, json: {}, headers: CORS })
  })
  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  await page.goto('/animations/nouveau')
  await page
    .getByRole('button', { name: 'Ajouter une séquence', exact: true })
    .click()
  await page.getByRole('button', { name: 'Ajouter un média' }).click()
  await page.getByRole('tab', { name: 'Médiathèque du PNC' }).click()
  await page
    .getByLabel('Rechercher un taxon dans Taxref')
    .pressSequentially('sala')
  await page.locator('#pnc-suggestions button').first().click()
  await expect(page.getByText('Salamandre').first()).toBeVisible()
  await expect(page.getByText('Cassé')).toBeVisible()
  await expect(page.locator('.pnc-library img')).toHaveCount(1)
  await page.getByRole('button', { name: 'Aperçu de Salamandre' }).click()
  await expect(page.locator('.preview-dialog .media-preview img')).toBeVisible()
  expect(await page.locator('.preview-dialog img').getAttribute('src')).toMatch(
    /^blob:/
  )
  await page.keyboard.press('Escape')
  await page.getByRole('button', { name: 'Aperçu de Cassé' }).click()
  await expect(page.getByRole('alert').last()).toContainText('indisponible')
  expect(external).toEqual([])
  expect(errors).toEqual([])
  expect(calls).toContain('/taxhub/taxa/92/media/5/preview')
})

/**
 * Crée un taxon de test.
 *
 * @returns {object} Taxon Taxref.
 */
function taxon() {
  return { cd_ref: 92, lb_nom: 'Salamandra salamandra', nom_vern: 'Salamandre' }
}
/**
 * Crée un média TaxHub de test.
 *
 * @param {number} id_media - Identifiant.
 * @param {string} titre - Titre.
 * @param {string} url - Adresse du fichier.
 * @returns {object} Média TaxHub.
 */
function media(id_media, titre, url) {
  return { id_media, titre, auteur: '', source: '', licence: '', url }
}
