import type { Analysis } from '../../frontend/src/api/contracts.ts'
import { featureName, formatDate } from '../../frontend/src/format.ts'
import { validateUrl } from '../../frontend/src/urlValidation.ts'

const riskNotes = {
  'Low Risk': 'The model found fewer phishing patterns. Verify important requests independently.',
  Suspicious: 'The address has patterns worth checking. Verify the destination independently.',
  'Likely Phishing':
    'The model found strong phishing patterns. Verify the destination through a trusted source.',
}

const riskStyles = {
  'Low Risk': 'low',
  Suspicious: 'suspicious',
  'Likely Phishing': 'high',
}

export function mountPopup(
  document: Document,
  readTabUrl: () => Promise<string | undefined>,
  analyze: (url: string) => Promise<Analysis>,
) {
  function node(id: string): HTMLElement {
    const element = document.getElementById(id)
    if (!element) throw new Error('Missing popup element ' + id)
    return element
  }

  const button = node('scan')
  const buttonLabel = node('scan-label')
  const status = node('status')
  const error = node('error')
  const result = node('result')
  const reasons = node('reasons')
  const noReasons = node('no-reasons')

  function render(hostname: string, analysis: Analysis) {
    const score = analysis.risk_score.toFixed(1)
    const category = analysis.risk_category
    result.dataset.risk = riskStyles[category]
    node('hostname').textContent = hostname
    node('risk').textContent = category
    node('score').textContent = score
    node('meter').setAttribute('value', String(analysis.risk_score))
    node('risk-note').textContent = riskNotes[category]
    node('model').textContent = analysis.model_version ?? 'Unavailable'
    node('scanned').textContent = analysis.timestamp
      ? formatDate(analysis.timestamp)
      : 'Unavailable'

    const details = analysis.explanations ?? []
    const contributions = analysis.top_contributing_features ?? []
    reasons.replaceChildren()
    for (let index = 0; index < Math.max(details.length, contributions.length); index++) {
      const item = document.createElement('li')
      const contribution = contributions[index]
      if (contribution) {
        const heading = document.createElement('div')
        heading.className = 'reason-heading'
        const title = document.createElement('strong')
        title.textContent = featureName(contribution.feature)
        const direction = document.createElement('span')
        direction.className = contribution.direction === 'increases_risk' ? 'raises' : 'lowers'
        direction.textContent =
          contribution.direction === 'increases_risk' ? 'Raises risk' : 'Lowers risk'
        heading.append(title, direction)
        item.append(heading)
      }
      const detail = details[index]
      if (detail) {
        const text = document.createElement('p')
        text.textContent = detail
        item.append(text)
      }
      reasons.append(item)
    }
    noReasons.hidden = reasons.childElementCount > 0
    result.hidden = false
    status.textContent = category + '. ' + score + ' out of 100.'
  }

  async function scan() {
    if (button.getAttribute('aria-disabled') === 'true') return
    button.setAttribute('aria-disabled', 'true')
    buttonLabel.textContent = 'Analyzing…'
    status.textContent = 'Analyzing the current tab.'
    error.hidden = true
    result.hidden = true
    try {
      const url = await readTabUrl().catch(() => undefined)
      if (!url || !/^https?:\/\//i.test(url)) {
        throw new Error(
          'This tab has no accessible address. Switch to an HTTP or HTTPS page and try again.',
        )
      }
      const invalid = validateUrl(url)
      if (invalid) throw new Error(invalid)
      render(new URL(url).hostname, await analyze(url))
      buttonLabel.textContent = 'Analyze again'
    } catch (cause) {
      status.textContent = ''
      error.textContent =
        cause instanceof Error ? cause.message : 'The scan could not finish. Try again.'
      error.hidden = false
      buttonLabel.textContent = 'Try again'
    } finally {
      button.setAttribute('aria-disabled', 'false')
    }
  }

  button.addEventListener('click', () => void scan())
}
