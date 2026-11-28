import { CircleAlert, LoaderCircle } from 'lucide-react'
import { errorMessage } from '../api/client'

export function RequestError({ error, retry }: { error: unknown; retry?: () => void }) {
  return (
    <div className="request-error" role="alert">
      <CircleAlert size={18} aria-hidden="true" />
      <span>{errorMessage(error)}</span>
      {retry && (
        <button className="text-button" type="button" onClick={retry}>
          Retry
        </button>
      )}
    </div>
  )
}

export function Loading({ label }: { label: string }) {
  return (
    <div className="loading-state" role="status">
      <LoaderCircle className="spinner" size={22} aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}
