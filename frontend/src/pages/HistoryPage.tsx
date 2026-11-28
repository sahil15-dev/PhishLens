import { ArrowLeft, ArrowRight, CalendarDays, Clock3, Search, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api/client'
import { riskCategories } from '../api/contracts'
import type { HistoryEntry, HistoryFilters } from '../api/contracts'
import { Loading, RequestError } from '../components/Feedback'
import { RiskBadge } from '../components/RiskBadge'
import { formatDate, integers } from '../format'
import { useResource } from '../hooks/useResource'

const initialFilters: HistoryFilters = { risk: '', startDate: '', endDate: '' }
const pageSize = 20

type ClearDialogProps = {
  busy: boolean
  error: unknown
  onClose: () => void
  onConfirm: () => void
}

function ClearDialog({ busy, error, onClose, onConfirm }: ClearDialogProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const element = dialog.current
    element?.showModal()
    return () => element?.close()
  }, [])

  return (
    <dialog
      className="clear-dialog"
      ref={dialog}
      aria-labelledby="clear-title"
      aria-describedby="clear-description"
      onCancel={(event) => {
        event.preventDefault()
        if (!busy) onClose()
      }}
    >
      <div className="dialog-icon">
        <Trash2 size={22} aria-hidden="true" />
      </div>
      <h2 id="clear-title">Clear all scan history?</h2>
      <p id="clear-description">
        This permanently removes every record from the local database, including scans outside the
        current filters.
      </p>
      {error != null && <RequestError error={error} />}
      <div className="dialog-actions">
        <button
          className="secondary-button"
          type="button"
          autoFocus
          disabled={busy}
          onClick={onClose}
        >
          Cancel
        </button>
        <button className="danger-button" type="button" disabled={busy} onClick={onConfirm}>
          {busy ? 'Clearing…' : 'Clear history'}
        </button>
      </div>
    </dialog>
  )
}

function Ledger({ entries }: { entries: HistoryEntry[] }) {
  return (
    <table className="history-table">
      <caption className="sr-only">Local URL scans</caption>
      <thead>
        <tr>
          <th scope="col">Scan reference</th>
          <th scope="col">Risk category</th>
          <th scope="col">Score</th>
          <th scope="col">Analyzed</th>
        </tr>
      </thead>
      <tbody>
        {entries.map((entry) => (
          <tr key={entry.scan_id}>
            <td data-label="Scan reference">
              <details className="scan-details">
                <summary>{entry.scan_id.slice(0, 8)}</summary>
                <dl>
                  <div>
                    <dt>Scan ID</dt>
                    <dd>{entry.scan_id}</dd>
                  </div>
                  <div>
                    <dt>URL fingerprint</dt>
                    <dd>{entry.url_id}</dd>
                  </div>
                  <div>
                    <dt>Model</dt>
                    <dd>{entry.model_version}</dd>
                  </div>
                </dl>
              </details>
            </td>
            <td data-label="Risk category">
              <RiskBadge category={entry.risk_category} />
            </td>
            <td data-label="Score">
              <span className="history-score">
                {entry.risk_score.toFixed(1)} <span>/ 100</span>
              </span>
            </td>
            <td data-label="Analyzed">
              <time dateTime={entry.timestamp}>{formatDate(entry.timestamp)}</time>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function HistoryPage() {
  const [draft, setDraft] = useState(initialFilters)
  const [filters, setFilters] = useState(initialFilters)
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [filterError, setFilterError] = useState('')
  const [confirm, setConfirm] = useState(false)
  const [deleteError, setDeleteError] = useState<unknown>()
  const [cleared, setCleared] = useState<number>()
  const [deleting, setDeleting] = useState(false)
  const deletion = useRef<AbortController | null>(null)
  const title = useRef<HTMLHeadingElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const load = useCallback(
    (signal: AbortSignal) => api.history(page, pageSize, filters, signal),
    [page, filters],
  )
  const { state, refresh } = useResource(load)
  useEffect(() => () => deletion.current?.abort(), [])

  function apply(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (draft.startDate && draft.endDate && draft.startDate > draft.endDate) {
      setFilterError('The start date must be on or before the end date.')
      return
    }
    setFilterError('')
    setPage(1)
    setFilters({ ...draft })
  }

  function closeDialog(focusTitle = false) {
    setConfirm(false)
    setDeleteError(undefined)
    requestAnimationFrame(() => {
      if (focusTitle || trigger.current?.disabled) title.current?.focus()
      else trigger.current?.focus()
    })
  }

  async function clearHistory() {
    if (deletion.current) return
    const controller = new AbortController()
    deletion.current = controller
    setDeleting(true)
    setDeleteError(undefined)
    try {
      const result = await api.clearHistory(controller.signal)
      if (controller.signal.aborted) return
      setPage(1)
      setCleared(result.deleted_count)
      closeDialog(true)
      refresh()
    } catch (error) {
      if (!controller.signal.aborted) setDeleteError(error)
    } finally {
      deletion.current = null
      if (!controller.signal.aborted) setDeleting(false)
    }
  }

  const data = state.kind === 'ready' ? state.data : undefined
  const term = search.trim().toLowerCase()
  const matches =
    data?.items.filter((scan) =>
      [scan.scan_id, scan.url_id, scan.risk_category, scan.model_version].some((field) =>
        field.toLowerCase().includes(term),
      ),
    ) ?? []
  const pages = data ? Math.max(1, Math.ceil(data.total / data.page_size)) : 1
  const activeFilters = Boolean(filters.risk || filters.startDate || filters.endDate)

  return (
    <div className="page-content interior-page">
      <header className="interior-heading history-heading">
        <div>
          <h1 ref={title} tabIndex={-1}>
            Scan history
          </h1>
          <p>
            Review previous scans by risk or date. Local history uses scan IDs and keyed
            fingerprints.
          </p>
        </div>
        <button
          className="secondary-button destructive-outline"
          type="button"
          ref={trigger}
          disabled={state.kind === 'loading' || (data?.total === 0 && !activeFilters)}
          onClick={() => {
            setCleared(undefined)
            setConfirm(true)
          }}
        >
          <Trash2 size={17} aria-hidden="true" /> Clear history
        </button>
      </header>

      {cleared != null && (
        <p className="history-confirmation" role="status">
          {integers.format(cleared)} {cleared === 1 ? 'scan' : 'scans'} cleared.
        </p>
      )}

      <section className="history-sheet" aria-label="Scan ledger">
        <form
          className="history-filters"
          aria-label="Filter scan history"
          onSubmit={apply}
          noValidate
        >
          <div className="risk-filter">
            <label htmlFor="history-risk">Risk category</label>
            <select
              id="history-risk"
              value={draft.risk}
              onChange={(event) => {
                const risk = riskCategories.find((item) => item === event.target.value) ?? ''
                setDraft({ ...draft, risk })
              }}
            >
              <option value="">All risk categories</option>
              {riskCategories.map((risk) => (
                <option key={risk}>{risk}</option>
              ))}
            </select>
          </div>
          <label>
            Start date{' '}
            <input
              type="date"
              value={draft.startDate}
              onChange={(event) => setDraft({ ...draft, startDate: event.target.value })}
            />
          </label>
          <label>
            End date{' '}
            <input
              type="date"
              value={draft.endDate}
              onChange={(event) => setDraft({ ...draft, endDate: event.target.value })}
            />
          </label>
          <button type="submit" className="secondary-button">
            <CalendarDays size={17} aria-hidden="true" /> Apply filters
          </button>
          {filterError && (
            <p className="field-error" role="alert">
              {filterError}
            </p>
          )}
        </form>
        <div className="ledger-toolbar">
          <label className="search-control">
            <span className="sr-only">Search this page</span>
            <Search size={18} aria-hidden="true" />
            <input
              type="search"
              placeholder="Search this page"
              maxLength={128}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
            />
          </label>
          {data && (
            <p className="meta-note">
              {integers.format(data.total)} {data.total === 1 ? 'matching scan' : 'matching scans'}
            </p>
          )}
        </div>
        {state.kind === 'loading' && <Loading label="Loading local history" />}
        {state.kind === 'error' && <RequestError error={state.error} retry={refresh} />}
        {data &&
          (matches.length ? (
            <Ledger entries={matches} />
          ) : (
            <div className="ledger-empty">
              <Clock3 size={30} aria-hidden="true" />
              <h2>
                {term
                  ? 'No matches on this page'
                  : activeFilters
                    ? 'No scans match these filters'
                    : 'No scans yet'}
              </h2>
              <p>
                {term
                  ? 'Search by scan ID, fingerprint, risk category, or model version.'
                  : activeFilters
                    ? 'Adjust the risk or date range to see more scans.'
                    : 'Analyzed links will appear here as private scan records.'}
              </p>
              {!term && !activeFilters && (
                <a href="#/" className="inline-link">
                  Open scanner <ArrowRight size={16} aria-hidden="true" />
                </a>
              )}
            </div>
          ))}
        {data && data.total > pageSize && (
          <nav className="pagination" aria-label="Scan history pages">
            <button
              type="button"
              className="secondary-button"
              disabled={page <= 1}
              onClick={() => setPage(page - 1)}
            >
              <ArrowLeft size={16} aria-hidden="true" /> Previous
            </button>
            <span>
              Page {page} of {pages}
            </span>
            <button
              type="button"
              className="secondary-button"
              disabled={page >= pages}
              onClick={() => setPage(page + 1)}
            >
              Next <ArrowRight size={16} aria-hidden="true" />
            </button>
          </nav>
        )}
      </section>
      {confirm && (
        <ClearDialog
          busy={deleting}
          error={deleteError}
          onClose={() => closeDialog()}
          onConfirm={() => void clearHistory()}
        />
      )}
    </div>
  )
}
