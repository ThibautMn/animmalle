import { runAction } from '../../lib/action.mjs'

// `busy` et `error` peuvent être fournis quand le composant les partage ou les initialise autrement.
export function useAction({ busy = ref(false), error = ref('') } = {}) {
  const run = (task) => runAction({ busy, error }, task)
  return { busy, error, run }
}
