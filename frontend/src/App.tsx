import { Moon, Sun } from 'lucide-react'
import { useEffect, useRef, useSyncExternalStore } from 'react'
import { api } from './api/client'
import { useResource } from './hooks/useResource'
import { AboutPage } from './pages/AboutPage'
import { HistoryPage } from './pages/HistoryPage'
import { ModelLabPage } from './pages/ModelLabPage'
import { ScannerPage } from './pages/ScannerPage'
import { useTheme } from './theme/useTheme'

const pages = [
  { hash: '#/', label: 'Scan' },
  { hash: '#/history', label: 'History' },
  { hash: '#/model', label: 'Model Lab' },
  { hash: '#/about', label: 'How it works' },
] as const

function getRoute() {
  const hash = window.location.hash
  return pages.find((page) => page.hash === hash)?.hash ?? '#/'
}

function subscribe(change: () => void) {
  window.addEventListener('hashchange', change)
  return () => window.removeEventListener('hashchange', change)
}

function ApiStatus() {
  const { state, refresh } = useResource(api.health)
  const tone =
    state.kind === 'loading'
      ? 'checking'
      : state.kind === 'error'
        ? 'offline'
        : state.data.status === 'ok'
          ? 'ready'
          : 'degraded'
  const text = {
    checking: 'Connecting',
    offline: 'API offline',
    ready: 'Local API ready',
    degraded: 'API degraded',
  }[tone]
  return (
    <div className="api-health" role="status">
      <button
        type="button"
        className={'api-status ' + tone}
        title="Check API connection"
        disabled={tone === 'checking'}
        onClick={refresh}
      >
        <span aria-hidden="true" />
        {text}
      </button>
    </div>
  )
}

export function App() {
  const route = useSyncExternalStore(subscribe, getRoute)
  const { theme, toggle } = useTheme()
  const anchor = useRef<HTMLElement>(null)
  const previous = useRef(route)
  useEffect(() => {
    if (previous.current === route) return
    previous.current = route
    anchor.current?.focus({ preventScroll: true })
    window.scrollTo(0, 0)
  }, [route])

  const changeTheme = theme === 'light' ? 'Switch to dark theme' : 'Switch to light theme'
  return (
    <div className="app">
      <a
        className="skip-link"
        href="#main-content"
        onClick={(event) => {
          event.preventDefault()
          anchor.current?.focus()
        }}
      >
        Skip to content
      </a>
      <header className="site-header">
        <div className="header-inner">
          <a className="brand" href="#/" aria-label="PhishLens Prism home">
            <img src="/prism.svg" width="38" height="38" alt="" />
            <span>
              PhishLens<span className="brand-prism">Prism</span>
            </span>
          </a>
          <nav className="site-nav" aria-label="Main navigation">
            {pages.map((page) => (
              <a
                key={page.hash}
                href={page.hash}
                aria-current={route === page.hash ? 'page' : undefined}
              >
                {page.label}
              </a>
            ))}
          </nav>
          <div className="header-actions">
            <ApiStatus />
            <button
              className="theme-control"
              type="button"
              aria-label={changeTheme}
              title={changeTheme}
              onClick={toggle}
            >
              {theme === 'light' ? (
                <Moon size={18} aria-hidden="true" />
              ) : (
                <Sun size={18} aria-hidden="true" />
              )}
            </button>
          </div>
        </div>
      </header>
      <main id="main-content" ref={anchor} tabIndex={-1} className="site-main">
        <div hidden={route !== '#/'}>
          <ScannerPage />
        </div>
        {route === '#/history' && <HistoryPage />}
        {route === '#/model' && <ModelLabPage />}
        {route === '#/about' && <AboutPage />}
      </main>
      <footer className="site-footer">
        <span>PhishLens Prism</span>
        <a href="#/about">Privacy &amp; limitations</a>
      </footer>
    </div>
  )
}
