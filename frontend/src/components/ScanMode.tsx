import { Link2, Mail } from 'lucide-react'

export type Mode = 'url' | 'email'

export function ScanMode({
  value,
  change,
  id,
}: {
  value: Mode
  change: (mode: Mode) => void
  id: string
}) {
  return (
    <fieldset className="scan-mode">
      <legend className="sr-only">{id === 'scan-mode' ? 'Analysis mode' : 'Model family'}</legend>
      <label>
        <input type="radio" name={id} checked={value === 'url'} onChange={() => change('url')} />
        <span>
          <Link2 size={16} aria-hidden="true" /> URL
        </span>
      </label>
      <label>
        <input
          type="radio"
          name={id}
          checked={value === 'email'}
          onChange={() => change('email')}
        />
        <span>
          <Mail size={16} aria-hidden="true" /> Email
        </span>
      </label>
    </fieldset>
  )
}
