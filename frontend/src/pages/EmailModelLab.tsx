import { Info } from 'lucide-react'
import { api } from '../api/client'
import type { EmailEvaluation } from '../api/contracts'
import { Loading, RequestError } from '../components/Feedback'
import { ReliabilityChart } from '../components/ReliabilityChart'
import { integers, percent } from '../format'
import { useResource } from '../hooks/useResource'

function Results({ heading, result }: { heading: string; result: EmailEvaluation }) {
  const { likely_only: point } = result
  return (
    <section className="lab-panel">
      <h2>{heading}</h2>
      <p className="muted">{integers.format(result.rows)} messages · Likely Phishing cutoff</p>
      <dl className="operating-values">
        <div>
          <dt>Precision</dt>
          <dd>{percent.format(point.precision)}</dd>
        </div>
        <div>
          <dt>Recall</dt>
          <dd>{percent.format(point.recall)}</dd>
        </div>
        <div>
          <dt>F1</dt>
          <dd>{point.f1.toFixed(4)}</dd>
        </div>
        <div>
          <dt>ROC-AUC</dt>
          <dd>{point.roc_auc.toFixed(3)}</dd>
        </div>
      </dl>
      <table className="confusion-matrix">
        <caption className="sr-only">{heading} confusion matrix</caption>
        <thead>
          <tr>
            <th scope="col">Actual / predicted</th>
            <th scope="col">Legitimate</th>
            <th scope="col">Phishing</th>
          </tr>
        </thead>
        <tbody>
          <tr>
            <th scope="row">Legitimate</th>
            <td className="matrix-match">{integers.format(point.true_negatives)}</td>
            <td className="matrix-miss">{integers.format(point.false_positives)}</td>
          </tr>
          <tr>
            <th scope="row">Phishing</th>
            <td className="matrix-miss">{integers.format(point.false_negatives)}</td>
            <td className="matrix-match">{integers.format(point.true_positives)}</td>
          </tr>
        </tbody>
      </table>
      <p className="meta-note">
        Warning recall {percent.format(result.suspicious_or_likely.recall)} · Brier{' '}
        {result.raw.brier.toFixed(4)} raw / {result.calibrated.brier.toFixed(4)} calibrated
      </p>
    </section>
  )
}

export function EmailModelLab() {
  const { state, refresh } = useResource(api.emailMetrics)
  if (state.kind === 'loading') return <Loading label="Loading measured email results" />
  if (state.kind === 'error') return <RequestError error={state.error} retry={refresh} />
  const { held_out, transfer, thresholds, model_version } = state.data
  return (
    <>
      <section className="lab-limitations" aria-labelledby="email-limits-title">
        <Info size={24} aria-hidden="true" />
        <div>
          <h2 id="email-limits-title">Experimental email model</h2>
          <p>
            F1 was {held_out.likely_only.f1.toFixed(4)} on the synthetic FERB holdout and{' '}
            {transfer.likely_only.f1.toFixed(4)} on the separate synthetic transfer benchmark. On
            transfer, calibration{' '}
            {transfer.calibrated.brier > transfer.raw.brier ? 'worsened' : 'changed'} Brier score
            from {transfer.raw.brier.toFixed(4)} to {transfer.calibrated.brier.toFixed(4)} (lower is
            better). Performance on real inboxes remains unverified.
          </p>
        </div>
      </section>
      <div className="lab-layout">
        <Results heading="FERB held-out test" result={held_out} />
        <Results heading="Phishing Validation Emails v3 (synthetic transfer)" result={transfer} />
      </div>
      <div className="lab-layout">
        <section className="lab-panel">
          <h2>Calibration on the FERB holdout</h2>
          <ReliabilityChart
            curves={{ raw: held_out.raw, sigmoid: held_out.calibrated }}
            method="sigmoid"
          />
        </section>
        <section className="lab-panel">
          <h2>Email risk thresholds</h2>
          <dl className="operating-values">
            <div>
              <dt>Suspicious from</dt>
              <dd>{(thresholds.warning * 100).toFixed(1)} / 100</dd>
            </div>
            <div>
              <dt>Likely Phishing from</dt>
              <dd>{(thresholds.likely * 100).toFixed(1)} / 100</dd>
            </div>
          </dl>
          <p className="muted">
            These thresholds were selected using a FERB development split. Their reliability on real
            inboxes remains unknown.
          </p>
          <p className="meta-note">{model_version}</p>
        </section>
      </div>
    </>
  )
}
