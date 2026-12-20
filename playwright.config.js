import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests/browser',
  workers: 1,
  timeout: 45000,
  use: {
    baseURL: 'http://127.0.0.1:8001',
    launchOptions: { executablePath: process.env.CHROME_BIN },
    headless: true,
  },
  webServer: {
    command: '.venv/bin/python scripts/test_server.py',
    url: 'http://127.0.0.1:8001/login/',
    reuseExistingServer: false,
    timeout: 30000,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 5000 },
  },
});
