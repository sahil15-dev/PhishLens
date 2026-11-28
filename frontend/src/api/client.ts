import type { ZodType } from 'zod'
import {
  analysisSchema,
  deletionSchema,
  emailAnalysisSchema,
  emailMetricsSchema,
  errorSchema,
  healthSchema,
  historySchema,
  metricsSchema,
} from './contracts'
import type { HistoryFilters } from './contracts'

const defaultBase = 'http://127.0.0.1:8000'

export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status?: number,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

function localBase(value: string): string {
  try {
    const url = new URL(value)
    if (
      ['localhost', '127.0.0.1', '[::1]'].includes(url.hostname) &&
      /^https?:$/.test(url.protocol) &&
      url.pathname === '/' &&
      !url.username &&
      !url.password &&
      !url.search &&
      !url.hash &&
      value !== '' &&
      !value.includes('\\')
    ) {
      return url.origin
    }
  } catch {
    // The configured base must be a valid local origin.
  }
  throw new ApiError('Configure the frontend with a loopback API URL.', 'invalid_api_config')
}

function httpError(response: Response, payload: unknown): ApiError {
  const parsed = errorSchema.safeParse(payload)
  const code = parsed.success ? parsed.data.error.code : 'http_error'
  const status = response.status
  if (status === 429) {
    const retry = Number(response.headers.get('Retry-After'))
    const hint =
      Number.isInteger(retry) && retry > 0
        ? ' Try again in ' + retry + ' seconds.'
        : ' Try again shortly.'
    return new ApiError('The local API is receiving requests too quickly.' + hint, code, status)
  }
  const known: Record<string, string> = {
    invalid_email: 'Enter a message body with text the model can analyze.',
    email_model_unavailable:
      'The offline email model is unavailable. Generate its artifact and restart the API.',
    email_metrics_unavailable: 'Saved email evaluation metrics are unavailable.',
    invalid_url: 'This URL format isn’t supported. Enter a complete HTTP or HTTPS link.',
    invalid_request: 'The local API rejected these inputs. Check the fields and try again.',
    body_too_large: 'This request exceeds the local API’s size limit.',
    body_timeout: 'The local API timed out while receiving the request.',
    model_unavailable:
      'The offline model is unavailable. Check the model artifacts and restart the local API.',
    history_unavailable: 'The local history database is unavailable.',
    metrics_unavailable: 'Saved evaluation metrics are currently unavailable.',
    origin_not_allowed:
      'The local API blocked this browser origin. Check the backend’s CORS settings.',
  }
  return new ApiError(
    known[code] ?? 'The local API couldn’t complete this request. Check the service and try again.',
    code,
    status,
  )
}

export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : 'Something went wrong. Try again.'
}

export function createApi(
  base = import.meta.env.VITE_PHISHLENS_API_URL ?? defaultBase,
  timeout = 12_000,
) {
  async function request<T>(
    path: string,
    schema: ZodType<T>,
    init: RequestInit = {},
    signal?: AbortSignal,
  ): Promise<T> {
    const endpoint = localBase(base) + path
    const deadline = AbortSignal.timeout(timeout)
    const combined = signal ? AbortSignal.any([signal, deadline]) : deadline
    try {
      const response = await fetch(endpoint, {
        ...init,
        signal: combined,
        redirect: 'error',
        credentials: 'omit',
        cache: 'no-store',
      })
      const payload: unknown = await response.json().catch(() => null)
      if (combined.aborted) throw combined.reason
      if (!response.ok) throw httpError(response, payload)
      const result = schema.safeParse(payload)
      if (!result.success) {
        throw new ApiError(
          'The API returned an unexpected response. Confirm the installed backend version.',
          'invalid_response',
        )
      }
      return result.data
    } catch (error) {
      if (signal?.aborted) throw error
      if (deadline.aborted) {
        throw new ApiError(
          'The local API took too long to respond. Try again when it is ready.',
          'request_timeout',
        )
      }
      if (error instanceof ApiError) throw error
      throw new ApiError(
        'Couldn’t reach the local API. Check that FastAPI is running and this browser origin is allowed.',
        'api_unreachable',
      )
    }
  }

  return {
    health: (signal?: AbortSignal) => request('/health', healthSchema, {}, signal),
    analyze: (url: string, signal?: AbortSignal) =>
      request(
        '/analyze/url',
        analysisSchema,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ url }),
        },
        signal,
      ),
    history: (page: number, pageSize: number, filters: HistoryFilters, signal?: AbortSignal) => {
      const query = new URLSearchParams({ page: String(page), page_size: String(pageSize) })
      if (filters.risk) query.set('risk_category', filters.risk)
      if (filters.startDate) query.set('start_date', filters.startDate)
      if (filters.endDate) query.set('end_date', filters.endDate)
      return request('/history?' + query.toString(), historySchema, {}, signal)
    },
    clearHistory: (signal?: AbortSignal) =>
      request('/history', deletionSchema, { method: 'DELETE' }, signal),
    analyzeEmail: (
      fields: { subject: string; sender?: string; body: string },
      signal?: AbortSignal,
    ) =>
      request(
        '/analyze/email',
        emailAnalysisSchema,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(fields),
        },
        signal,
      ),
    emailMetrics: (signal?: AbortSignal) =>
      request('/model/metrics/email', emailMetricsSchema, {}, signal),
    metrics: (signal?: AbortSignal) => request('/model/metrics', metricsSchema, {}, signal),
  }
}

export const api = createApi()
