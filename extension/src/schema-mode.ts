import { config } from '../../frontend/node_modules/zod/index.js'

// Use the shared API contract without invoking Zod's eval-based parser in Chrome.
config({ jitless: true })
