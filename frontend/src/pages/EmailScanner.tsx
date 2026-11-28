import { ArrowRight, LoaderCircle, LockKeyhole, Mail } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent, ReactNode } from 'react'
import { api } from '../api/client'
import type { EmailAnalysis } from '../api/contracts'
import { Loading, RequestError } from '../components/Feedback'
import { PrismArt } from '../components/PrismArt'
import { RiskResult } from '../components/RiskResult'

export function EmailScanner({ selector }: { selector: ReactNode }) {
  const [subject, setSubject] = useState('')
  const [sender, setSender] = useState('')
  const [body, setBody] = useState('')
  const [issue, setIssue] = useState('')
  const [result, setResult] = useState<EmailAnalysis>()
  const [error, setError] = useState<unknown>()
  const [running, setRunning] = useState(false)
  const active = useRef<AbortController | null>(null)
  useEffect(() => () => active.current?.abort(), [])

  function edit(update: (value: string) => void, value: string) {
    update(value)
    setIssue('')
    setResult(undefined)
    setError(undefined)
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (active.current) return
    const address = sender.trim()
    if (!body.trim()) {
      setIssue('Enter a message body.')
      return
    }
    if (address && !/^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$/.test(address)) {
      setIssue('Enter an email address or leave Sender blank.')
      return
    }
    const signal = new AbortController()
    active.current = signal
    setRunning(true)
    setIssue('')
    setError(undefined)
    setResult(undefined)
    try {
      const output = await api.analyzeEmail(
        { subject, sender: address || undefined, body },
        signal.signal,
      )
      if (!signal.signal.aborted) setResult(output)
    } catch (reason) {
      if (!signal.signal.aborted) setError(reason)
    } finally {
      active.current = null
      if (!signal.signal.aborted) setRunning(false)
    }
  }

  return (
    <div className="page-content scanner-page">
      <section className="scanner-hero email-hero" aria-labelledby="email-title">
        <PrismArt />
        <div className="hero-copy">
          <h1 id="email-title">
            Read the signals
            <br />
            <span>in an email.</span>
          </h1>
          <p>
            <strong>Experimental email scanner.</strong> The model performed poorly on a separate
            benchmark. Use its explanations for research and verify important requests
            independently.
          </p>
          {selector}
          <form className="email-form" onSubmit={(event) => void submit(event)} noValidate>
            <label>
              Subject{' '}
              <input
                value={subject}
                maxLength={300}
                disabled={running}
                onChange={(event) => edit(setSubject, event.target.value)}
              />
            </label>
            <label>
              Sender (optional){' '}
              <input
                type="email"
                value={sender}
                maxLength={320}
                disabled={running}
                aria-describedby="email-sender-note"
                onChange={(event) => edit(setSender, event.target.value)}
              />
            </label>
            <span className="meta-note" id="email-sender-note">
              Sender addresses are informational and are excluded from scoring.
            </span>
            <label>
              Message body{' '}
              <textarea
                value={body}
                rows={6}
                maxLength={12000}
                disabled={running}
                onChange={(event) => edit(setBody, event.target.value)}
              />
            </label>
            {issue && (
              <p className="field-error" role="alert">
                {issue}
              </p>
            )}
            <button className="primary-button" type="submit" disabled={running}>
              {running ? (
                <>
                  <LoaderCircle size={18} className="spinner" aria-hidden="true" /> Analyzing
                </>
              ) : (
                <>
                  Analyze email <ArrowRight size={18} aria-hidden="true" />
                </>
              )}
            </button>
            <p className="privacy-note">
              <LockKeyhole size={15} aria-hidden="true" /> Email analysis runs locally and creates
              no history record.
            </p>
          </form>
        </div>
      </section>
      <section className="scanner-workspace" aria-labelledby="email-analysis-title">
        <div className="analysis-column">
          <h2 id="email-analysis-title">Email analysis</h2>
          <div className="sr-only" role="status">
            {result &&
              'Email analysis complete. ' +
                result.risk_category +
                '. ' +
                result.risk_score.toFixed(1) +
                ' out of 100.'}
          </div>
          <div className="analysis-sheet" aria-busy={running}>
            {running && <Loading label="Analyzing message text" />}
            {error != null && <RequestError error={error} />}
            {result && <RiskResult result={result} kind="email" />}
            {!running && error == null && !result && (
              <div className="analysis-empty">
                <div className="empty-illustration">
                  <Mail size={30} aria-hidden="true" />
                </div>
                <div>
                  <h3>Your email analysis will appear here</h3>
                  <p>Submit the text to see the score and the wording behind it.</p>
                </div>
              </div>
            )}
          </div>
        </div>
        <aside className="scanner-notes">
          <h2>Text-only estimate</h2>
          <p className="muted">
            The model was evaluated on synthetic English messages. Sender authentication,
            attachments, and link destinations are outside the scope of this analysis.
          </p>
          <a className="inline-link" href="#/model">
            Explore measured performance <ArrowRight size={16} aria-hidden="true" />
          </a>
        </aside>
      </section>
    </div>
  )
}
