import '@fontsource-variable/bricolage-grotesque/wght.css'
import '@fontsource-variable/manrope/wght.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { App } from './App'
import './styles/base.css'
import './styles/scanner.css'
import './styles/interior.css'
import './styles/email.css'

const root = document.getElementById('root')
if (!root) throw new Error('PhishLens requires its application root.')

createRoot(root).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
