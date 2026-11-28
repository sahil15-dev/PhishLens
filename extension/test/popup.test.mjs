import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { test } from 'node:test'
import { setImmediate } from 'node:timers/promises'
import { fileURLToPath, URL } from 'node:url'
import { build } from '../../frontend/node_modules/vite/dist/node/index.js'
import { analyzeUrl, ENDPOINT } from '../src/api.ts'
import { mountPopup } from '../src/popup.ts'

const requireFromFrontend = createRequire(new URL('../../frontend/package.json', import.meta.url))
const { JSDOM } = requireFromFrontend('jsdom')
const markup = await readFile(new URL('../popup.html', import.meta.url), 'utf8')
const tabUrl = 'https://example.test/account?sample=42'
const fixture = {
  scan_id: 'fixture',
  risk_score: 62.125,
  risk_category: 'Suspicious',
  top_contributing_features: [
    { feature: 'host_depth', direction: 'increases_risk', log_odds: 0.75 },
    { feature: 'uses_https', direction: 'decreases_risk', log_odds: -1.25 },
  ],
  explanations: ['Multiple hostname labels raised risk.', 'HTTPS lowered the model score.'],
  model_version: 'fixture-model',
  timestamp: '2026-11-28T00:00:00Z',
}

function openPopup(t, readTab, analyze) {
  const { window } = new JSDOM(markup)
  t.after(() => window.close())
  mountPopup(window.document, readTab, analyze)
  return (id) => window.document.getElementById(id)
}

test('opening the popup reads no tab and sends no request', async (t) => {
  const read = t.mock.fn(async () => tabUrl)
  const send = t.mock.fn(async () => fixture)
  const node = openPopup(t, read, send)
  await setImmediate()
  assert.equal(read.mock.callCount(), 0)
  assert.equal(send.mock.callCount(), 0)
  assert.equal(node('result').hidden, true)
})

test('one click queries the tab once, shows progress, and renders the server result', async (t) => {
  const read = t.mock.fn(async () => tabUrl)
  const pending = Promise.withResolvers()
  const send = t.mock.fn(() => pending.promise)
  const node = openPopup(t, read, send)
  node('scan').click()
  node('scan').click()
  assert.match(node('status').textContent, /Analyzing/)
  assert.equal(node('scan').getAttribute('aria-disabled'), 'true')
  await setImmediate()
  assert.equal(read.mock.callCount(), 1)
  assert.deepEqual(send.mock.calls[0].arguments, [tabUrl])
  pending.resolve(fixture)
  await setImmediate()
  assert.equal(node('result').hidden, false)
  assert.equal(node('hostname').textContent, 'example.test')
  assert.equal(node('score').textContent, '62.1')
  assert.equal(node('meter').getAttribute('value'), '62.125')
  assert.equal(node('risk').textContent, 'Suspicious')
  assert.equal(node('result').dataset.risk, 'suspicious')
  assert.match(node('reasons').textContent, /Hostname labelsRaises risk/)
  assert.match(node('reasons').textContent, /Lowers riskHTTPS lowered/)
  assert.equal(node('model').textContent, 'fixture-model')
  assert.match(node('scanned').textContent, /UTC$/)
  assert.equal(node('scan').getAttribute('aria-disabled'), 'false')
})

for (const address of [
  undefined,
  'chrome://settings/',
  'file:///local.txt',
  'https://test.invalid/%x',
]) {
  test('unsupported tab stays local: ' + address, async (t) => {
    const send = t.mock.fn(async () => fixture)
    const node = openPopup(t, async () => address, send)
    node('scan').click()
    await setImmediate()
    assert.equal(node('error').hidden, false)
    assert.match(node('error').textContent, /HTTP or HTTPS/)
    assert.equal(node('result').hidden, true)
    assert.equal(send.mock.callCount(), 0)
  })
}

test('failed requests allow another explicit scan and explanations remain text', async (t) => {
  let current = 'https://first.example.test/'
  const payload = '<img src="https://example.test/marker" />'
  const send = t.mock.fn(async () => {
    if (current.includes('first')) throw new Error('The local API is unavailable.')
    return { ...fixture, explanations: [payload], top_contributing_features: [] }
  })
  const node = openPopup(t, async () => current, send)
  node('scan').click()
  await setImmediate()
  assert.match(node('error').textContent, /unavailable/)
  assert.equal(node('scan-label').textContent, 'Try again')
  current = 'https://second.example.test/'
  node('scan').click()
  await setImmediate()
  assert.equal(node('error').hidden, true)
  assert.equal(node('hostname').textContent, 'second.example.test')
  assert.equal(node('reasons').textContent, payload)
  assert.equal(node('reasons').querySelector('img'), null)
  assert.deepEqual(send.mock.calls[1].arguments, [current])
})

test('client posts only to the fixed loopback endpoint and refuses redirects', async (t) => {
  const request = t.mock.fn(async () => globalThis.Response.json(fixture))
  const result = await analyzeUrl(tabUrl, request)
  const [endpoint, options] = request.mock.calls[0].arguments
  assert.equal(endpoint, ENDPOINT)
  assert.equal(endpoint, 'http://127.0.0.1:8000/analyze/url')
  assert.equal(options.method, 'POST')
  assert.deepEqual(JSON.parse(options.body), { url: tabUrl })
  assert.equal(options.redirect, 'error')
  assert.equal(options.credentials, 'omit')
  assert.equal(options.cache, 'no-store')
  assert.equal(options.referrerPolicy, 'no-referrer')
  assert.equal(result.risk_score, fixture.risk_score)
})

test('client distinguishes network, timeout, and malformed results', async () => {
  const unavailable = async () => {
    throw new Error('Network failure')
  }
  await assert.rejects(analyzeUrl(tabUrl, unavailable), /Start FastAPI/)
  await assert.rejects(
    analyzeUrl(tabUrl, unavailable, globalThis.AbortSignal.abort()),
    /took too long/,
  )
  await assert.rejects(
    analyzeUrl(tabUrl, async () => globalThis.Response.json({ ...fixture, risk_score: 101 })),
    /unexpected result/,
  )
})

for (const [status, code, hint] of [
  [403, 'origin_not_allowed', /PHISHLENS_EXTENSION_ORIGIN/],
  [422, 'invalid_url', /could not analyze/],
  [429, 'rate_limit', /busy/],
  [503, 'model_unavailable', /model is unavailable/],
  [503, 'history_unavailable', /history database is unavailable/],
]) {
  test('client handles ' + code, async () => {
    await assert.rejects(
      analyzeUrl(tabUrl, async () =>
        globalThis.Response.json({ error: { code, message: 'fixture' } }, { status }),
      ),
      hint,
    )
  })
}

test('manifest grants only activeTab and the local HTTP host', async () => {
  const manifest = JSON.parse(
    await readFile(new URL('../public/manifest.json', import.meta.url), 'utf8'),
  )
  assert.equal(manifest.manifest_version, 3)
  assert.deepEqual(manifest.permissions, ['activeTab'])
  assert.deepEqual(manifest.host_permissions, ['http://127.0.0.1/*'])
  assert.equal(manifest.action.default_popup, 'popup.html')
  for (const capability of [
    'background',
    'content_scripts',
    'optional_permissions',
    'externally_connectable',
    'web_accessible_resources',
  ]) {
    assert.equal(Object.hasOwn(manifest, capability), false)
  }
  assert.match(
    manifest.content_security_policy.extension_pages,
    /connect-src http:\/\/127\.0\.0\.1:8000;/,
  )
  for (const icon of Object.values(manifest.icons)) {
    const bytes = await readFile(new URL('../public/' + icon, import.meta.url))
    assert.equal(bytes.toString('hex', 0, 8), '89504e470d0a1a0a')
  }
})

test('the risk badge uses each classification returned by the backend', async (t) => {
  let category = 'Low Risk'
  const node = openPopup(
    t,
    async () => tabUrl,
    async () => ({
      ...fixture,
      risk_category: category,
    }),
  )
  for (const [label, state] of [
    ['Low Risk', 'low'],
    ['Suspicious', 'suspicious'],
    ['Likely Phishing', 'high'],
  ]) {
    category = label
    node('scan').click()
    await setImmediate()
    assert.equal(node('risk').textContent, label)
    assert.equal(node('result').dataset.risk, state)
  }
})

test('packaged fonts comply with the extension content security policy', async () => {
  const result = await build({
    root: fileURLToPath(new URL('../', import.meta.url)),
    logLevel: 'silent',
    build: { write: false, copyPublicDir: false },
  })
  const outputs = (Array.isArray(result) ? result : [result]).flatMap((chunk) => chunk.output)
  const css = outputs.find((asset) => asset.fileName.endsWith('.css'))
  assert.ok(css, 'The popup stylesheet is packaged')
  assert.ok(outputs.some((asset) => asset.fileName.endsWith('.woff2')))
  assert.doesNotMatch(String(css.source), /data:font\//)
})
