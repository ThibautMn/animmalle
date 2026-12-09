<script setup>
/**
 * Commentaires d'une animation, repliés par défaut. La page publie et supprime.
 *
 * @prop {Array} comments - Commentaires de l'animation.
 * @prop {boolean} busy - Désactive les actions pendant une requête.
 * @model {string} modelValue - Saisie en cours, vidée par la page après une publication réussie.
 * @emits publish - Demande de publication du commentaire saisi.
 * @emits remove - Demande de suppression d'un commentaire (son identifiant).
 */
import { useSessionStore } from '~/stores/session'
defineProps({
  comments: { type: Array, required: true },
  busy: Boolean
})
defineEmits(['publish', 'remove'])
const text = defineModel({ type: String, required: true })
// Session, pour savoir qui peut supprimer.
const session = useSessionStore()
</script>
<template>
  <details class="comments card">
    <summary>
      <h2>Commentaires ({{ comments.length }})</h2>
    </summary>
    <article v-for="entry in comments" :key="entry.id" class="comment">
      <header>
        <strong>{{ entry.auteur }}</strong>
        <span class="muted">{{ entry.date }}</span>
        <PButton
          v-if="
            session.canWrite &&
            (session.is_admin || entry.auteur === session.user.name)
          "
          class="icon-button comment-delete"
          aria-label="Supprimer le commentaire"
          title="Supprimer le commentaire"
          :disabled="busy"
          @click="$emit('remove', entry.id)"
          ><ActionIcon name="delete"
        /></PButton>
      </header>
      <p class="prose">{{ entry.commentaire }}</p>
    </article>
    <p v-if="!comments.length" class="muted">Aucun commentaire.</p>
    <form v-if="session.canWrite" @submit.prevent="$emit('publish')">
      <label
        >Votre commentaire<textarea
          v-model="text"
          required
          maxlength="100000"
        /></label
      ><PButton type="submit" label="Publier" :disabled="busy" />
    </form>
  </details>
</template>
<style scoped>
.comments > summary {
  cursor: pointer;
  list-style: none;
}
.comments > summary::-webkit-details-marker {
  display: none;
}
.comments > summary h2 {
  display: inline;
  margin: 0;
  font-size: 1.1rem;
}
.comments > summary::before {
  content: '▸ ';
}
.comments[open] > summary::before {
  content: '▾ ';
}
.comment {
  padding: 12px 0;
  border-bottom: 1px solid var(--c-line);
}
/* La règle globale « header » est collante : pas dans un commentaire. */
.comment header {
  position: static;
  z-index: auto;
  display: flex;
  align-items: center;
  gap: 10px;
}
.comment .prose {
  margin: 6px 0 0;
}
.comment-delete {
  margin-left: auto;
  min-width: 32px;
  min-height: 32px;
  padding: 4px;
  background: transparent;
  color: var(--c-danger);
}
@media print {
  .comments {
    display: none;
  }
}
</style>
