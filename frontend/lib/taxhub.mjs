import { fileExtension, fileKind } from './files.mjs'

/**
 * Détermine l'extension du média TaxHub d'après son URL.
 *
 * @param {{ url: string } | undefined} media - Média renvoyé par TaxHub.
 * @returns {string} L'extension, ou 'file' si l'URL est invalide ou n'est pas en http(s).
 */
export function mediaExtension(media) {
  try {
    const url = new URL(media?.url)
    if (!['http:', 'https:'].includes(url.protocol)) return 'file'
    const extension = fileExtension(url.pathname)
    return /^[a-z0-9]{1,5}$/.test(extension) && url.pathname.includes('.')
      ? extension
      : 'file'
  } catch {
    return 'file'
  }
}

/**
 * Détermine la famille d'un média TaxHub, sans jamais lever d'exception.
 *
 * @param {{ url: string } | undefined} media - Média renvoyé par TaxHub.
 * @returns {string} 'image', 'video', 'audio', 'pdf', 'file'…
 */
export const mediaKind = (media) => fileKind(mediaExtension(media))

// Types réellement renvoyés par l'API qu'on accepte d'afficher (ni SVG ni HTML).
export const PREVIEW_TYPE =
  /^(image\/(png|jpeg|gif|webp)|audio\/|video\/|application\/pdf)/

/**
 * Indique si un type MIME peut être prévisualisé.
 *
 * @param {string} type - Type MIME de la réponse.
 * @returns {boolean} Vrai si l'aperçu est autorisé.
 */
export const isPreviewType = (type) => PREVIEW_TYPE.test(String(type || ''))
