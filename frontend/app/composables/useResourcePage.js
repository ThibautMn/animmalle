import { useSessionStore } from '~/stores/session'
import { apiPath } from '~~/lib/paths.mjs'

// Cycle de vie commun aux pages d'un média et d'un outil : chargement, enregistrement,
// pièce jointe et suppression. `kind` vaut 'media' ou 'outil'.
export function useResourcePage({
  kind,
  base,
  listPath,
  newItem,
  payloadOf,
  deleteMessage,
  beforeSave = () => {},
  afterLoad = () => {}
}) {
  const route = useRoute()
  const api = useApi()
  const session = useSessionStore()
  const catalog = useCatalog()
  const creating = route.params.id === 'nouveau'
  const path = apiPath(base.slice(1), route.params.id)
  const item = ref(newItem())
  const file = ref(null)
  // Pièce jointe retirée en édition : le fichier est détaché à l'enregistrement.
  const detached = ref(false)
  const {
    draft,
    editing,
    resetDraft,
    cancel: cancelDraft
  } = useEditableDraft(() => item.value, { editing: creating })
  // Administrateur, ou animateur sur ses propres créations (indiqué par le serveur).
  const canEdit = computed(
    () => session.is_admin || Boolean(item.value.can_edit)
  )
  const { busy, error, run } = useAction({ busy: ref(true) })
  async function load() {
    await run(async () => {
      await catalog.load()
      if (!creating) {
        item.value = await api(path)
        if (route.query.edit === '1' && canEdit.value) editing.value = true
      }
      resetDraft()
      if (!creating) afterLoad()
    })
  }
  async function save() {
    await run(async () => {
      beforeSave({ draft: draft.value, item: item.value, file: file.value })
      if (creating) {
        const body = new FormData()
        body.append('data', JSON.stringify(payloadOf(draft.value)))
        if (file.value) body.append('file', file.value)
        const result = await api(base, { method: 'POST', body })
        editing.value = false
        await navigateTo(`/materials/${result.id}?kind=${kind}`)
      } else {
        // Conserver le formulaire si le remplacement du fichier échoue après la notice.
        item.value = await api(path, {
          method: 'PUT',
          body: payloadOf(draft.value)
        })
        if (file.value) {
          const body = new FormData()
          body.append('file', file.value)
          await api(`${path}/file`, { method: 'POST', body })
        } else if (detached.value) {
          await api(`${path}/file`, { method: 'DELETE' })
        }
        file.value = null
        detached.value = false
        editing.value = false
        await load()
      }
    })
  }
  const { askConfirm } = useConfirm()
  async function remove() {
    if (!(await askConfirm(deleteMessage))) return
    await run(async () => {
      await api(path, { method: 'DELETE' })
      await navigateTo(listPath)
    })
  }
  function cancel() {
    file.value = null
    detached.value = false
    cancelDraft()
  }
  onMounted(load)
  return {
    creating,
    path,
    item,
    file,
    detached,
    draft,
    editing,
    canEdit,
    busy,
    error,
    session,
    catalog,
    save,
    remove,
    cancel
  }
}
