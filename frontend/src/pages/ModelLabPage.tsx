import { Activity, FlaskConical, Info, SlidersHorizontal } from 'lucide-react'
import { useState } from 'react'
import { ScanMode } from '../components/ScanMode'
import type { Mode } from '../components/ScanMode'
import { EmailModelLab } from './EmailModelLab'
import { api } from '../api/client'
import type { Metrics } from '../api/contracts'
import { Loading, RequestError } from '../components/Feedback'
import { ReliabilityChart } from '../components/ReliabilityChart'
import { formatDate, integers, percent } from '../format'
import { useResource } from '../hooks/useResource'

function ConfusionMatrix({ metrics }: { metrics: Metrics }) {
  const [legitimate, phishing] = metrics.confusion_matrix
  return (
    <section className="lab-panel" aria-labelledby="matrix-title">
      <h2 id="matrix-title">
        <Activity aria-hidden="true" size={21} /> Confusion matrix
      </h2>
      <p className="muted">
        Phase 1 held-out test at a raw score above{' '}
        {metrics.evaluation_metadata.baseline_score_threshold.toFixed(2)}.
      </p>
      <table className="confusion-matrix">
        <caption className="sr-only">Actual classes by predicted classes</caption>
        <thead>
          <tr>
            <th scope="col">Actual / predicted</th>
            <th scope="col">Legitimate</th>
            <th scope="col">Phishing</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">{metrics.confusion_matrix_labels[0]}</th>
            <td className="matrix-match">{integers.format(legitimate[0])}</td>
            <td className="matrix-miss">{integers.format(legitimate[1])}</td>
          </tr>
          <tr>
            <th scope="row">{metrics.confusion_matrix_labels[1]}</th>
            <td className="matrix-miss">{integers.format(phishing[0])}</td>
            <td className="matrix-match">{integers.format(phishing[1])}</td>
          </tr>
        </tbody>
      </table>
      <p className="meta-note">
        {integers.format(metrics.false_positives)} false positives ·{' '}
        {integers.format(metrics.false_negatives)} missed phishing URLs
      </p>
    </section>
  )
}

function Thresholds({ metrics }: { metrics: Metrics }) {
  if (!metrics.thresholds)
    return <p className="muted">Risk thresholds are unavailable for this model.</p>
  const warning = metrics.thresholds.warning * 100
  const likely = metrics.thresholds.likely * 100
  const operating = metrics.calibration?.operating_points
  return (
    <>
      <div className="threshold-bar" aria-hidden="true">
        <span className="low" style={{ width: warning + '%' }} />
        <span className="investigate" style={{ width: likely - warning + '%' }} />
        <span className="high" style={{ width: 100 - likely + '%' }} />
      </div>
      <dl className="threshold-values">
        <div>
          <dt>Low Risk</dt>
          <dd>Below {warning.toFixed(1)}</dd>
        </div>
        <div>
          <dt>Suspicious</dt>
          <dd>
            {warning.toFixed(1)} to below {likely.toFixed(1)}
          </dd>
        </div>
        <div>
          <dt>Likely Phishing</dt>
          <dd>{likely.toFixed(1)} and above</dd>
        </div>
      </dl>
      {(operating?.suspicious_or_likely || operating?.likely_only) && (
        <dl className="operating-values">
          {operating.suspicious_or_likely && (
            <div>
              <dt>Warning recall</dt>
              <dd>{percent.format(operating.suspicious_or_likely.recall)}</dd>
            </div>
          )}
          {operating.likely_only && (
            <div>
              <dt>Likely Phishing precision</dt>
              <dd>{percent.format(operating.likely_only.precision)}</dd>
            </div>
          )}
        </dl>
      )}
    </>
  )
}

export function ModelLabPage() {
  const [mode, setMode] = useState<Mode>('url')
  return (
    <div className="page-content interior-page">
      <header className="interior-heading lab-heading">
        <div>
          <h1>Model Lab</h1>
          <p>Explore measured performance and calibration for the two independent models.</p>
          <ScanMode value={mode} change={setMode} id="model-mode" />
        </div>
        <div className="lab-emblem" aria-hidden="true">
          <FlaskConical size={39} />
        </div>
      </header>
      {mode === 'url' ? <URLModelLab /> : <EmailModelLab />}
    </div>
  )
}

function URLModelLab() {
  const { state, refresh } = useResource(api.metrics)
  const metrics = state.kind === 'ready' ? state.data : undefined
  return (
    <>
      {state.kind === 'loading' && <Loading label="Loading measured model results" />}
      {state.kind === 'error' && <RequestError error={state.error} retry={refresh} />}
      {metrics && (
        <>
          <section className="metric-board" aria-labelledby="baseline-title">
            <div className="metric-board-heading">
              <h2 id="baseline-title">Held-out baseline</h2>
              <p>{integers.format(metrics.evaluation_metadata.test_rows)} PhiUSIIL URLs</p>
            </div>
            <dl className="metric-strip">
              <div>
                <dt>Precision</dt>
                <dd>{percent.format(metrics.precision)}</dd>
                <dd className="metric-desc">Share of alerts that were phishing</dd>
              </div>
              <div>
                <dt>Recall</dt>
                <dd>{percent.format(metrics.recall)}</dd>
                <dd className="metric-desc">Share of phishing URLs caught</dd>
              </div>
              <div>
                <dt>F1 score</dt>
                <dd>{metrics.f1.toFixed(3)}</dd>
                <dd className="metric-desc">Balance of precision and recall</dd>
              </div>
              <div>
                <dt>ROC-AUC</dt>
                <dd>{metrics.roc_auc?.toFixed(3) ?? 'Unavailable'}</dd>
                <dd className="metric-desc">Ranking across thresholds</dd>
              </div>
            </dl>
          </section>
          <div className="lab-layout">
            <section className="lab-panel calibration-panel" aria-labelledby="calibration-title">
              <h2 id="calibration-title">
                <FlaskConical size={21} aria-hidden="true" /> Probability calibration
              </h2>
              <p className="muted">
                Closer to the diagonal means better agreement. Lower Brier scores indicate smaller
                probability errors.
              </p>
              {metrics.calibration ? (
                <ReliabilityChart
                  curves={metrics.calibration.held_out}
                  method={metrics.calibration.method}
                />
              ) : (
                <p className="muted">Calibration measurements are unavailable.</p>
              )}
            </section>
            <div className="lab-side">
              <ConfusionMatrix metrics={metrics} />
              <section className="lab-panel threshold-panel" aria-labelledby="threshold-title">
                <h2 id="threshold-title">
                  <SlidersHorizontal size={21} aria-hidden="true" /> Risk thresholds
                </h2>
                <p className="muted">Current score cutoffs out of 100.</p>
                <Thresholds metrics={metrics} />
              </section>
            </div>
          </div>
          <section className="lab-limitations" aria-labelledby="limits-title">
            <Info size={24} aria-hidden="true" />
            <div>
              <h2 id="limits-title">What these results cover</h2>
              <p>
                PhiUSIIL has a different mix of phishing and legitimate links than everyday
                browsing. Domains were held apart during evaluation, and performance can still
                change on newer URLs or links collected elsewhere.
              </p>
              <dl className="scan-meta">
                <div>
                  <dt>Model</dt>
                  <dd>{metrics.model_version ?? 'Unavailable'}</dd>
                </div>
                <div>
                  <dt>Baseline evaluated</dt>
                  <dd>
                    <time dateTime={metrics.evaluation_metadata.evaluated_at}>
                      {formatDate(metrics.evaluation_metadata.evaluated_at)}
                    </time>
                  </dd>
                </div>
              </dl>
            </div>
          </section>
        </>
      )}
    </>
  )
}
