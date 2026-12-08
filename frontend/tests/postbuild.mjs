// Vérification après `npm run build` : rien de sensible ni d'inutile dans .output/public.
// Lancement : npm run test:postbuild (échec = code de sortie non nul).
import { readdirSync, readFileSync, existsSync, statSync } from 'node:fs'
import { join, dirname, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { parse } from 'yaml'

const racine = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const publicDir = join(racine, '.output', 'public')
const problemes = []

if (!existsSync(publicDir)) {
  console.error('.output/public absent : lancer npm run build avant.')
  process.exit(1)
}

function fichiers(dossier) {
  return readdirSync(dossier).flatMap((nom) => {
    const chemin = join(dossier, nom)
    return statSync(chemin).isDirectory() ? fichiers(chemin) : [chemin]
  })
}

const interdits = [
  [/\.map$/i, 'sourcemap'],
  [/\.ya?ml$/i, 'fichier YAML'],
  [/(^|\/)\.env/i, 'fichier .env'],
  [/config_principal/i, 'configuration principale'],
  [/\.(test|spec)\.[cm]?[jt]s$/i, 'fichier de test'],
  [/(^|\/)(tests?|node_modules|\.git)\//i, 'dossier de développement'],
]

// Valeurs secrètes de l'exemple et, si présent, du YAML réel.
function secrets(objet, trouves = new Set()) {
  for (const [cle, valeur] of Object.entries(objet ?? {})) {
    if (valeur && typeof valeur === 'object') secrets(valeur, trouves)
    else if (typeof valeur === 'string' && valeur.length >= 6 && /secret|password|passwd|private|token|api_?key/i.test(cle)) {
      trouves.add(valeur)
    }
  }
  return trouves
}
const sources = [
  join(racine, '..', 'installation', 'config_principal.example.yaml'),
  join(racine, '..', 'installation', 'config_principal.yaml'),
]
const valeursSecretes = new Set()
for (const source of sources) {
  if (existsSync(source)) secrets(parse(readFileSync(source, 'utf8')), valeursSecretes)
}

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
