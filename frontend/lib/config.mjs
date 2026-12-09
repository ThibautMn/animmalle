import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { parse } from 'yaml'

// Chemin du fichier de configuration central, partagé avec le backend.
export const configPath = fileURLToPath(
  new URL('../../installation/config_principal.yaml', import.meta.url)
)
/**
 * Lit dans la configuration YAML centrale les seuls réglages destinés au navigateur (aucun secret).
 *
 * @param {string} path - Chemin du fichier YAML (celui de la configuration centrale par défaut).
 * @returns {{ apiBase: string }} L'adresse de base de l'API ; une erreur est levée si le fichier est illisible ou si `public.api_url` n'est pas une origine HTTP(S).
 */
export function publicSettings(path = configPath) {
  let data
  try {
    data = parse(readFileSync(path, 'utf8'))
  } catch {
    throw new Error('Configuration YAML centrale illisible')
  }
  const value = data?.public?.api_url
  let url
  try {
    url = new URL(value)
  } catch {
    throw new Error('public.api_url doit être une origine HTTP(S)')
  }
  if (
    !['http:', 'https:'].includes(url.protocol) ||
    url.username ||
    url.password ||
    url.pathname !== '/' ||
    url.search ||
    url.hash
  )
    throw new Error('public.api_url doit être une origine HTTP(S)')
  return { apiBase: `${url.origin}/api` }
}
