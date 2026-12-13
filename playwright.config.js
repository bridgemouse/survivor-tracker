import { defineConfig, devices } from '@playwright/test';

export default defineConfig({
  testDir: './e2e',
  use: { baseURL: 'http://localhost:8299', ...devices['iPhone 13'], browserName: 'chromium' },
  webServer: {
    command: 'rm -rf e2e-data && .venv/bin/python scripts/e2e_server.py e2e-data 8299',
    url: 'http://localhost:8299/api/seasons',
    reuseExistingServer: false,
    timeout: 30000,
  },
});
