import {
  ArrowRight,
  Fingerprint,
  Layers3,
  ListChecks,
  LockKeyhole,
  SlidersHorizontal,
} from 'lucide-react'
import { PrismArt } from '../components/PrismArt'

const steps = [
  {
    title: 'Read the URL',
    description:
      'The offline parser measures features such as hostname depth, path segments, digits, and keywords in the link.',
    Icon: Fingerprint,
  },
  {
    title: 'Estimate phishing risk',
    description:
      'A logistic model combines the URL features using weights learned from labeled phishing and legitimate links.',
    Icon: Layers3,
  },
  {
    title: 'Calibrate the score',
    description:
      'A probability map fitted on separate validation groups adjusts the raw model score. The interface uses two cutoffs to describe the result.',
    Icon: SlidersHorizontal,
  },
  {
    title: 'Explain the signals',
    description:
      'The result shows which signals raised or lowered the model’s score and the signed strength of those contributions.',
    Icon: ListChecks,
  },
]

export function AboutPage() {
  return (
    <div className="page-content interior-page about-page">
      <header className="about-hero">
        <PrismArt />
        <div>
          <h1>
            From link to
            <br />
            <span>explanation.</span>
          </h1>
          <p>See how PhishLens turns URL text into a risk estimate you can interpret.</p>
        </div>
      </header>
      <section className="process-section" aria-labelledby="process-title">
        <h2 id="process-title">How a scan works</h2>
        <ol className="process-list">
          {steps.map(({ title, description, Icon }) => (
            <li key={title}>
              <span className="process-icon">
                <Icon size={25} aria-hidden="true" />
              </span>
              <h3>{title}</h3>
              <p>{description}</p>
            </li>
          ))}
        </ol>
      </section>
      <div className="about-reading">
        <section className="about-privacy" aria-labelledby="privacy-title">
          <LockKeyhole size={26} aria-hidden="true" />
          <h2 id="privacy-title">Your link stays local</h2>
          <p>
            When you submit a link, the browser sends it to your local FastAPI service. The model
            analyzes its text offline. Scan history stores a keyed fingerprint, risk result, model
            version and timestamp on your device.
          </p>
          <a className="inline-link" href="#/history">
            Manage local history <ArrowRight size={16} aria-hidden="true" />
          </a>
        </section>
        <section className="about-limitations" aria-labelledby="about-limits">
          <h2 id="about-limits">Read the estimate in context</h2>
          <p>
            The score describes patterns in a URL. It can miss phishing links and flag legitimate
            ones. HTTPS, a familiar name, or a low score still leaves some risk. When in doubt, use
            a destination you already trust.
          </p>
          <a className="inline-link" href="#/model">
            Explore measured performance <ArrowRight size={16} aria-hidden="true" />
          </a>
        </section>
      </div>
    </div>
  )
}
