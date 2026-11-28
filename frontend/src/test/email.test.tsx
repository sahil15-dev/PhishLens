import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { App } from '../App'
import type { EmailEvaluation } from '../api/contracts'
import { EmailModelLab } from '../pages/EmailModelLab'
import { analysis, json, mockApi } from './fixtures'

it('sends email only on submit and renders the independent prediction', async () => {
  const requests = mockApi({
    'POST /analyze/email': () =>
      json({ ...analysis, explanations: ['Credential-related wording raised the model score.'] }),
  })
  const user = userEvent.setup()
  render(<App />)
  await user.click(screen.getByRole('radio', { name: 'Email' }))
  expect(screen.getByText('Experimental email scanner.')).toBeInTheDocument()
  expect(screen.getByText(/performed poorly on a separate benchmark/)).toBeInTheDocument()
  await user.type(screen.getByLabelText('Subject'), 'Example reminder')
  await user.type(screen.getByLabelText('Message body'), 'Please review this message.')
  expect(requests.mock.calls.some(([url]) => new URL(url).pathname === '/analyze/email')).toBe(
    false,
  )
  await user.click(screen.getByRole('button', { name: 'Analyze email' }))
  expect(
    await screen.findByText('Credential-related wording raised the model score.'),
  ).toBeInTheDocument()
  expect(screen.getByText('Suspicious', { exact: true })).toBeInTheDocument()
  const sent = requests.mock.calls.find(([url]) => new URL(url).pathname === '/analyze/email')
  expect(JSON.parse(String(sent?.[1]?.body))).toEqual({
    subject: 'Example reminder',
    body: 'Please review this message.',
  })
})

it('validates blank email input, then reports missing model readiness', async () => {
  mockApi({
    'POST /analyze/email': () =>
      json({ error: { code: 'email_model_unavailable', message: 'unavailable' } }, { status: 503 }),
  })
  const user = userEvent.setup()
  render(<App />)
  await user.click(screen.getByRole('radio', { name: 'Email' }))
  await user.click(screen.getByRole('button', { name: 'Analyze email' }))
  expect(screen.getByRole('alert')).toHaveTextContent('Enter a message body.')
  await user.type(screen.getByLabelText('Message body'), 'Please review the reminder.')
  await user.click(screen.getByRole('button', { name: 'Analyze email' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('offline email model is unavailable')
})

it('presents the holdout and transfer metrics together with the experimental limitations', async () => {
  function evaluation(f1: number, raw: number, calibrated: number): EmailEvaluation {
    const point = {
      true_negatives: 6,
      false_positives: 4,
      false_negatives: 2,
      true_positives: 8,
      precision: 8 / 12,
      recall: 0.8,
      false_positive_rate: 0.4,
      f1,
      roc_auc: 0.7,
      confusion_matrix: [
        [6, 4],
        [2, 8],
      ] as [[number, number], [number, number]],
    }
    return {
      rows: 20,
      phishing: 10,
      likely_only: point,
      suspicious_or_likely: point,
      raw: { brier: raw, bins: [] },
      calibrated: { brier: calibrated, bins: [] },
    }
  }

  mockApi({
    'GET /model/metrics/email': () =>
      json({
        schema_version: 1,
        model_version: 'email-fixture',
        evaluated_at: '2026-11-28T10:44:00Z',
        classifier: 'TF-IDF logistic regression',
        order: 1,
        thresholds: { warning: 0.994, likely: 0.995 },
        held_out: evaluation(0.9023, 0.04, 0.02),
        transfer: evaluation(0.6135, 0.3456, 0.4321),
        transfer_templates: 5,
      }),
  })
  render(<EmailModelLab />)
  expect(await screen.findByRole('heading', { name: 'FERB held-out test' })).toBeInTheDocument()
  const limitations = screen.getByRole('region', { name: 'Experimental email model' })
  expect(limitations).toHaveTextContent(/0.9023.*FERB.*0.6135.*transfer/)
  expect(limitations).toHaveTextContent(/worsened.*0.3456 to 0.4321/)
  expect(limitations).toHaveTextContent('Performance on real inboxes remains unverified.')
})
