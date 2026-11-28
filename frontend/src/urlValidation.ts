export function validateUrl(value: string): string | undefined {
  if (!value) return 'Enter a URL to analyze.'
  if (value.length > 8192 && Array.from(value).length > 8192) {
    return 'Use a URL of 8,192 characters or fewer.'
  }
  if (
    !/^https?:\/\/[^/?#]+/i.test(value) ||
    /\s|\\|%(?![0-9a-f]{2})/i.test(value) ||
    Array.from(value).some(
      (character) => character.charCodeAt(0) < 32 || character.charCodeAt(0) === 127,
    )
  ) {
    return 'Enter a complete HTTP or HTTPS URL without spaces or invalid escapes.'
  }
  try {
    const url = new URL(value)
    if (url.hostname) return undefined
  } catch {
    // URL parsing is lexical and does not make a request.
  }
  return 'Enter a complete HTTP or HTTPS URL with a valid hostname.'
}
