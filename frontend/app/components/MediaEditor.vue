<script setup>
/**
 * Médias d'une séquence en édition : vignettes, retrait et ajout via une fenêtre modale.
 *
 * @prop {object} media - Médias déjà connus, par identifiant ; complété à chaque ajout.
 * @model {number[]} modelValue - Identifiants des médias de la séquence.
 */
const model = defineModel({ required: true })
const props = defineProps({ media: { type: Object, required: true } })
// Fenêtre d'ajout de média.
const dialog = ref(null)
// Médias de la séquence ; un média inconnu reçoit un nom générique.
const items = computed(() =>
  model.value.map((id) => props.media[id] || { id, nom: 'Média' })
)
/**
 * Ajoute un média à la séquence, sans doublon.
 *
 * @param {object} media - Média choisi.
 * @returns {void} Rien ; le modèle et le cache `media` sont mis à jour.
 */
function add(media) {
  props.media[media.id] = media
  if (!model.value.includes(media.id)) model.value = [...model.value, media.id]
}
/**
 * Retire un média de la séquence.
 *
 * @param {number} id - Identifiant du média.
 * @returns {void} Rien.
 */
function remove(id) {
  model.value = model.value.filter((value) => value !== id)
}
</script>
<template>
  <div>
    <SequenceMedia :items="items" editable @remove="remove">
      <figure class="media-add">
        <button type="button" class="media-add-tile" @click="dialog.open()">
          <ActionIcon name="add" />
          <span>Ajouter un média</span>
        </button>
      </figure>
    </SequenceMedia>
    <MediaAddDialog ref="dialog" @add="add" />
  </div>
</template>
