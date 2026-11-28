import { useEffect, useState } from 'react'

const storageKey = 'phishlens.theme'
type Theme = 'light' | 'dark'

function readTheme(): Theme {
  try {
    return window.localStorage.getItem(storageKey) === 'dark' ? 'dark' : 'light'
  } catch {
    return 'light'
  }
}

export function useTheme() {
  const [theme, setTheme] = useState(readTheme)
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try {
      window.localStorage.setItem(storageKey, theme)
    } catch {
      // Theme switching still works when storage is blocked.
    }
  }, [theme])
  const toggle = () => setTheme((current) => (current === 'light' ? 'dark' : 'light'))
  return { theme, toggle }
}
