import {
  ArrowRight,
  ArrowUpRight,
  Fingerprint,
  Link2,
  LoaderCircle,
  LockKeyhole,
  ScanLine,
  Sparkles,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { api } from '../api/client'
import type { Analysis } from '../api/contracts'
import { RequestError } from '../components/Feedback'
import { PrismArt } from '../components/PrismArt'
import { ScanMode } from '../components/ScanMode'
import type { Mode } from '../components/ScanMode'
import { EmailScanner } from './EmailScanner'
import { RiskResult } from '../components/RiskResult'
import { validateUrl } from '../urlValidation'

type ScanState =
  | { kind: 'empty' }
  | { kind: 'loading' }
  | { kind: 'error'; error: unknown }
  | { kind: 'ready'; result: Analysis }

export function ScannerPage() {
  const [mode, setMode] = useState<Mode>('url')
  const [input, setInput] = useState('')
  const [validation, setValidation] = useState<string>()
  const [state, setState] = useState<ScanState>({ kind: 'empty' })
  const field = useRef<HTMLInputElement>(null)
  const active = useRef<AbortController | null>(null)

  useEffect(() => () => active.current?.abort(), [])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (active.current) return
    const url = input.trim()
    const issue = validateUrl(url)
    setValidation(issue)
    if (issue) {
      field.current?.focus()
      return
    }
    const controller = new AbortController()
    active.current = controller
    setState({ kind: 'loading' })
    try {
      const result = await api.analyze(url, controller.signal)
      if (!controller.signal.aborted) setState({ kind: 'ready', result })
    } catch (error) {
      if (!controller.signal.aborted) setState({ kind: 'error', error })
    } finally {
      active.current = null
    }
  }

  const selector = <ScanMode value={mode} change={setMode} id="scan-mode" />
  if (mode === 'email') return <EmailScanner selector={selector} />

  return (
    <div className="page-content scanner-page">
      <section className="scanner-hero" aria-labelledby="scan-title">
        <PrismArt />
        <div className="hero-copy">
          <h1 id="scan-title">
            See the risk
            <br />
            <span>before you click.</span>
          </h1>
          <p>
            Look at the signals behind a suspicious link. Get a phishing-risk estimate with clear
            reasons for what drove it.
          </p>
          {selector}
          <form
            className="scanner-form"
            aria-label="Analyze a link"
            onSubmit={(event) => void submit(event)}
            noValidate
          >
            <label htmlFor="scan-url">URL to analyze</label>
            <div className="url-control">
              <Link2 className="url-icon" size={22} aria-hidden="true" />
              <input
                ref={field}
                id="scan-url"
                value={input}
                type="url"
                inputMode="url"
                autoComplete="off"
                autoCapitalize="none"
                spellCheck={false}
                placeholder="https://example.com"
                disabled={state.kind === 'loading'}
                aria-invalid={Boolean(validation)}
                aria-describedby={validation ? 'url-validation scan-privacy' : 'scan-privacy'}
                onChange={(event) => {
                  setInput(event.target.value)
                  setValidation(undefined)
                  setState({ kind: 'empty' })
                }}
              />
              <button
                className="primary-button analyze-button"
                type="submit"
                disabled={state.kind === 'loading'}
              >
                {state.kind === 'loading' ? (
                  <>
                    <LoaderCircle className="spinner" size={18} aria-hidden="true" />
                    Analyzing
                  </>
                ) : (
                  <>
                    <span>Analyze URL</span>
                    <ArrowRight size={19} aria-hidden="true" />
                  </>
                )}
              </button>
            </div>
            {validation && (
              <p className="field-error" id="url-validation" role="alert">
                {validation}
              </p>
            )}
            <p className="privacy-note" id="scan-privacy">
              <LockKeyhole size={15} aria-hidden="true" /> Submitted only when you analyze, through
              your local API.
            </p>
          </form>
        </div>
      </section>

      <section className="scanner-workspace" aria-labelledby="analysis-title">
        <div className="analysis-column">
          <h2 id="analysis-title">Analysis</h2>
          <div className="sr-only" role="status">
            {state.kind === 'loading' && 'Analyzing your URL.'}
            {state.kind === 'ready' &&
              'Analysis complete. ' +
                state.result.risk_category +
                '. ' +
                state.result.risk_score.toFixed(1) +
                ' out of 100.'}
          </div>
          <div className="analysis-sheet" aria-busy={state.kind === 'loading'}>
            {state.kind === 'empty' && (
              <div className="analysis-empty">
                <div className="empty-illustration">
                  <ScanLine size={31} aria-hidden="true" />
                </div>
                <div>
                  <h3>Your analysis will appear here</h3>
                  <p>Submit a URL to see its risk estimate and contributing signals.</p>
                </div>
              </div>
            )}
            {state.kind === 'loading' && (
              <div className="analysis-empty">
                <div className="empty-illustration">
                  <LoaderCircle className="spinner" size={31} aria-hidden="true" />
                </div>
                <div>
                  <h3>Examining the link</h3>
                  <p>Waiting for the local model to return its score and explanations.</p>
                </div>
              </div>
            )}
            {state.kind === 'error' && <RequestError error={state.error} />}
            {state.kind === 'ready' && <RiskResult result={state.result} />}
          </div>
        </div>
        <aside className="scanner-notes" aria-labelledby="notes-title">
          <h2 id="notes-title">Inside the analysis</h2>
          <div className="insight">
            <span className="insight-icon">
              <Fingerprint size={20} aria-hidden="true" />
            </span>
            <div>
              <h3>Signals in the URL</h3>
              <p>The model examines the link’s text, from its hostname to its path.</p>
            </div>
          </div>
          <div className="insight">
            <span className="insight-icon mint">
              <Sparkles size={20} aria-hidden="true" />
            </span>
            <div>
              <h3>A reasoned estimate</h3>
              <p>See which features raised or lowered the model’s score.</p>
            </div>
          </div>
          <a className="inline-link" href="#/about">
            How it works <ArrowUpRight size={16} aria-hidden="true" />
          </a>
        </aside>
      </section>
    </div>
  )
}
