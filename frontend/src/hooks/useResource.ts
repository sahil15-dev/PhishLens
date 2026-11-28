import { useCallback, useEffect, useState } from 'react'

type Resource<T> =
  { kind: 'loading' } | { kind: 'ready'; data: T } | { kind: 'error'; error: unknown }

type Loader<T> = (signal: AbortSignal) => Promise<T>

export function useResource<T>(load: Loader<T>) {
  const [revision, setRevision] = useState(0)
  const [snapshot, setSnapshot] = useState<{
    load: Loader<T>
    revision: number
    state: Resource<T>
  }>()
  useEffect(() => {
    const controller = new AbortController()
    function finish(state: Resource<T>) {
      if (!controller.signal.aborted) setSnapshot({ load, revision, state })
    }
    void load(controller.signal).then(
      (data) => finish({ kind: 'ready', data }),
      (error: unknown) => finish({ kind: 'error', error }),
    )
    return () => controller.abort()
  }, [load, revision])

  const state: Resource<T> =
    snapshot?.load === load && snapshot.revision === revision ? snapshot.state : { kind: 'loading' }
  const refresh = useCallback(() => setRevision((current) => current + 1), [])
  return { state, refresh }
}
