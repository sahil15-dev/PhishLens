import { ArrowDownRight, ArrowUpRight, Fingerprint } from 'lucide-react'
import type { CSSProperties } from 'react'
import type { Analysis } from '../api/contracts'
import { featureName, formatDate } from '../format'
import { RiskBadge, riskTone } from './RiskBadge'

const readings = {
  'Low Risk':
    'The URL has fewer of the patterns this model associates with phishing. A low score still leaves some risk.',
  Suspicious:
    'This URL has patterns worth investigating. Verify the sender or destination before continuing.',
  'Likely Phishing':
    'The URL closely matches patterns the model learned from phishing examples. Verify the destination through a trusted source.',
}

const emailReadings = {
  'Low Risk':
    'The message text has fewer of the patterns the email model associates with phishing. Verify important requests independently.',
  Suspicious:
    'Some wording resembles the phishing examples. Verify the request through a separate trusted channel.',
  'Likely Phishing':
    'The text closely matches phishing patterns in the email benchmark. Treat the request with caution.',
}

export function RiskResult({
  result,
  kind = 'url',
}: {
  result: Omit<Analysis, 'scan_id'>
  kind?: 'url' | 'email'
}) {
  const label = kind === 'email' ? 'Experimental email risk' : 'Calibrated phishing risk'
  const score = result.risk_score.toFixed(1)
  const contributions = result.top_contributing_features ?? []
  const explanations = result.explanations ?? []
  const scale = Math.max(1, ...contributions.map((item) => Math.abs(item.log_odds)))
  return (
    <div className="risk-result">
      <div className={'risk-overview ' + riskTone(result.risk_category)}>
        <div
          className="risk-gauge"
          role="img"
          aria-label={label + ' ' + score + ' out of 100'}
          style={{ '--gauge-score': result.risk_score + '%' } as CSSProperties}
        >
          <div aria-hidden="true">
            <strong>{score}</strong>
            <span>out of 100</span>
          </div>
        </div>
        <div className="risk-reading">
          <RiskBadge category={result.risk_category} />
          <h3>{label}</h3>
          <p>{(kind === 'email' ? emailReadings : readings)[result.risk_category]}</p>
        </div>
      </div>
      <div className="risk-reasons">
        <h3>
          <Fingerprint size={20} aria-hidden="true" /> What shaped this score
        </h3>
        {explanations.length || contributions.length ? (
          <ul className="reason-list">
            {Array.from(
              { length: Math.max(explanations.length, contributions.length) },
              (_, index) => {
                const item = contributions[index]
                const up = item?.direction === 'increases_risk'
                return (
                  <li key={index}>
                    {item && (
                      <div className="reason-heading">
                        <span>{featureName(item.feature)}</span>
                        <span className={up ? 'factor-up' : 'factor-down'}>
                          {up ? (
                            <ArrowUpRight size={15} aria-hidden="true" />
                          ) : (
                            <ArrowDownRight size={15} aria-hidden="true" />
                          )}
                          {up ? 'Raises risk' : 'Lowers risk'} · {item.log_odds > 0 ? '+' : ''}
                          {item.log_odds.toFixed(2)}
                        </span>
                      </div>
                    )}
                    {item && (
                      <div
                        className={'feature-bar ' + (up ? 'factor-up' : 'factor-down')}
                        aria-hidden="true"
                      >
                        <span style={{ width: (100 * Math.abs(item.log_odds)) / scale + '%' }} />
                      </div>
                    )}
                    {explanations[index] && <p>{explanations[index]}</p>}
                  </li>
                )
              },
            )}
          </ul>
        ) : (
          <p className="muted">The API provided no explanation for this scan.</p>
        )}
        {contributions.length > 0 && (
          <p className="meta-note">Signed contributions are on the model’s log-odds scale.</p>
        )}
      </div>
      <dl className="scan-meta">
        <div>
          <dt>Model</dt>
          <dd>{result.model_version ?? 'Unavailable'}</dd>
        </div>
        <div>
          <dt>Analyzed</dt>
          <dd>
            {result.timestamp ? (
              <time dateTime={result.timestamp}>{formatDate(result.timestamp)}</time>
            ) : (
              'Unavailable'
            )}
          </dd>
        </div>
      </dl>
    </div>
  )
}
