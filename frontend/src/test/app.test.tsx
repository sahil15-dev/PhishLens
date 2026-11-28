import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../App'
import { analysis, historyItem, json, metrics, mockApi } from './fixtures'

function show(hash = '#/') {
  window.history.replaceState(null, '', '/' + hash)
  const user = userEvent.setup()
  render(<App />)
  return user
}

describe('Scanner', () => {
  it('renders the scanner, verifies health, and waits for explicit submission', async () => {
    const requests = mockApi({ 'POST /analyze/url': () => json(analysis) })
    const user = show()
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(
      /See the risk.*before you click/,
    )
    expect(await screen.findByText('Local API ready')).toBeInTheDocument()
    const field = screen.getByLabelText('URL to analyze')
    await user.type(field, 'https://example.com')
    expect(requests.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
    await user.keyboard('{Enter}')
    const result = await screen.findByRole('img', {
      name: 'Calibrated phishing risk 57.2 out of 100',
    })
    expect(result).toBeInTheDocument()
    expect(screen.getByText('Suspicious', { exact: true })).toBeInTheDocument()
    expect(screen.getByText(analysis.explanations?.[0] ?? '')).toBeInTheDocument()
    expect(screen.getByText('Raises risk · +1.25')).toBeInTheDocument()
    expect(screen.getByText('fixture-model')).toBeInTheDocument()
    expect(screen.getByText(/Analysis complete/)).toBeInTheDocument()
    const request = requests.mock.calls.find(([, init]) => init?.method === 'POST')?.[1]
    expect(request?.body).toBe(JSON.stringify({ url: 'https://example.com' }))
    expect(window.localStorage.getItem('url')).toBeNull()
  })

  it('rejects unsupported URLs locally and focuses the labeled field', async () => {
    const requests = mockApi()
    const user = show()
    const field = screen.getByLabelText('URL to analyze')
    await user.type(field, 'ftp://example.com')
    await user.click(screen.getByRole('button', { name: 'Analyze URL' }))
    expect(screen.getByRole('alert')).toHaveTextContent('complete HTTP or HTTPS URL')
    expect(field).toHaveAttribute('aria-invalid', 'true')
    expect(field).toHaveFocus()
    expect(requests.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(false)
  })

  it('exposes a waiting state and then handles a missing model', async () => {
    let finish: (response: Response) => void = () => undefined
    mockApi({
      'POST /analyze/url': () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    })
    const user = show()
    await user.type(screen.getByLabelText('URL to analyze'), 'https://example.com')
    await user.click(screen.getByRole('button', { name: 'Analyze URL' }))
    expect(screen.getByRole('button', { name: 'Analyzing' })).toBeDisabled()
    expect(screen.getByText('Examining the link')).toBeInTheDocument()
    finish(
      json(
        { error: { code: 'model_unavailable', message: 'Server internal wording' } },
        { status: 503 },
      ),
    )
    expect(await screen.findByRole('alert')).toHaveTextContent('offline model is unavailable')
    expect(screen.getByRole('button', { name: 'Analyze URL' })).toBeEnabled()
  })

  it('handles optional analysis details and clears an old result when the input changes', async () => {
    mockApi({
      'POST /analyze/url': () =>
        json({ scan_id: 'test', risk_score: 2, risk_category: 'Low Risk' }),
    })
    const user = show()
    const field = screen.getByLabelText('URL to analyze')
    await user.type(field, 'https://example.com{Enter}')
    expect(
      await screen.findByText('The API provided no explanation for this scan.'),
    ).toBeInTheDocument()
    await user.type(field, '/different')
    expect(screen.queryByText('Low Risk', { exact: true })).not.toBeInTheDocument()
    expect(screen.getByText('Your analysis will appear here')).toBeInTheDocument()
  })
})

describe('History', () => {
  it('applies supported API filters, pages server results, and searches only the visible metadata', async () => {
    const requests = mockApi({
      'GET /history': (url) =>
        json({
          items: [historyItem],
          page: Number(url.searchParams.get('page') ?? '1'),
          page_size: 20,
          total: 28,
        }),
    })
    const user = show('#/history')
    expect(await screen.findByRole('table', { name: 'Local URL scans' })).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Risk category'), 'Suspicious')
    await user.type(screen.getByLabelText('Start date'), '2026-11-01')
    await user.click(screen.getByRole('button', { name: 'Apply filters' }))
    await waitFor(() =>
      expect(
        requests.mock.calls.some(([endpoint]) => {
          const query = new URL(endpoint).searchParams
          return (
            query.get('risk_category') === 'Suspicious' && query.get('start_date') === '2026-11-01'
          )
        }),
      ).toBe(true),
    )
    await user.click(await screen.findByRole('button', { name: 'Next' }))
    expect(await screen.findByText('Page 2 of 2')).toBeInTheDocument()
    await user.type(screen.getByRole('searchbox', { name: 'Search this page' }), 'other fixture')
    expect(screen.getByText('No matches on this page')).toBeInTheDocument()
    expect(
      requests.mock.calls.every(([endpoint]) => !new URL(endpoint).searchParams.has('search')),
    ).toBe(true)
  })

  it('only deletes after confirmation and refreshes the ledger', async () => {
    let cleared = false
    const requests = mockApi({
      'GET /history': () =>
        json({
          items: cleared ? [] : [historyItem],
          page: 1,
          page_size: 20,
          total: cleared ? 0 : 1,
        }),
      'DELETE /history': () => {
        cleared = true
        return json({ deleted_count: 1 })
      },
    })
    const user = show('#/history')
    await screen.findByRole('table')
    const clear = screen.getByRole('button', { name: 'Clear history' })
    await user.click(clear)
    let dialog = screen.getByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(requests.mock.calls.some(([, init]) => init?.method === 'DELETE')).toBe(false)
    await user.click(clear)
    dialog = screen.getByRole('dialog')
    await user.click(within(dialog).getByRole('button', { name: 'Clear history' }))
    expect(await screen.findByText('1 scan cleared.')).toBeInTheDocument()
    expect(await screen.findByText('No scans yet')).toBeInTheDocument()
  })

  it('offers a retry after a history failure', async () => {
    let attempts = 0
    mockApi({
      'GET /history': () => {
        attempts += 1
        return attempts === 1
          ? json(
              { error: { code: 'history_unavailable', message: 'private detail' } },
              { status: 503 },
            )
          : json({ items: [], page: 1, page_size: 20, total: 0 })
      },
    })
    const user = show('#/history')
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'local history database is unavailable',
    )
    await user.click(screen.getByRole('button', { name: 'Retry' }))
    expect(await screen.findByText('No scans yet')).toBeInTheDocument()
  })
})

describe('Navigation and Model Lab', () => {
  it('renders metrics, reliability bins, confusion counts, and configured thresholds', async () => {
    mockApi({ 'GET /model/metrics': () => json(metrics) })
    const user = show()
    await user.click(screen.getByRole('link', { name: 'Model Lab' }))
    expect(await screen.findByText('43 PhiUSIIL URLs')).toBeInTheDocument()
    expect(screen.getByText('90.0%')).toBeInTheDocument()
    expect(screen.getByText('0.954')).toBeInTheDocument()
    expect(
      screen.getByRole('table', { name: 'Actual classes by predicted classes' }),
    ).toHaveTextContent('20')
    expect(
      screen.getByRole('img', { name: /Held-out probability reliability/ }),
    ).toBeInTheDocument()
    expect(screen.getByText('Brier 0.07000')).toBeInTheDocument()
    expect(screen.getByText('85.0 and above')).toBeInTheDocument()
  })

  it('shows explicit empty states for missing optional metrics', async () => {
    mockApi({
      'GET /model/metrics': () =>
        json({ ...metrics, calibration: null, thresholds: null, roc_auc: null }),
    })
    show('#/model')
    expect(await screen.findByText('Calibration measurements are unavailable.')).toBeInTheDocument()
    expect(screen.getByText('Risk thresholds are unavailable for this model.')).toBeInTheDocument()
    expect(
      screen.queryByRole('img', { name: /Held-out probability reliability/ }),
    ).not.toBeInTheDocument()
  })

  it('switches themes using the keyboard and navigates to the educational sequence', async () => {
    mockApi()
    const user = show()
    expect(document.documentElement).toHaveAttribute('data-theme', 'light')
    const toggle = screen.getByRole('button', { name: 'Switch to dark theme' })
    toggle.focus()
    await user.keyboard('{Enter}')
    expect(document.documentElement).toHaveAttribute('data-theme', 'dark')
    expect(window.localStorage.getItem('phishlens.theme')).toBe('dark')
    await user.click(
      within(screen.getByRole('navigation', { name: 'Main navigation' })).getByRole('link', {
        name: 'How it works',
      }),
    )
    expect(await screen.findByRole('heading', { name: 'Calibrate the score' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Your link stays local' })).toBeInTheDocument()
  })
})
