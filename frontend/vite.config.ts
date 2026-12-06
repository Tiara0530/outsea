import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { createHash } from 'node:crypto'
import { readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'

export default defineConfig({
  plugins: [
    react(),
    {
      name: 'version-procurement-demo-assets',
      writeBundle(options) {
        const demo = resolve(options.dir!, 'demo')
        const page = resolve(demo, 'selection.html')
        let html = readFileSync(page, 'utf8')
        for (const file of ['selection.js', 'sourcing-studio.css']) {
          const bytes = readFileSync(resolve(demo, file))
          const hash = createHash('sha256').update(bytes).digest('hex').slice(0, 12)
          const versioned = file.replace('.', '.' + hash + '.')
          writeFileSync(resolve(demo, versioned), bytes)
          html = html.replace('./' + file + '"', './' + versioned + '"')
        }
        writeFileSync(page, html)
      },
    },
  ],
  server: {
    port: 5173,
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
