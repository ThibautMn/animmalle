// Vérification après `npm run build` : rien de sensible ni d'inutile dans .output/public.
// Lancement : npm run test:postbuild (échec = code de sortie non nul).
import { readdirSync, readFileSync, existsSync, statSync } from 'node:fs'
import { join, dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { parse } from 'yaml'

// Dossier du frontend.
const racine = resolve(dirname(fileURLToPath(import.meta.url)), '..')
// Dossier public du build, seul exposé par le serveur.
const publicDir = join(racine, '.output', 'public')
// Problèmes trouvés ; le script échoue s'il y en a.
const problemes = []

if (!existsSync(publicDir)) {
  console.error('.output/public absent : lancer npm run build avant.')
  process.exit(1)
}

/**
 * Liste récursivement les fichiers d'un dossier.
 *
 * @param {string} dossier - Chemin du dossier.
 * @returns {string[]} Chemins complets des fichiers.
 */
function fichiers(dossier) {
  return readdirSync(dossier).flatMap((nom) => {
    const chemin = join(dossier, nom)
    return statSync(chemin).isDirectory() ? fichiers(chemin) : [chemin]
  })
}

// Motifs de fichiers qui ne doivent jamais être publiés : [motif, nature].
const interdits = [
  [/\.map$/i, 'sourcemap'],
  [/\.ya?ml$/i, 'fichier YAML'],
  [/(^|\/)\.env/i, 'fichier .env'],
  [/config_principal/i, 'configuration principale'],
  [/\.(test|spec)\.[cm]?[jt]s$/i, 'fichier de test'],
  [/(^|\/)(tests?|node_modules|\.git)\//i, 'dossier de développement'],
]

/**
 * Collecte les valeurs sensibles d'une configuration (clés dont le nom évoque un secret).
 *
 * @param {object} objet - Configuration lue.
 * @param {Set<string>} trouves - Ensemble complété.
 * @returns {Set<string>} Les valeurs sensibles trouvées.
 */
function secrets(objet, trouves = new Set()) {
  for (const [cle, valeur] of Object.entries(objet ?? {})) {
    if (valeur && typeof valeur === 'object') secrets(valeur, trouves)
    else if (typeof valeur === 'string' && valeur.length >= 6 && /secret|password|passwd|private|token|api_?key/i.test(cle)) {
      trouves.add(valeur)
    }
  }
  return trouves
}
// Fichiers de configuration dont les secrets sont recherchés.
const sources = [
  join(racine, '..', 'installation', 'config_principal.example.yaml'),
  join(racine, '..', 'installation', 'config_principal.yaml'),
]
// Ensemble des valeurs secrètes à ne trouver dans aucun fichier public.
const valeursSecretes = new Set()
for (const source of sources) {
  if (existsSync(source)) secrets(parse(readFileSync(source, 'utf8')), valeursSecretes)
}

// Contrôle chaque fichier public : nom interdit, puis valeur secrète dans le contenu.
for (const chemin of fichiers(publicDir)) {
  const relatif = chemin.slice(publicDir.length + 1)
  for (const [motif, nature] of interdits) {
    if (motif.test(relatif)) problemes.push(`${nature} publié : ${relatif}`)
  }
  if (/\.(js|mjs|css|html|json|txt|svg)$/i.test(relatif)) {
    const contenu = readFileSync(chemin, 'utf8')
    for (const valeur of valeursSecretes) {
      if (contenu.includes(valeur)) problemes.push(`valeur secrète de configuration trouvée dans ${relatif}`)
    }
  }
}

if (problemes.length) {
  console.error(problemes.join('\n'))
  process.exit(1)
}
console.log(`Build public sain (${fichiers(publicDir).length} fichiers, ${valeursSecretes.size} valeurs secrètes recherchées).`)
