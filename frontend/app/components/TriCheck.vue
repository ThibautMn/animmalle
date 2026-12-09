<script setup>
/**
 * Case à trois états : décochée, cochée « ✓ » bleu (critère requis), cochée « − » rouge (critère exclu).
 * Sans modèle `excluded`, elle se comporte comme une case à cocher ordinaire.
 *
 * @prop {any} value - Valeur que la case ajoute ou retire des listes.
 * @model {Array} modelValue - Valeurs requises (ou simplement cochées).
 * @model {Array | undefined} excluded - Valeurs exclues ; absent = deux états seulement.
 */
const props = defineProps({ value: { required: true } })
const included = defineModel({ default: () => [] })
const excluded = defineModel('excluded', { default: undefined })
// État de la case pour sa valeur : 'include', 'exclude' ou 'none'.
const state = computed(() =>
  included.value.includes(props.value)
    ? 'include'
    : excluded.value?.includes(props.value)
      ? 'exclude'
      : 'none'
)
/**
 * Passe à l'état suivant : non coché → requis → exclu → non coché (deux états sans `excluded`).
 *
 * @returns {void} Rien ; les modèles sont mis à jour.
 */
function cycle() {
  // Liste privée de la valeur de cette case.
  const without = (list) => list.filter((item) => item !== props.value)
  if (excluded.value === undefined) {
    included.value =
      state.value === 'include'
        ? without(included.value)
        : [...included.value, props.value]
  } else if (state.value === 'none') {
    included.value = [...included.value, props.value]
  } else if (state.value === 'include') {
    included.value = without(included.value)
    excluded.value = [...excluded.value, props.value]
  } else {
    excluded.value = without(excluded.value)
  }
}
// Texte d'info-bulle de chaque état.
const labels = { none: 'non coché', include: 'requis', exclude: 'exclu' }
</script>
<template>
  <button
    type="button"
    role="checkbox"
    :class="['tri-check', `tri-${state}`]"
    :aria-checked="
      state === 'none' ? 'false' : state === 'include' ? 'true' : 'mixed'
    "
    :title="labels[state]"
    @click.prevent.stop="cycle"
  >
    <span v-if="state === 'include'" aria-hidden="true">✓</span>
    <span v-else-if="state === 'exclude'" aria-hidden="true">−</span>
  </button>
</template>
