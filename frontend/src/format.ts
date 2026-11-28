const dates = new Intl.DateTimeFormat('en', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'UTC',
})
export const integers = new Intl.NumberFormat('en')
export const percent = new Intl.NumberFormat('en', {
  style: 'percent',
  minimumFractionDigits: 1,
  maximumFractionDigits: 2,
})

export function formatDate(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? 'Time unavailable' : dates.format(date) + ' UTC'
}

const featureNames: Record<string, string> = {
  uses_https: 'Connection scheme',
  host_depth: 'Hostname labels',
  path_depth: 'Path depth',
  digit_count: 'Digits in URL',
  host_length: 'Hostname length',
  tld: 'Domain ending',
  is_ip: 'IP address',
  url_length: 'URL length',
  has_punycode: 'Punycode',
  has_at: 'At symbol',
  entropy: 'Character entropy',
}

export function featureName(key: string) {
  if (key.startsWith('keyword_')) return 'Keyword: ' + key.slice('keyword_'.length)
  const label = key.replaceAll('_', ' ')
  return (
    (Object.hasOwn(featureNames, key) ? featureNames[key] : undefined) ??
    label.charAt(0).toUpperCase() + label.slice(1)
  )
}
