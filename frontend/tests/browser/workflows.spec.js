// Tests de navigateur : parcours complets (fiches, médias, outils, thésaurus).
import { test, expect } from '@playwright/test'

// PNG d'un pixel, pour les vignettes et l'aperçu.
const PIXEL = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
  'base64'
)
// En-têtes CORS des réponses simulées de l'API.
const CORS = {
  'Access-Control-Allow-Origin': 'http://127.0.0.1:3107',
  'Access-Control-Allow-Credentials': 'true'
}

/**
 * Simule toute l'API (session, animations, médias, outils, thésaurus) avec rotation du jeton CSRF.
 *
 * @param {Page} page - Page Playwright.
 * @param {boolean} admin - Vrai pour une session d'administrateur.
 * @returns {Promise<object>} Erreurs de page, appels et état simulé.
 */
async function fixture(page, admin = true) {
  const errors = []
  page.on('pageerror', (error) => errors.push(error.message))
  page.on('console', (message) => {
    if (message.type() === 'warning' && message.text().includes('[Vue warn]'))
      errors.push(message.text())
  })
  let logged = false
  let animation = null
  let material = null
  let comments = []
  const calls = []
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
    code: reference === 'ref.type_outil' ? 'debats' : ''
  }))
  await page.route(
    'https://api.animmalle.example.org/api/**',
    async (route) => {
      const request = route.request()
      const url = new URL(request.url())
      const path = url.pathname.replace('/api', '')
      const method = request.method()
      calls.push({
        path,
        method,
        headers: request.headers(),
        body: request.postData()
      })
      const response = (data) =>
        route.fulfill({
          json: data,
          headers: CORS
        })
      if (method === 'OPTIONS')
        return route.fulfill({
          status: 204,
          headers: {
            'Access-Control-Allow-Origin': 'http://127.0.0.1:3107',
            'Access-Control-Allow-Credentials': 'true',
            'Access-Control-Allow-Headers': 'Content-Type,X-CSRF-Token',
            'Access-Control-Allow-Methods': 'GET,POST,PUT,DELETE'
          }
        })
      if (path === '/auth/login') {
        logged = true
        return response({
          user: { name: 'Alice', groups: [] },
          is_admin: admin,
          can_edit_thesaurus: admin,
          csrf_token: 'rotated-token'
        })
      }
      if (path === '/auth/oidc/config')
        return response({ enabled: false, provider: 'OpenID', only: false })
      if (path === '/auth/session')
        return response({
          user: logged ? { name: 'Alice' } : null,
          is_admin: admin,
          can_edit_thesaurus: admin,
          csrf_token: 'initial-token'
        })
      if (path === '/thesaurus') return response({ items: tags })
      if (/^\/thesaurus\/\d+(\/pictogram)?$/.test(path) && method === 'DELETE')
        return response({})
      if (path === '/media/1/thumbnail' || path === '/media/1/preview')
        return route.fulfill({
          body: PIXEL,
          contentType: 'image/png',
          headers: CORS
        })
      if (path === '/animations/7/neighbors')
        return response({
          found: true,
          previous: null,
          next: { id: 'suite', titre: 'La suite' }
        })
      if (path === '/animations/7/comments/1' && method === 'DELETE') {
        comments = []
        return response({})
      }
      if (path === '/authors' || path === '/users')
        return response({ items: ['Alice'] })
      if (path === '/animations' && method === 'POST') {
        animation = {
          ...request.postDataJSON(),
          id: 7,
          auteurs: 'Alice',
          date_modif: '2026-11-05'
        }
        return response(animation)
      }
      if (path === '/animations')
        return response({
          items: animation ? [animation] : [],
          total: animation ? 1 : 0
        })
      if (path === '/animations/7/comments' && method === 'POST') {
        comments.push({ ...request.postDataJSON(), id: 1, auteur: 'Alice' })
        return response(comments.at(-1))
      }
      if (path === '/animations/7/comments')
        return response({ items: comments })
      if (path === '/animations/7' && method === 'PUT') {
        animation = { ...animation, ...request.postDataJSON() }
        return response(animation)
      }
      if (path === '/animations/7') return response(animation)
      if (path === '/media' && method === 'POST') {
        material = {
          id: 1,
          nom: 'Média test',
          description: 'Une image',
          fk_type_mat_id: 5,
          thematiques: [],
          has_file: true
        }
        return response(material)
      }
      if (path === '/media')
        return response({
          items: material ? [material] : [],
          total: material ? 1 : 0
        })
      if (path === '/media/1/file')
        return route.fulfill({
          body: 'test media',
          contentType: 'application/octet-stream',
          headers: {
            'Content-Disposition': 'attachment; filename="test.txt"',
            'Access-Control-Expose-Headers': 'Content-Disposition'
          }
        })
      if (path === '/media/1') return response(material)
      if (path === '/pages/debats')
        return response({
          contenu: '## Débats',
          html: '<h2>Débats</h2>',
          documents: []
        })
      return route.fulfill({
        status: 404,
        json: { error: { message: 'Ressource introuvable.' } }
      })
    }
  )
  await page.goto('/')
  expect(await page.content()).not.toContain('centralConfigPath')
  expect(await page.content()).not.toContain('postgresql')
  await page
    .getByLabel('Identifiant ou adresse mail', { exact: true })
    .fill('alice')
  await page.getByLabel('Mot de passe', { exact: true }).fill('secret')
  await page.getByRole('button', { name: 'Se connecter', exact: true }).click()
  await expect(page.getByRole('navigation')).toBeVisible()
  return { errors, calls }
}

test('Connexion, création ordonnée, modification et commentaire avec rotation CSRF', async ({
  page
}) => {
  const { errors, calls } = await fixture(page)
  await page.getByRole('link', { name: 'Créer une animation' }).click()
  await page.getByLabel('Titre *', { exact: true }).fill('Découvrir la forêt')
  await page
    .getByRole('button', { name: 'Ajouter une séquence', exact: true })
    .click()
  await page
    .getByLabel('Titre de la séquence *', { exact: true })
    .fill('Écouter')
  for (const [label, value] of [
    ['Partie *', '1'],
    ['Approche *', '2'],
    ['Modalité *', '3']
  ])
    await page.getByLabel(label, { exact: true }).selectOption(value)
  await page.getByLabel('Durée (minutes) *', { exact: true }).fill('10')
  await page
    .getByRole('button', { name: 'Enregistrer le brouillon', exact: true })
    .click()
  await expect(
    page.getByRole('heading', { name: 'Découvrir la forêt', exact: true })
  ).toBeVisible()
  await expect(
    page.getByRole('heading', { name: 'Écouter', level: 3 })
  ).toBeVisible()
  const creation = calls.find(
    (call) => call.path === '/animations' && call.method === 'POST'
  )
  expect(creation.headers['x-csrf-token']).toBe('rotated-token')
  expect(
    calls.find((call) => call.path === '/auth/login').headers['x-csrf-token']
  ).toBe('initial-token')
  await page.getByRole('button', { name: 'Modifier', exact: true }).click()
  await page.getByLabel('Titre *', { exact: true }).fill('La forêt vivante')
  await page
    .getByRole('button', { name: 'Enregistrer le brouillon', exact: true })
    .click()
  await expect(
    page.getByRole('heading', { name: 'La forêt vivante', exact: true })
  ).toBeVisible()
  await expect(
    page.getByRole('link', { name: 'Animation suivante : La suite' })
  ).toBeVisible()
  await page.getByRole('heading', { name: 'Commentaires (0)' }).click()
  await page.getByLabel('Votre commentaire').fill('À tester au printemps')
  await page.getByRole('button', { name: 'Publier', exact: true }).click()
  await expect(
    page.getByText('À tester au printemps', { exact: true })
  ).toBeVisible()
  await page.screenshot({ path: 'test-results/animation.png', fullPage: true })

  // Suppression d'un commentaire : annulation puis validation.
  const dialog = page.locator('dialog.confirm-dialog')
  // Appels de suppression reçus.
  const deletions = () => calls.filter((call) => call.method === 'DELETE')
  const removeComment = page.getByRole('button', {
    name: 'Supprimer le commentaire'
  })
  await removeComment.click()
  await expect(dialog).toContainText('Supprimer ce commentaire ?')
  await dialog.getByRole('button', { name: 'Annuler' }).click()
  await expect(dialog).toBeHidden()
  expect(deletions()).toHaveLength(0)
  await removeComment.click()
  await dialog.getByRole('button', { name: 'Valider' }).click()
  await expect(
    page.getByText('À tester au printemps', { exact: true })
  ).toHaveCount(0)
  expect(deletions().map((call) => call.path)).toEqual([
    '/animations/7/comments/1'
  ])

  // Retrait d'une séquence en édition.
  await page.getByRole('button', { name: 'Modifier', exact: true }).click()
  const title = page.getByLabel('Titre de la séquence *', { exact: true })
  const removeSequence = page.getByRole('button', {
    name: 'Retirer la séquence'
  })
  await removeSequence.click()
  await expect(dialog).toContainText('Retirer cette séquence')
  await page.keyboard.press('Escape')
  await expect(title).toHaveCount(1)
  await removeSequence.click()
  await dialog.getByRole('button', { name: 'Valider' }).click()
  await expect(title).toHaveCount(0)

  // Quitter pendant l'édition reste confirmé par le navigateur ; « Annuler » rétablit la fiche.
  const messages = []
  page.once('dialog', (native) => {
    messages.push(native.message())
    native.dismiss()
  })
  await page.getByRole('link', { name: '← Pédathèque' }).click()
  await expect
    .poll(() => messages)
    .toEqual(['Quitter sans enregistrer les modifications ?'])
  await page.getByRole('button', { name: 'Annuler', exact: true }).click()
  await expect(
    page.getByRole('heading', { name: 'Écouter', level: 3 })
  ).toBeVisible()
  expect(errors).toEqual([])
})

test('Médiathèque, formulaire multipart, aperçu, vignette, téléchargement et page outil', async ({
  page
}) => {
  const { errors, calls } = await fixture(page)
  await page.getByRole('link', { name: 'Médiathèque', exact: true }).click()
  await page.getByRole('link', { name: 'Importer une ressource' }).click()
  await page.getByLabel('Nom *', { exact: true }).fill('Média test')
  await page.getByLabel('Type *', { exact: true }).selectOption('5')
  await page.getByLabel('Pièce jointe', { exact: true }).setInputFiles({
    name: 'test.txt',
    mimeType: 'text/plain',
    buffer: Buffer.from('test')
  })
  await page.getByRole('button', { name: 'Enregistrer', exact: true }).click()
  await expect(
    page.getByRole('heading', { name: 'Média test', exact: true })
  ).toBeVisible()
  expect(
    calls.find((call) => call.path === '/media' && call.method === 'POST')
      .headers['content-type']
  ).toContain('multipart/form-data')
  await expect(
    page.getByRole('button', { name: 'Supprimer', exact: true })
  ).toHaveAttribute(
    'data-tooltip',
    'Supprime définitivement le média après confirmation'
  )
  const preview = page.getByRole('dialog', {
    name: 'Aperçu de la pièce jointe'
  })
  const openPreview = page.getByRole('button', {
    name: 'Aperçu de la pièce jointe',
    exact: true
  })
  // Deux ouvertures : l'URL locale libérée à la fermeture est recréée.
  for (let i = 0; i < 2; i++) {
    await openPreview.click()
    const image = preview.getByAltText('Pièce jointe de la ressource')
    await expect(image).toHaveAttribute('src', /^blob:/)
    await expect.poll(() => image.evaluate((node) => node.naturalWidth)).toBe(1)
    if (i === 0) await preview.getByRole('button', { name: 'Fermer' }).click()
  }
  const download = page.waitForEvent('download')
  await preview
    .getByRole('button', { name: 'Télécharger le média', exact: true })
    .click()
  expect((await download).suggestedFilename()).toBe('test.txt')
  await preview.getByRole('button', { name: 'Fermer' }).click()
  await page.getByRole('link', { name: 'Médiathèque', exact: true }).click()
  const thumbnail = page.locator('.sequence-images img')
  await expect(thumbnail).toHaveAttribute('src', /^blob:/)
  await expect
    .poll(() => thumbnail.evaluate((node) => node.naturalWidth))
    .toBe(1)
  await page
    .getByRole('link', { name: 'Outils facilitateurs', exact: true })
    .click()
  await expect(
    page.getByRole('heading', { name: 'Outils facilitateurs', level: 1 })
  ).toBeVisible()
  // Aucun lien de l'interface ne mène à cette page : ouverture par son adresse.
  await page.goto('/pages/debats')
  await expect(page.locator('.page-html h2')).toHaveText('Débats')
  expect(errors).toEqual([])
})

test('Confirmations du thésaurus et du pictogramme', async ({ page }) => {
  const { errors, calls } = await fixture(page)
  // Le thésaurus simulé n'a pas de catégories : on en fournit une avec une entrée.
  await page.route('**/api/thesaurus', (route) =>
    route.fulfill({
      headers: CORS,
      json: {
        items: [
          { id: 20, reference: '', code: 'ref.thematiques', label: 'Thèmes' },
          { id: 21, reference: 'ref.thematiques', code: '', label: 'Faune' }
        ]
      }
    })
  )
  await page.getByRole('link', { name: 'Administration', exact: true }).click()
  const dialog = page.locator('dialog.confirm-dialog')
  // Appels de suppression reçus.
  const deletions = () =>
    calls.filter((call) => call.method === 'DELETE').map((call) => call.path)

  const removeTerm = page.getByRole('button', {
    name: 'Supprimer Faune',
    exact: true
  })
  await removeTerm.click()
  await expect(dialog).toContainText('Supprimer « Faune » ?')
  await dialog.getByRole('button', { name: 'Annuler' }).click()
  expect(deletions()).toEqual([])
  await removeTerm.click()
  await dialog.getByRole('button', { name: 'Valider' }).click()
  await expect.poll(deletions).toEqual(['/thesaurus/21'])

  // La confirmation s'ouvre par-dessus la fenêtre du pictogramme.
  await page.getByRole('button', { name: 'Pictogramme de Faune' }).click()
  const picto = page.locator('dialog.picto-dialog')
  await picto.getByRole('button', { name: 'Retirer le pictogramme' }).click()
  await expect(dialog).toContainText('Supprimer le pictogramme de « Faune » ?')
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()
  await expect(picto).toBeVisible()
  await picto.getByRole('button', { name: 'Retirer le pictogramme' }).click()
  await dialog.getByRole('button', { name: 'Valider' }).click()
  await expect(picto).toBeHidden()
  expect(deletions()).toEqual(['/thesaurus/21', '/thesaurus/21/pictogram'])
  expect(errors).toEqual([])
})

test('Droits visibles, erreur de validation et disposition mobile', async ({
  page
}) => {
  const { errors } = await fixture(page, false)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.screenshot({
    path: 'test-results/accueil-mobile.png',
    fullPage: true
  })
  await expect(
    page.getByRole('link', { name: 'Administration', exact: true })
  ).toHaveCount(0)
  const link = page.getByRole('link', { name: 'Pédathèque', exact: true })
  await expect(link).toBeHidden()
  await expect(
    page.getByRole('searchbox', { name: /Recherche générale/ })
  ).toBeVisible()
  await page.getByRole('button', { name: 'Menu principal' }).click()
  await link.click()
  await expect(link).toBeHidden()
  await expect(
    page.getByText('Aucune ressource pour ces critères.')
  ).toBeVisible()
  const status = page.getByRole('group', { name: 'Statut' })
  await expect(status).toBeHidden()
  await page.getByRole('button', { name: 'Filtres', exact: true }).click()
  await expect(status).toBeVisible()
  await page.screenshot({ path: 'test-results/pedatheque-mobile.png' })
  await page
    .getByRole('link', { name: 'Créer une animation', exact: true })
    .click()
  await page.getByLabel('Titre *', { exact: true }).fill('Brouillon')
  await page.route('**/api/animations', (route) =>
    route.fulfill({
      status: 422,
      json: {
        error: {
          message: 'Validation impossible',
          fields: { titre: ['Déjà utilisé'] }
        }
      }
    })
  )
  await page
    .getByRole('button', { name: 'Enregistrer le brouillon', exact: true })
    .click()
  await expect(page.getByRole('alert')).toContainText('Validation impossible')
  await expect(page.getByLabel('Titre *', { exact: true })).toHaveValue(
    'Brouillon'
  )
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth
    )
  ).toBe(true)
  expect(errors).toEqual([])
})

test('Outil facilitateur : consultation, flèches, modification et suppression', async ({
  page
}) => {
  const { errors } = await fixture(page)
  // Crée un outil de test.
  const outil = (id, nom) => ({
    id,
    nom,
    description: 'Consigne du jeu',
    variante: '',
    materiel: '',
    fk_type_outil_id: 6,
    difficulte_id: 7,
    // Valeur historique sans fichier : elle doit être effacée à l'enregistrement.
    fk_type_mat_outil_id: 5,
    has_file: false,
    date_modif: '2026-11-05'
  })
  const outils = { 3: outil(3, 'Jeu de rôle'), 4: outil(4, 'Débat mouvant') }
  const writes = []
  await page.route(/\/api\/outils(\/|\?|$)/, async (route) => {
    const request = route.request()
    const method = request.method()
    // La requête préalable CORS reste traitée par l'API simulée commune.
    if (method === 'OPTIONS') return route.fallback()
    const path = new URL(request.url()).pathname.replace('/api', '')
    const response = (data) => route.fulfill({ json: data, headers: CORS })
    if (path === '/outils') {
      const items = Object.values(outils)
      return response({ items, total: items.length })
    }
    const [, , id, action] = path.split('/')
    if (action === 'neighbors')
      return response({
        found: true,
        previous: id === '4' ? { id: 3, nom: outils[3]?.nom } : null,
        next: id === '3' ? { id: 4, nom: outils[4].nom } : null
      })
    if (method === 'GET') return response(outils[id])
    writes.push({ method, path, body: request.postDataJSON() })
    if (method === 'DELETE') {
      delete outils[id]
      return response({})
    }
    outils[id] = { ...outils[id], ...request.postDataJSON() }
    return response(outils[id])
  })
  // Titre de niveau 1 de ce nom.
  const heading = (name) => page.getByRole('heading', { name, level: 1 })
  // Bouton de ce nom exact.
  const button = (name) => page.getByRole('button', { name, exact: true })

  await page
    .getByRole('link', { name: 'Outils facilitateurs', exact: true })
    .click()
  await page.getByRole('link', { name: 'Jeu de rôle', exact: true }).click()
  await expect(heading('Jeu de rôle')).toBeVisible()
  await expect(page.getByText('Consigne du jeu')).toBeVisible()
  await page
    .getByRole('link', { name: 'Outil suivant : Débat mouvant' })
    .click()
  await expect(heading('Débat mouvant')).toBeVisible()
  await page
    .getByRole('link', { name: 'Outil précédent : Jeu de rôle' })
    .click()
  await expect(heading('Jeu de rôle')).toBeVisible()

  // « Annuler » rétablit la fiche sans rien envoyer ; les flèches sont masquées en édition.
  const name = page.getByLabel('Nom de l’outil (obligatoire)')
  await button('Modifier').click()
  await expect(page.locator('.fiche-nav')).toHaveCount(0)
  await name.fill('Saisie abandonnée')
  await button('Annuler').click()
  await expect(heading('Jeu de rôle')).toBeVisible()
  expect(writes).toEqual([])

  await button('Modifier').click()
  await name.fill('Jeu de piste')
  await button('Enregistrer').click()
  await expect(heading('Jeu de piste')).toBeVisible()
  expect(writes).toEqual([
    {
      method: 'PUT',
      path: '/outils/3',
      body: {
        nom: 'Jeu de piste',
        fk_type_outil_id: 6,
        description: 'Consigne du jeu',
        variante: '',
        difficulte_id: 7,
        materiel: '',
        fk_type_mat_outil_id: null
      }
    }
  ])

  const dialog = page.locator('dialog.confirm-dialog')
  await expect(button('Supprimer')).toHaveAttribute(
    'data-tooltip',
    "Supprime définitivement l'outil après confirmation"
  )
  await button('Supprimer').click()
  await expect(dialog).toContainText(
    'Supprimer cet outil et détacher ses associations ?'
  )
  await dialog.getByRole('button', { name: 'Annuler' }).click()
  await expect(dialog).toBeHidden()
  expect(writes).toHaveLength(1)
  await button('Supprimer').click()
  await dialog.getByRole('button', { name: 'Valider' }).click()
  await expect(page).toHaveURL(/\/outils$/)
  expect(writes[1]).toMatchObject({ method: 'DELETE', path: '/outils/3' })
  expect(errors).toEqual([])
})
