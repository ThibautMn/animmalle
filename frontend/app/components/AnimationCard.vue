<script setup>
/**
 * Carte d'une animation dans la liste de la pédathèque, avec les termes recherchés surlignés.
 *
 * @prop {object} item - Animation affichée.
 * @prop {string[]} terms - Termes recherchés, surlignés dans la carte.
 */
import { formatMinutes } from '~~/lib/forms.mjs'
import { resourcePath } from '~~/lib/paths.mjs'
import { toPlainText } from '~~/lib/richtext.mjs'
import { highlightParts } from '~~/lib/search.mjs'
import { statusLabel } from '~~/lib/status.mjs'
const props = defineProps({
  item: { type: Object, required: true },
  // Termes recherchés, surlignés dans la carte.
  terms: { type: Array, required: true }
})
const catalog = useCatalog()
/**
 * Indique si un champ facultatif (objectifs) contient un terme recherché : il n'est alors affiché qu'à cette condition.
 *
 * @param {string} raw - Contenu du champ.
 * @returns {boolean} Vrai si un terme y figure.
 */
const hasHit = (raw) =>
  highlightParts(toPlainText(raw), props.terms).some((part) => part.hit)
</script>
<template>
  <article class="card">
    <span class="badge" :class="`statut-${item.statut}`">{{
      statusLabel(item.statut)
    }}</span>
    <div class="card-title-row">
      <h2>
        <NuxtLink :to="resourcePath('animation', item.id)"
          ><HighlightedText :text="item.titre" :terms="terms" plain
        /></NuxtLink>
      </h2>
      <span class="duration-badges">
        <span
          v-if="catalog.label(item.fk_duree_id)"
          class="badge duration-badge"
          title="Durée totale"
          >{{ catalog.label(item.fk_duree_id) }}</span
        >
        <span
          v-if="formatMinutes(item.duree_minutes)"
          class="badge duration-badge"
          title="Durée cumulée des séquences"
          >{{ formatMinutes(item.duree_minutes) }}</span
        >
      </span>
    </div>
    <p class="pictos">
      <PictoIcon v-for="tag in item.tags" :id="tag" :key="tag" />
    </p>
    <p class="prose">
      <template v-if="item.description"
        ><HighlightedText
          :text="item.description"
          :terms="terms"
          plain /></template
      ><template v-else>Non renseignée</template>
    </p>
    <p v-if="hasHit(item.objectifs)" class="prose">
      <strong>Objectifs : </strong
      ><HighlightedText :text="item.objectifs" :terms="terms" plain />
    </p>
    <p class="muted">{{ item.auteurs }}</p>
    <small v-if="item.pertinence?.requested"
      >{{ item.pertinence?.matched }}/{{
        item.pertinence?.requested
      }}
      mots-clés</small
    >
  </article>
</template>
