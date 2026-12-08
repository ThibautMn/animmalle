import { fileExtension, fileKind } from './files.mjs'

// Extension du média TaxHub d'après son URL ; 'file' si l'URL est invalide ou n'est pas en http(s).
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

// Famille d'un média TaxHub ('image', 'video', 'audio', 'pdf', 'file'…), jamais d'exception.
export const mediaKind = (media) => fileKind(mediaExtension(media))

// Types réellement renvoyés par l'API qu'on accepte d'afficher (ni SVG ni HTML).
export const PREVIEW_TYPE =
  /^(image\/(png|jpeg|gif|webp)|audio\/|video\/|application\/pdf)/

export const isPreviewType = (type) => PREVIEW_TYPE.test(String(type || ''))
