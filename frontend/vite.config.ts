import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
const turnstile = 'https://challenges.cloudflare.com';

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
    },
    headers: {
      'Content-Security-Policy': [
        "default-src 'self'",
        `script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.jsdelivr.net ${turnstile}`,
        "style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'",
        "img-src 'self' data:",
        "font-src 'self' https://cdn.jsdelivr.net",
        `connect-src 'self' ws: wss: ${turnstile}`,
        `frame-src ${turnstile}`,
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
      ].join('; '),
    },
  },
  preview: {
    proxy: {
      '/api': 'http://localhost:8000',
    },
    headers: {
      'Content-Security-Policy': [
        "default-src 'self'",
        `script-src 'self' https://cdn.jsdelivr.net ${turnstile}`,
        "style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'",
        "img-src 'self' data:",
        "font-src 'self' https://cdn.jsdelivr.net",
        `connect-src 'self' ${turnstile}`,
        `frame-src ${turnstile}`,
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
      ].join('; '),
      'Referrer-Policy': 'same-origin',
      'X-Content-Type-Options': 'nosniff',
    },
  },
  build: {
    sourcemap: true,
  },
})
