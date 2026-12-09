<script setup>
/**
 * Carte d'un outil dans la liste des outils, avec les termes recherchés surlignés ; sert aussi de ligne de sélection dans la fenêtre de choix.
 *
 * @prop {object} item - Outil affiché.
 * @prop {string[]} terms - Termes recherchés, surlignés dans la carte.
 * @prop {boolean} picker - Mode sélection : pas de lien vers la fiche ni d'actions d'administration.
 * @prop {boolean} selected - Outil déjà retenu : le bouton d'ajout est désactivé.
 * @emits pick - Ajouter l'outil à l'animation.
 * @emits remove - Retirer l'outil.
 */
import { apiPath } from '~~/lib/paths.mjs'
import { useSessionStore } from '~/stores/session'
import { resourcePath } from '~~/lib/paths.mjs'
import { toPlainText } from '~~/lib/richtext.mjs'
const props = defineProps({
  item: { type: Object, required: true },
  // Termes recherchés, surlignés dans la carte.
  terms: { type: Array, required: true },
  // Mode sélection : pas de lien vers la fiche ni d'actions d'administration.
  picker: Boolean,
  // Outil déjà retenu : le bouton d'ajout est désactivé.
  selected: Boolean
})
defineEmits(['pick', 'remove'])
const session = useSessionStore()
const catalog = useCatalog()
// Composant de lien résolu dynamiquement (lien ou simple bloc selon le mode).
const NuxtLink = resolveComponent('NuxtLink')
</script>
<template>
  <article class="card tool-card">
    <header class="tool-head">
      <h2>
        <component
          :is="picker ? 'span' : NuxtLink"
          v-bind="picker ? {} : { to: resourcePath('outil', item.id) }"
          ><HighlightedText :text="item.titre || item.nom" :terms="terms" plain
        /></component>
      </h2>
      <span class="tool-badges">
        <span
          v-if="catalog.label(item.fk_type_outil_id)"
          class="badge duration-badge"
          title="Catégorie de l'outil"
          >{{ catalog.label(item.fk_type_outil_id) }}</span
        >
        <span
          v-if="catalog.label(item.difficulte_id)"
          class="badge duration-badge"
          title="Difficulté"
          >{{ catalog.label(item.difficulte_id) }}</span
        >
      </span>
    </header>
    <p class="tool-desc prose">
      <template v-if="toPlainText(item.description)"
        ><HighlightedText
          :text="item.description"
          :terms="terms"
          plain /></template
      ><template v-else>Pas de description</template>
    </p>
    <p v-if="toPlainText(item.materiel)" class="tool-line">
      <strong>Matériel :</strong>
      <HighlightedText :text="item.materiel" :terms="terms" plain />
    </p>
    <p v-if="toPlainText(item.variante)" class="tool-line">
      <strong>Variante :</strong>
      <HighlightedText :text="item.variante" :terms="terms" plain />
    </p>
    <footer class="tool-foot">
      <small class="muted">Modifiée le {{ item.date_modif || '—' }}</small>
      <div v-if="picker" class="actions resource-actions">
        <PButton
          type="button"
          :label="
            selected ? 'Déjà dans l\'animation' : 'Ajouter dans les séquences'
          "
          :disabled="selected"
          @click="$emit('pick', item)"
        />
      </div>
      <div v-else class="actions resource-actions">
        <DownloadButton
          data-tooltip="Exporte l'outil et ses fichiers dans une archive ZIP"
          :path="apiPath('outils', item.id, 'download')"
          :filename="`${item.nom}.zip`"
          label="Exporter en ZIP"
          icon="pi-box"
        />
        <NuxtLink
          v-if="session.is_admin || item.can_edit"
          class="button icon-button"
          :to="resourcePath('outil', item.id, { edit: true })"
          data-tooltip="Ouvre la fiche en mode modification"
          aria-label="Modifier la ressource"
          ><ActionIcon name="edit"
        /></NuxtLink>
        <PButton
          v-if="session.is_admin"
          class="danger icon-button"
          data-tooltip="Supprime définitivement l'outil après confirmation"
          aria-label="Supprimer la ressource"
          @click="$emit('remove', item)"
          ><ActionIcon name="delete"
        /></PButton>
      </div>
    </footer>
  </article>
</template>
