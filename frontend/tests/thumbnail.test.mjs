// Tests unitaires de `lib/thumbnail.mjs : chargement des vignettes.
import test from 'node:test'
import assert from 'node:assert/strict'
import { fetchThumbnail } from '../lib/thumbnail.mjs'

test('la vignette est demandée en blob et doit être une image', async () => {
  const calls = []
  // Faux appel d'API renvoyant un blob du type donné.
  const api = (type) => async (path, options) => {
    calls.push([path, options])
    return { type }
  }
  assert.deepEqual(await fetchThumbnail(api('image/png'), '/outils', 3), {
    type: 'image/png'
  })
  assert.deepEqual(calls, [['/outils/3/thumbnail', { responseType: 'blob' }]])
  await assert.rejects(
    fetchThumbnail(api('text/html'), '/media', 3),
    /Format de fichier incompatible/
  )
})
