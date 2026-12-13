import { defineConfig } from 'vite'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
export default defineConfig({
  publicDir: '../data/viewer-poc',
  resolve: {
    alias: [
      { find: /^events$/, replacement: require.resolve('events/') },
      { find: /^url$/, replacement: require.resolve('url/') },
    ],
  },
})
