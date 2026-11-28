import { analyzeUrl } from './api.ts'
import { mountPopup } from './popup.ts'

declare const chrome: {
  tabs: {
    query(options: { active: true; currentWindow: true }): Promise<{ url?: string }[]>
  }
}

mountPopup(
  document,
  async () => {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true })
    return tab?.url
  },
  analyzeUrl,
)
