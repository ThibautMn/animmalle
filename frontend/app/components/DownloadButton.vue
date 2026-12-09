<script setup>
/**
 * Bouton de téléchargement d'un fichier de l'API (icône, avec ou sans libellé).
 *
 * @prop {string} path - Chemin d'API du fichier.
 * @prop {string} icon - Nom du pictogramme.
 * @prop {boolean} showLabel - Affiche le libellé à côté de l'icône.
 * @prop {string} filename - Nom imposé du fichier (sinon celui du serveur).
 * @prop {string} label - Libellé et info-bulle (« Télécharger » par défaut).
 */
import { downloadFilename } from '~~/lib/forms.mjs'
const props = defineProps({
  path: String,
  icon: String,
  showLabel: Boolean,
  filename: String,
  label: { type: String, default: 'Télécharger' }
})
// Attributs transmis au bouton (classes, etc.).
const attrs = useAttrs()
const api = useApi()
const { busy, error, run } = useAction()
/**
 * Télécharge le fichier dans un blob puis déclenche l'enregistrement par le navigateur.
 *
 * @returns {Promise<void>} Rien ; les erreurs vont dans `error`.
 */
async function download() {
  await run(async () => {
    let disposition = ''
    const blob = await api(props.path, {
      responseType: 'blob',
      onResponse({ response }) {
        disposition = response.headers.get('content-disposition')
      }
    })
    // Pas de useObjectUrl : l'URL doit survivre au démontage le temps du téléchargement.
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = props.filename || downloadFilename(disposition)
    document.body.appendChild(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 10000)
  })
}
</script>
<template>
  <span
    ><PButton
      type="button"
      :label="icon ? undefined : label"
      :aria-label="label"
      :title="attrs['data-tooltip'] ? undefined : label"
      :class="{ 'icon-button': icon && !showLabel }"
      :disabled="busy"
      @click="download"
      ><i
        v-if="icon && icon.startsWith('pi-')"
        :class="['pi', icon]"
        aria-hidden="true"
      /><ActionIcon v-else-if="icon" :name="icon" /><template v-if="showLabel">
        {{ label }}</template
      ></PButton
    ><span v-if="error" role="alert" class="error">{{ error }}</span></span
  >
</template>
