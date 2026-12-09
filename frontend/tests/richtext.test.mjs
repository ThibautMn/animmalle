// Tests unitaires de `lib/richtext.mjs : nettoyage et conversion du texte riche.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { JSDOM } from 'jsdom'
import {
  toRichHtml,
  toPlainText,
  createRichSanitizer
} from '../lib/richtext.mjs'

test('texte brut converti en HTML échappé', () => {
  assert.equal(toRichHtml('a <x>\nc\n\nd'), '<p>a &lt;x&gt;<br>c</p><p>d</p>')
  assert.equal(toRichHtml(''), '')
})
test('HTML conservé et converti en texte brut', () => {
  assert.equal(toRichHtml('<p>x</p>'), '<p>x</p>')
  assert.equal(toPlainText('<p>a &amp; b</p><p>c</p>'), 'a & b\nc')
})

const { window } = new JSDOM('<!doctype html><html><body></body></html>')
// toRichHtml utilise la fenêtre globale, comme dans le navigateur
globalThis.window = window
const rich = createRichSanitizer(window)
const page = createRichSanitizer(window, 'page')

test('HTML dangereux neutralisé', () => {
  const attacks = [
    '<p>a</p><img src=x onerror="window.__xss=1">',
    '<svg onload="alert(1)"></svg><p>a</p>',
    '<a href="javascript:alert(1)">x</a>',
    '<a href=" jav&#x09;ascript:alert(1)">x</a>',
    '<a href="data:text/html,<script>1</script>">x</a>',
    '<iframe src="//evil"></iframe><p>a</p>',
    '<style>body{display:none}</style><p>a</p>',
    '<form action="//evil"><input name="x"></form><p>a</p>',
    '<script>alert(1)</script><p>a</p>',
    '<p onclick="alert(1)" id="session" name="x">a</p>',
    '<math><mi><style><img src=x onerror=alert(1)></style></mi></math><p>a</p>'
  ]
  for (const attack of attacks) {
    const out = rich(attack)
    assert.doesNotMatch(
      out,
      /onerror|onload|onclick|javascript|<script|<iframe|<style|<form|<input|<svg|<math|<img|data:|id=|name=/i,
      attack
    )
  }
})
test('liens : rel forcé, schémas limités', () => {
  assert.equal(
    rich('<a href="https://x.fr" target="_blank">x</a>'),
    '<a href="https://x.fr" rel="noopener noreferrer">x</a>'
  )
  assert.match(rich('<a href="mailto:a@b.fr">x</a>'), /href="mailto:a@b.fr"/)
  assert.doesNotMatch(rich('<a href="ftp://x">x</a>'), /href/)
})
test('styles réduits aux propriétés autorisées', () => {
  assert.equal(
    rich('<p style="position:fixed;top:0;color:red">a</p>'),
    '<p style="color: red">a</p>'
  )
  assert.equal(rich('<p style="position:fixed">a</p>'), '<p>a</p>')
  assert.equal(
    rich('<span style="color:red;background:url(//evil/x)">a</span>'),
    '<span style="color: red">a</span>'
  )
  assert.equal(rich('<p style="width:expression(alert(1))">a</p>'), '<p>a</p>')
})
test('classes d’icônes limitées à PrimeIcons', () => {
  assert.equal(rich('<i class="pi pi-star"></i>'), '<i class="pi pi-star"></i>')
  assert.equal(rich('<i class="pi pi-x evil"></i>'), '<i></i>')
  assert.equal(rich('<p class="pi pi-x">a</p>'), '<p>a</p>')
})
test('contenu légitime de l’éditeur inchangé', () => {
  const table =
    '<table style="width: 100%"><colgroup><col style="width: 50px"></colgroup><tbody><tr><th colspan="2" data-colwidth="50">a</th></tr><tr><td rowspan="2">b</td></tr></tbody></table>'
  assert.equal(rich(table), table)
  const text =
    '<h2 style="text-align: center">t</h2><p style="font-size: 18px"><strong>a</strong> <em>b</em> <u>c</u> <s>d</s><br></p><ul><li>x</li></ul><blockquote>q</blockquote><hr>'
  assert.equal(rich(text), text)
})
test('profil page : images et code conservés, scripts retirés', () => {
  assert.equal(
    page('<p><img src="/uploads/a.png" alt="a"></p><pre><code>x</code></pre>'),
    '<p><img src="/uploads/a.png" alt="a"></p><pre><code>x</code></pre>'
  )
  const out = page(
    '<img src="javascript:alert(1)" onerror="x"><p style="color:red" class="c">a</p>'
  )
  assert.doesNotMatch(out, /javascript|onerror|style|class/)
})
test('toRichHtml nettoie le HTML et échappe les guillemets du texte brut', () => {
  assert.equal(toRichHtml('a "b" \'c\''), '<p>a &quot;b&quot; &#39;c&#39;</p>')
})
test('v-html réservé à RichText.vue', () => {
  const found = []
  // Parcourt un dossier de façon récursive pour en lister les fichiers.
  const walk = (dir) => {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const path = join(dir, entry.name)
      if (entry.isDirectory()) walk(path)
      else if (
        /\.vue$/.test(entry.name) &&
        /v-html/.test(readFileSync(path, 'utf8'))
      )
        found.push(entry.name)
    }
  }
  walk(new URL('../app', import.meta.url).pathname)
  assert.deepEqual(found, ['RichText.vue'])
})
