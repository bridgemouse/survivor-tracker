import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  use: {
    baseURL: 'http://localhost:8299', ...devices['iPhone 13'], browserName: 'chromium',
    // Signed in as the person scripts/e2e_server.py adds; households.spec.js starts as nobody.
    storageState: { cookies: [{ name: 'viewer', value: '1', domain: 'localhost', path: '/', expires: -1, httpOnly: true, secure: false, sameSite: 'Lax' }], origins: [] },
  },
  webServer: {
    command: 'rm -rf e2e-data && .venv/bin/python scripts/e2e_server.py e2e-data 8299',
    url: 'http://localhost:8299/healthz',
    reuseExistingServer: false,
    timeout: 30000,
  },
});
