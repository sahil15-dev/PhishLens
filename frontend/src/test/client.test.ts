import { describe, expect, it, vi } from 'vitest'
import { createApi } from '../api/client'
import { validateUrl } from '../urlValidation'
import { json } from './fixtures'

describe('Local API client', () => {
  it('rejects a remote API URL before sending any request', async () => {
    const fetcher = vi.fn()
    vi.stubGlobal('fetch', fetcher)
    await expect(
      createApi('https://example.org').analyze('https://example.com'),
    ).rejects.toMatchObject({
      code: 'invalid_api_config',
    })
    expect(fetcher).not.toHaveBeenCalled()
  })

  it('distinguishes network failures from unexpected response shapes', async () => {
    const fetcher = vi
      .fn()
      .mockRejectedValueOnce(new TypeError('unavailable'))
      .mockResolvedValueOnce(json({ score: 44 }))
    vi.stubGlobal('fetch', fetcher)
    const api = createApi()
    await expect(api.health()).rejects.toMatchObject({ code: 'api_unreachable' })
    await expect(api.analyze('https://example.com')).rejects.toMatchObject({
      code: 'invalid_response',
    })
    expect(fetcher.mock.calls[1]?.[1]).toMatchObject({ redirect: 'error', credentials: 'omit' })
  })

  it('includes the server-provided retry interval for rate limiting', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          json(
            { error: { code: 'rate_limited', message: 'limit' } },
            { status: 429, headers: { 'Retry-After': '12' } },
          ),
        ),
    )
    await expect(createApi().metrics()).rejects.toMatchObject({
      status: 429,
      message: expect.stringContaining('12 seconds'),
    })
  })

  it('handles server errors with a generic message', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          json(
            { error: { code: 'internal_error', message: 'do not expose this detail' } },
            { status: 500 },
          ),
        ),
    )
    await expect(createApi().health()).rejects.toMatchObject({
      status: 500,
      message: expect.stringContaining('couldn’t complete this request'),
    })
  })

  it('cuts off slow requests without retrying them', async () => {
    const fetcher = vi.fn(
      (_url: string, options: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          const signal = options.signal
          if (signal?.aborted) reject(signal.reason)
          else signal?.addEventListener('abort', () => reject(signal.reason), { once: true })
        }),
    )
    vi.stubGlobal('fetch', fetcher)
    await expect(createApi(undefined, 10).analyze('https://example.com')).rejects.toMatchObject({
      code: 'request_timeout',
    })
    expect(fetcher).toHaveBeenCalledTimes(1)
  })
})

describe('URL validation', () => {
  it.each([
    '',
    'javascript:alert(1)',
    'http:///example.org',
    'https://example.com/a b',
    'https://example.com/%ZZ',
    'https://example.com/' + 'x'.repeat(8192),
  ])('rejects malformed or oversized URL %#', (value) => expect(validateUrl(value)).toBeDefined())

  it.each(['https://example.com', 'HTTP://192.0.2.1/test?q=a%2Fb'])(
    'accepts lexical HTTP(S) URL %#',
    (value) => expect(validateUrl(value)).toBeUndefined(),
  )
})
