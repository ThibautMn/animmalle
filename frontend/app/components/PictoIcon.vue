<script setup>
/**
 * Pictogramme d'une entrée du thésaurus, chargé depuis l'API ; signale par `missing` l'absence d'image.
 *
 * @prop {number} id - Identifiant de l'entrée du thésaurus.
 * @prop {number} size - Taille en pixels (28 par défaut).
 * @emits missing - L'entrée n'a pas de pictogramme ou son chargement a échoué.
 */
import { apiPath } from '~~/lib/paths.mjs'
const emit = defineEmits(['missing'])
const props = defineProps({ id: Number, size: { type: Number, default: 28 } })
const apiUrl = useApiUrl()
const catalog = useCatalog()
// Vrai si l'image est absente ou illisible.
const missing = ref(false)
const { version } = storeToRefs(useCatalogStore())
// Une nouvelle version des pictogrammes autorise un nouvel essai.
watch(version, () => (missing.value = false))
// Prévient le parent quand le pictogramme manque.
watch(missing, (value) => value && emit('missing'))
// Entrée du thésaurus correspondant à `id`.
const item = computed(() => catalog.items.value.find((i) => i.id === props.id))
// Vrai si l'image doit être affichée.
const visible = computed(() => !missing.value && item.value?.pictogramme)
</script>
<template>
  <img
    v-if="visible"
    class="picto"
    :src="apiUrl(`${apiPath('thesaurus', id, 'pictogram')}?v=${version}`)"
    :alt="item.label"
    :title="item.label"
    :width="size"
    :height="size"
    loading="lazy"
    @error="missing = true"
  />
</template>
<style scoped>
.picto {
  object-fit: contain;
  vertical-align: middle;
}
</style>
