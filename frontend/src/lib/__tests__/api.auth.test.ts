import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, getToken, hasSessionHint, restoreSession, setToken } from '../api'

const jsonResponse = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })

describe('api auth & token lifecycle', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    setToken(null)
    localStorage.clear()
  })

  it('keeps the access token in memory and clears the session hint on setToken(null)', () => {
    setToken('mem-access-token')
    expect(getToken()).toBe('mem-access-token')
    expect(hasSessionHint()).toBe(true)

    localStorage.removeItem('brandcourt-token')
    expect(getToken()).toBe('mem-access-token')

    setToken(null)
    expect(getToken()).toBeNull()
    expect(hasSessionHint()).toBe(false)
    expect(localStorage.getItem('brandcourt-session')).toBeNull()
  })

  it('triggers one refresh on 401 and retries the failed request once', async () => {
    setToken('expired-token')

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ detail: 'Expired' }, 401))
      .mockResolvedValueOnce(jsonResponse({ access_token: 'fresh-token' }, 200))
      .mockResolvedValueOnce(jsonResponse({ items: ['ok'] }, 200))
    vi.stubGlobal('fetch', fetchMock)

    const result = await api<{ items: string[] }>('/content')
    expect(result).toEqual({ items: ['ok'] })
    expect(fetchMock).toHaveBeenCalledTimes(3)

    const [refreshUrl, refreshInit] = fetchMock.mock.calls[1] as [string, RequestInit]
    expect(refreshUrl).toContain('/auth/refresh')
    expect(refreshInit.method).toBe('POST')
    expect(refreshInit.credentials).toBe('include')
    expect((refreshInit.headers as Record<string, string>)['X-BrandCourt-CSRF']).toBe('1')

    const [retryUrl, retryInit] = fetchMock.mock.calls[2] as [string, RequestInit]
    expect(retryUrl).toContain('/content')
    expect(new Headers(retryInit.headers).get('Authorization')).toBe('Bearer fresh-token')
  })

  it('shares a single refresh request when multiple calls fail with 401 together', async () => {
    setToken('expired-token')

    let releaseRefresh!: (res: Response) => void
    const pendingRefresh = new Promise<Response>((resolve) => {
      releaseRefresh = resolve
    })

    let refreshCount = 0
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input)
      if (url.endsWith('/auth/refresh')) {
        refreshCount += 1
        return pendingRefresh
      }
      const auth = new Headers(init?.headers).get('Authorization')
      if (auth === 'Bearer shared-fresh-token') {
        return Promise.resolve(jsonResponse({ ok: true, path: url }, 200))
      }
      return Promise.resolve(jsonResponse({ detail: 'Expired' }, 401))
    })
    vi.stubGlobal('fetch', fetchMock)

    const calls = Promise.all([
      api<{ ok: boolean; path: string }>('/content'),
      api<{ ok: boolean; path: string }>('/rules'),
      api<{ ok: boolean; path: string }>('/facts'),
    ])

    await vi.waitFor(() => {
      expect(refreshCount).toBe(1)
    })
    releaseRefresh(jsonResponse({ access_token: 'shared-fresh-token' }, 200))

    const results = await calls
    expect(refreshCount).toBe(1)
    expect(results.map((item) => item.ok)).toEqual([true, true, true])
    expect(getToken()).toBe('shared-fresh-token')
  })

  it('does not attempt refresh without a session hint', async () => {
    setToken(null)
    expect(hasSessionHint()).toBe(false)

    const fetchMock = vi.fn().mockResolvedValue(jsonResponse({ detail: 'Unauthorized' }, 401))
    vi.stubGlobal('fetch', fetchMock)

    expect(await restoreSession()).toBe(false)
    expect(fetchMock).not.toHaveBeenCalled()

    await expect(api('/content')).rejects.toThrow('Unauthorized')
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(String(fetchMock.mock.calls[0][0])).toContain('/content')
  })
})
