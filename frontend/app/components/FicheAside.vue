<script setup>
/**
 * Colonne de gauche d'une fiche animation : repliable sur tablette, encart des informations masquable sur téléphone. La mise en page de la colonne reste dans la page.
 *
 * @prop {string} contentId - Identifiant du contenu replié (pour l'accessibilité).
 */
defineProps({ contentId: { type: String, required: true } })
// Colonne masquée ?
const asideHidden = useState('fiche-aside-hidden', () => false)
// Encart d'informations masqué ?
const summaryHidden = useState('fiche-summary-hidden', () => false)
</script>
<template>
  <aside
    class="fiche-aside"
    :class="{ collapsed: asideHidden, 'summary-hidden': summaryHidden }"
  >
    <button
      type="button"
      class="aside-toggle"
      :aria-controls="contentId"
      :aria-expanded="!asideHidden"
      :aria-label="
        asideHidden
          ? 'Afficher la colonne de gauche'
          : 'Masquer la colonne de gauche'
      "
      @click="asideHidden = !asideHidden"
    >
      <span>
        <i
          :class="[
            'pi',
            asideHidden ? 'pi-angle-double-right' : 'pi-angle-double-left'
          ]"
          aria-hidden="true"
        />
        {{ asideHidden ? 'Informations' : 'Masquer' }}
      </span>
    </button>
    <div :id="contentId" class="aside-content">
      <button
        type="button"
        class="summary-toggle"
        :aria-expanded="!summaryHidden"
        @click="summaryHidden = !summaryHidden"
      >
        <i
          :class="['pi', summaryHidden ? 'pi-eye' : 'pi-eye-slash']"
          aria-hidden="true"
        />
        {{ summaryHidden ? 'Afficher les infos' : 'Masquer les infos' }}
      </button>
      <slot />
    </div>
  </aside>
</template>
<style scoped>
.aside-toggle,
.summary-toggle {
  display: none;
}
.aside-content {
  display: contents;
}
/* Tablette. */
@media screen and (min-width: 761px) and (max-width: 1180px) {
  .aside-toggle {
    display: flex;
    justify-content: center;
    padding: 6px 10px;
    background: var(--c-primary-soft);
    color: var(--c-primary-dark);
    font-size: 0.9rem;
  }
  .collapsed .aside-toggle {
    align-items: flex-start;
    min-height: 190px;
    padding: 12px 0;
  }
  /* Le libellé reste visible pendant le défilement. */
  .collapsed .aside-toggle span {
    position: sticky;
    top: calc(var(--site-h, 0px) + var(--fiche-h, 0px) + 16px);
    display: flex;
    align-items: center;
    gap: 8px;
    writing-mode: vertical-rl;
  }
  .collapsed .aside-content {
    display: none;
  }
}
/* Téléphone : petit bouton qui masque l'encart des informations clés. */
@media screen and (max-width: 760px) {
  .summary-toggle {
    display: inline-flex;
    justify-self: end;
    min-height: 40px;
    margin: 0 0 -8px;
    padding: 6px 12px;
    font-size: 0.9rem;
    background: var(--c-primary-soft);
    color: var(--c-primary-dark);
  }
}
</style>
