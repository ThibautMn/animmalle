<script setup>
/**
 * Liste déroulante de référence (entrées du thésaurus) avec libellé ; un « * » final du libellé marque un champ obligatoire.
 *
 * @prop {Array} items - Entrées proposées.
 * @prop {string} label - Libellé du champ.
 * @prop {boolean} required - Champ obligatoire.
 * @model {number | null} modelValue - Identifiant choisi.
 */
defineProps({ items: Array, label: String, required: Boolean })
const model = defineModel()
// Identifiant unique reliant le libellé au champ.
const id = useId()
/**
 * Sépare le libellé de son astérisque de champ obligatoire (affiché en rouge).
 *
 * @param {string} label - Libellé, éventuellement terminé par « * ».
 * @returns {{ text: string, required: boolean }} Le libellé sans astérisque et l'indication d'obligation.
 */
const parts = (label) => {
  const required = /\s*\*$/.test(label || '')
  return { text: (label || '').replace(/\s*\*$/, ''), required }
}
</script>
<template>
  <div>
    <label :for="id"
      >{{ parts(label).text
      }}<span
        v-if="parts(label).required"
        class="required-mark"
        aria-hidden="true"
      >
        *</span
      ></label
    ><select :id="id" v-model="model" :required="required">
      <option :value="null">Choisir…</option>
      <option v-for="item in items" :key="item.id" :value="item.id">
        {{ item.label }}
      </option>
    </select>
  </div>
</template>
