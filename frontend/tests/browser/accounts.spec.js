// Tests de navigateur : connexion, mots de passe et administration des comptes.
import { test, expect } from '@playwright/test'

// Origine du frontend servi pendant les tests.
const ORIGIN = 'http://127.0.0.1:3107'

/**
 * Simule l'API des comptes et note les appels et les erreurs de page.
 *
 * @param {Page} page - Page Playwright.
 * @param {string | null} role - Rôle de la session ; null pour un visiteur non connecté.
 * @returns {Promise<object>} Erreurs de page, appels et état simulé.
 */
async function mock(page, role) {
  const errors = []
  const calls = []
  page.on('pageerror', (error) => errors.push(error.message))
  const accounts = [
    {
      id: 1,
      identifiant: 'esolier',
      nom: 'Admin PNC',
      email: 'admin@pnc.fr',
      role: 'administrateur',
      organisme: 'PNC',
      externe: false,
      role_impose: true,
      actif: true,
      soi: true
    },
    {
      id: 2,
      identifiant: 'jdupont',
      nom: 'Jeanne Dupont',
      email: 'jeanne@pnc.fr',
      role: 'animateur',
      organisme: 'PNC',
      externe: false,
      role_impose: false,
      actif: true,
      soi: false
    },
    {
      id: 3,
      identifiant: 'paul@exemple.org',
      nom: 'Paul Externe',
      email: 'paul@exemple.org',
      role: 'visiteur',
      organisme: 'Extérieur',
      externe: true,
      role_impose: false,
      actif: false,
      soi: false
    }
  ]
  const headers = {
    'Access-Control-Allow-Origin': ORIGIN,
    'Access-Control-Allow-Credentials': 'true',
    'Access-Control-Allow-Headers': 'Content-Type,X-CSRF-Token',
    'Access-Control-Allow-Methods': 'GET,POST,PUT,DELETE'
  }
  await page.route('https://api.animmalle.example.org/api/**', (route) => {
    const request = route.request()
    const url = new URL(request.url())
    const path = url.pathname.replace('/api', '')
    const method = request.method()
    if (method === 'OPTIONS') return route.fulfill({ status: 204, headers })
    calls.push({ path, method, body: request.postData() })
    const json = (data, status = 200) =>
      route.fulfill({ status, json: data, headers })
    if (path === '/auth/session')
      return json({
        user: role ? { id: 1, name: 'Admin PNC' } : null,
        role,
        is_admin: role === 'administrateur',
        can_edit_thesaurus: false,
        csrf_token: 't'
      })
    if (path === '/auth/oidc/config')
      return json({ enabled: false, provider: 'Échange', only: false })
    if (path === '/auth/password/forgot') return json({ mail_enabled: true })
    if (path === '/auth/password/reset')
      return route.fulfill({ status: 204, headers })
    if (path === '/accounts/check-email') {
      const taken = url.searchParams.get('email') === 'agent@pnc.fr'
      return json({
        available: !taken,
        message: taken
          ? 'Cette adresse appartient à un compte de l’annuaire (LDAP).'
          : ''
      })
    }
    if (path === '/accounts' && method === 'POST')
      return json({ ...request.postDataJSON(), id: 4, mail: 'sent' }, 201)
    if (path === '/accounts')
      return json({ items: accounts, mail_enabled: true })
    if (path.startsWith('/accounts/')) return json({ mail: 'sent' })
    if (path === '/home')
      return json({ latest: null, comments: [], to_validate: null, mine: [] })
    if (path === '/animations') return json({ items: [], total: 0 })
    if (path === '/thesaurus' || path === '/authors') return json({ items: [] })
    return json({ error: { message: 'Ressource introuvable.' } }, 404)
  })
  return { errors, calls }
}

test('Page de connexion, demande et choix du mot de passe', async ({
  page
}) => {
  const { errors, calls } = await mock(page, null)
  await page.goto('/')
  await expect(
    page.getByRole('link', { name: 'eleonore.solier@cevennes-parcnational.fr' })
  ).toBeVisible()
  await page.screenshot({ path: 'test-results/connexion.png', fullPage: true })
  await page.getByRole('link', { name: 'Mot de passe oublié ?' }).click()
  await page
    .getByLabel('Adresse mail', { exact: true })
    .fill('paul@exemple.org')
  await page.getByRole('button', { name: 'Recevoir un lien' }).click()
  await expect(page.getByRole('status')).toContainText('Si un compte extérieur')
  await page.goto('/mot-de-passe#jeton-de-test-suffisamment-long')
  await page
    .getByLabel('Nouveau mot de passe (10 caractères minimum)')
    .fill('mot-de-passe-solide')
  await page.getByLabel('Confirmer le mot de passe').fill('mot-de-passe-solide')
  await page.getByRole('button', { name: 'Enregistrer' }).click()
  await expect(page.getByRole('status')).toContainText('enregistré')
  expect(
    JSON.parse(calls.find((call) => call.path === '/auth/password/reset').body)
      .token
  ).toBe('jeton-de-test-suffisamment-long')
  expect(errors).toEqual([])
})

test('Administration des utilisateurs : liste, création contrôlée et modification', async ({
  page
}) => {
  const { errors, calls } = await mock(page, 'administrateur')
  await page.goto('/administration?onglet=utilisateurs')
  await expect(
    page.getByRole('button', { name: /Modifier le compte/ })
  ).toHaveCount(1)
  await expect(
    page.getByRole('button', { name: /Supprimer le compte/ })
  ).toHaveCount(1)
  await expect(page.getByLabel('Droits de Admin PNC')).toBeDisabled()
  await page.screenshot({
    path: 'test-results/utilisateurs.png',
    fullPage: true
  })
  await page
    .getByLabel('Droits de Jeanne Dupont')
    .selectOption('administrateur')
  await expect
    .poll(() =>
      calls.some(
        (call) => call.path === '/accounts/2/role' && call.method === 'PUT'
      )
    )
    .toBe(true)
  await page.getByRole('link', { name: 'Ajouter un compte' }).click()
  await expect(
    page.getByRole('combobox', { name: 'Droits', exact: true })
  ).toHaveValue('visiteur')
  await page.getByLabel('Prénom et nom').fill('Nouvelle Personne')
  const email = page.getByLabel('Adresse mail (identifiant de connexion)')
  const submit = page.getByRole('button', { name: 'Valider' })
  await email.fill('agent@pnc.fr')
  await expect(email).toHaveClass(/field-invalid/)
  await expect(submit).toBeDisabled()
  await page.screenshot({
    path: 'test-results/compte-refuse.png',
    fullPage: true
  })
  await email.fill('nouvelle@exemple.org')
  await expect(submit).toBeEnabled()
  await expect(email).not.toHaveClass(/field-invalid/)
  await submit.click()
  await expect(
    page.getByRole('status').filter({ hasText: 'Un message a été envoyé' })
  ).toBeVisible()
  await page.getByRole('button', { name: /Modifier le compte/ }).click()
  await page
    .getByRole('button', { name: 'Réinitialiser le mot de passe' })
    .click()
  await expect(
    page.getByRole('dialog').getByRole('status').filter({ hasText: 'envoyé' })
  ).toBeVisible()
  await page.screenshot({ path: 'test-results/compte-modification.png' })
  await expect(submit).toBeEnabled()
  await page
    .getByRole('combobox', { name: 'Droits', exact: true })
    .selectOption('animateur')
  await submit.click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  expect(
    JSON.parse(
      calls.find((call) => call.path === '/accounts/3' && call.method === 'PUT')
        .body
    ).role
  ).toBe('animateur')
  expect(errors).toEqual([])
})

test('Un visiteur ne voit aucune action de création', async ({ page }) => {
  const { errors } = await mock(page, 'visiteur')
  await page.goto('/')
  await expect(
    page.getByRole('link', { name: 'Parcourir la pédathèque' })
  ).toBeVisible()
  await expect(
    page.getByRole('link', { name: 'Créer une animation' })
  ).toHaveCount(0)
  await page.goto('/animations')
  await expect(
    page.getByText('Aucune ressource pour ces critères.')
  ).toBeVisible()
  await expect(
    page.getByRole('link', { name: 'Créer une animation' })
  ).toHaveCount(0)
  await page.goto('/animations/nouveau')
  await expect(page.getByRole('alert')).toContainText('uniquement de consulter')
  await page.getByRole('link', { name: 'Pédathèque', exact: true }).click()
  await expect(
    page.getByText('Aucune ressource pour ces critères.')
  ).toBeVisible()
  expect(errors).toEqual([])
})
