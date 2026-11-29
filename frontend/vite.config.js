import fs from 'fs'
import path from 'path'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const currentDir = import.meta.dirname

// HTTPS LAN dev support (project update section 1/2): if a dev
// certificate exists (generate one with
// `python backend/scripts/generate_dev_cert.py`), serve over HTTPS and
// bind to 0.0.0.0 so devices on the same Wi-Fi/hotspot can reach it.
// getUserMedia (the camera) is blocked by browsers on insecure origins
// other than localhost, so LAN testing of the attendance/mess/face pages
// requires this.
const certDir = path.resolve(currentDir, '../backend/certs')
const certPath = path.join(certDir, 'dev-cert.pem')
const keyPath = path.join(certDir, 'dev-key.pem')
const hasCert = fs.existsSync(certPath) && fs.existsSync(keyPath)

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5174,
    https: hasCert ? { cert: fs.readFileSync(certPath), key: fs.readFileSync(keyPath) } : undefined,
    allowedHosts: true,
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8001',
        changeOrigin: true,
        secure: false,
      },
      '/health': {
        target: 'http://127.0.0.1:8001',
        changeOrigin: true,
        secure: false,
      },
      '/ready': {
        target: 'http://127.0.0.1:8001',
        changeOrigin: true,
        secure: false,
      },
    },
  },
})

