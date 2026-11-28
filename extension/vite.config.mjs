import { cp } from 'node:fs/promises'
import { URL } from 'node:url'

export default {
  base: './',
  build: {
    target: 'chrome120',
    modulePreload: false,
    assetsInlineLimit: 0,
    rolldownOptions: { input: 'popup.html' },
  },
  plugins: [
    {
      name: 'font-licenses',
      async writeBundle() {
        await cp(
          new URL('../frontend/public/licenses/', import.meta.url),
          new URL('dist/licenses/', import.meta.url),
          { recursive: true },
        )
      },
    },
  ],
}
