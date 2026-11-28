import { vi } from 'vitest'
import type { Analysis, HistoryEntry, Metrics } from '../api/contracts'

export const health = {
  status: 'ok',
  version: '1.0.0',
  model_ready: true,
  history_ready: true,
  metrics_ready: true,
  model_version: 'fixture-model',
}

export const analysis: Analysis = {
  scan_id: '94a6c106-bdc6-42b1-b78b-f897cd3e5afb',
  risk_score: 57.2,
  risk_category: 'Suspicious',
  explanations: ['The hostname contains more labels than the training average.'],
  top_contributing_features: [
    { feature: 'host_depth', direction: 'increases_risk', log_odds: 1.25 },
  ],
  timestamp: '2026-11-28T10:44:00Z',
  model_version: 'fixture-model',
}

export const historyItem: HistoryEntry = {
  scan_id: analysis.scan_id,
  url_id: 'ab'.repeat(32),
  risk_score: analysis.risk_score,
  risk_category: analysis.risk_category,
  timestamp: '2026-11-28T10:44:00Z',
  model_version: 'fixture-model',
}

const rawCurve = {
  brier: 0.09,
  bins: [{ lower: 0.4, upper: 0.5, count: 6, mean_probability: 0.45, observed_fraction: 0.5 }],
}
const sigmoidCurve = {
  brier: 0.07,
  bins: [{ lower: 0.5, upper: 0.6, count: 6, mean_probability: 0.52, observed_fraction: 0.5 }],
}

export const metrics: Metrics = {
  precision: 0.9,
  recall: 0.8,
  f1: 0.847,
  roc_auc: 0.954,
  confusion_matrix: [
    [12, 3],
    [8, 20],
  ],
  confusion_matrix_labels: ['legitimate', 'phishing'],
  class_counts: { legitimate: 15, phishing: 28 },
  false_positives: 3,
  false_negatives: 8,
  model_version: 'fixture-model',
  thresholds: { warning: 0.17, likely: 0.85 },
  calibration: {
    method: 'sigmoid',
    evaluated_at: '2026-11-28T10:44:00Z',
    method_selection: { raw: rawCurve, sigmoid: sigmoidCurve },
    held_out: { raw: rawCurve, sigmoid: sigmoidCurve },
    operating_points: {},
  },
  evaluation_metadata: {
    classifier: 'logistic_regression',
    feature_version: 'fixture-features',
    evaluation_split: 'held_out_test',
    test_rows: 43,
    evaluated_at: '2026-11-28T10:44:00Z',
    dataset_sha256: 'a'.repeat(64),
    baseline_score_threshold: 0.5,
    baseline_threshold_rule: 'score > threshold',
  },
}

export function json(value: unknown, init?: ResponseInit) {
  return new Response(JSON.stringify(value), init)
}

type Route = (url: URL, request: RequestInit) => Response | Promise<Response>

export function mockApi(routes: Record<string, Route> = {}) {
  const requests = vi.fn(async (address: string | URL, request: RequestInit = {}) => {
    const url = new URL(address)
    if (url.pathname === '/health') return json(health)
    const handler = routes[(request.method ?? 'GET') + ' ' + url.pathname]
    if (!handler) throw new Error('Unexpected request to ' + url.pathname)
    return handler(url, request)
  })
  vi.stubGlobal('fetch', requests)
  return requests
}
