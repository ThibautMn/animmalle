<script setup>
/**
 * Choix de mots-clés par cases à cocher (à trois états si `excluded` est utilisé).
 * `plain` : sans encadré, la légende reste lue par les lecteurs d'écran.
 * `iconOnly` : le libellé n'apparaît que si le pictogramme est absent (l'image porte alors le nom accessible).
 *
 * @prop {Array} items - Entrées proposées.
 * @prop {string} legend - Légende du groupe.
 * @prop {boolean} iconOnly - Affiche seulement les pictogrammes.
 * @prop {boolean} plain - Sans encadré.
 * @model {number[]} modelValue - Entrées requises ou choisies.
 * @model {number[] | undefined} excluded - Entrées exclues (active les trois états).
 */
defineProps({ items: Array, legend: String, iconOnly: Boolean, plain: Boolean })
const model = defineModel({ default: () => [] })
const excluded = defineModel('excluded', { default: undefined })
// Entrées dont le pictogramme est absent, par identifiant.
const missing = ref({})
</script>
<template>
  <fieldset :class="{ 'tag-picker-plain': plain }">
    <legend>{{ legend }}</legend>
    <div class="choices">
      <label v-for="item in items" :key="item.id"
        ><TriCheck
          v-model="model"
          v-model:excluded="excluded"
          :value="item.id"
        />
        <PictoIcon
          :id="item.id"
          :size="20"
          @missing="missing[item.id] = true"
        /><template v-if="!iconOnly || missing[item.id]">
          {{ item.label }}</template
        ></label
      >
    </div>
    <slot />
  </fieldset>
</template>
