import './schema-mode.ts'
import { analysisSchema, errorSchema } from '../../frontend/src/api/contracts.ts'
import type { Analysis } from '../../frontend/src/api/contracts.ts'

export const ENDPOINT = 'http://127.0.0.1:8000/analyze/url'
const TIMEOUT = 'The local API took too long to respond. Try again when it is ready.'

export async function analyzeUrl(
  url: string,
  request: typeof fetch = fetch,
  deadline = AbortSignal.timeout(12_000),
): Promise<Analysis> {
  let response: Response
  let payload: unknown
  try {
    response = await request(ENDPOINT, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
      redirect: 'error',
      credentials: 'omit',
      cache: 'no-store',
      referrerPolicy: 'no-referrer',
      signal: deadline,
    })
    payload = await response.json().catch(() => null)
  } catch {
    throw new Error(deadline.aborted ? TIMEOUT : 'Start FastAPI on 127.0.0.1:8000 and try again.')
  }
  if (deadline.aborted) {
    throw new Error(TIMEOUT)
  }
  if (!response.ok) {
    const error = errorSchema.safeParse(payload)
    const code = error.success ? error.data.error.code : undefined
    if (response.status === 403 && code === 'origin_not_allowed') {
      throw new Error(
        'This extension is not authorized. Set PHISHLENS_EXTENSION_ORIGIN and restart the API.',
      )
    }
    if (response.status === 429) {
      throw new Error('The local API is busy. Wait a moment before trying again.')
    }
    if (code === 'invalid_url' || response.status === 422) {
      throw new Error('The local model could not analyze this address.')
    }
    if (code === 'model_unavailable') {
      throw new Error(
        'The local URL model is unavailable. Check its saved artifact and restart FastAPI.',
      )
    }
    if (code === 'history_unavailable') {
      throw new Error('The local history database is unavailable. Check FastAPI and try again.')
    }
    throw new Error('The local API could not finish this scan. Check that FastAPI is ready.')
  }
  const result = analysisSchema.safeParse(payload)
  if (!result.success) {
    throw new Error(
      'The local API returned an unexpected result. Check the PhishLens backend version.',
    )
  }
  return result.data
}
