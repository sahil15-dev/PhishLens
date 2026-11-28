import { CircleCheck, ShieldAlert, TriangleAlert } from 'lucide-react'
import type { RiskCategory } from '../api/contracts'

const riskStyles = {
  'Low Risk': { tone: 'low', Icon: CircleCheck },
  Suspicious: { tone: 'investigate', Icon: TriangleAlert },
  'Likely Phishing': { tone: 'high', Icon: ShieldAlert },
} as const

export function riskTone(category: RiskCategory) {
  return riskStyles[category].tone
}

export function RiskBadge({ category }: { category: RiskCategory }) {
  const { tone, Icon } = riskStyles[category]
  return (
    <span className={'risk-badge ' + tone}>
      <Icon size={16} aria-hidden="true" />
      {category}
    </span>
  )
}
