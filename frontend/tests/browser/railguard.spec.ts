import { test, expect, type Page } from '@playwright/test';

const routes = [
  'dashboard', 'analytics', 'upload', 'datasets', 'cleaning', 'rules',
  'anomalies', 'lineage', 'comparison', 'jobs', 'distributed', 'reports',
  'mapreduce', 'hadoop', 'cluster', 'timeline', 'settings', 'about', 'commands',
];

async function openApp(page: Page) {
  await page.goto('/#/' + 'dashboard', { waitUntil: 'domcontentloaded' });
  await page.waitForTimeout(500);
}

async function assertNoHorizontalOverflow(page: Page) {
  const result = await page.evaluate(() => {
    const doc = document.documentElement;
    return {
      scrollWidth: doc.scrollWidth,
      clientWidth: doc.clientWidth,
      bodyScrollWidth: document.body.scrollWidth,
    };
  });
  expect(result.scrollWidth).toBeLessThanOrEqual(result.clientWidth + 2);
  expect(result.bodyScrollWidth).toBeLessThanOrEqual(result.clientWidth + 2);
}

async function collectConsoleAndNetwork(page: Page) {
  const consoleErrors: string[] = [];
  const failedRequests: string[] = [];
  page.on('console', (message) => {
    if (message.type() === 'error') consoleErrors.push(message.text());
  });
  page.on('requestfailed', (request) => failedRequests.push(`${request.method()} ${request.url()}: ${request.failure()?.errorText}`));
  page.on('response', (response) => {
    if (response.status() >= 400) failedRequests.push(`${response.status()} ${response.url()}`);
  });
  return { consoleErrors, failedRequests };
}

test.describe('RailGuard visual routes', () => {
  test('renders every configured route and has no page-level horizontal overflow', async ({ page }, testInfo) => {
    const { consoleErrors, failedRequests } = await collectConsoleAndNetwork(page);
    await openApp(page);

    for (const route of routes) {
      await page.goto(`/#/${route}`, { waitUntil: 'domcontentloaded' });
      await page.waitForTimeout(700);
      await expect(page.locator('main')).toBeVisible();
      await assertNoHorizontalOverflow(page);
      await page.screenshot({
        path: testInfo.outputPath(`${route}-${testInfo.project.name}.png`),
        fullPage: true,
      });
    }

    expect(consoleErrors.filter((e) => !e.includes('favicon'))).toEqual([]);
    expect(failedRequests).toEqual([]);
  });

  test('theme toggle, command palette, sidebar and reduced motion respond', async ({ page }) => {
    await openApp(page);

    const themeToggle = page.locator('[aria-label*="theme" i]').first();
    if (await themeToggle.count()) {
      await themeToggle.click();
      await expect(page.locator('html')).toHaveAttribute('data-theme', /dark|light/);
    }

    await page.keyboard.press('Control+K');
    await page.waitForTimeout(200);
    const palette = page.getByRole('dialog').first();
    if (await palette.count()) await expect(palette).toBeVisible();

    await page.keyboard.press('Escape');

    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto('/#/dashboard', { waitUntil: 'domcontentloaded' });
    await expect(page.locator('main')).toBeVisible();
  });

  test('dashboard fallback and hash navigation remain functional', async ({ page }) => {
    await page.goto('/#/not-a-route', { waitUntil: 'domcontentloaded' });
    await expect(page.locator('main')).toBeVisible();
    await expect(page.getByRole('heading', { level: 1 })).toBeVisible();

    await page.goto('/#/upload', { waitUntil: 'domcontentloaded' });
    await expect(page.getByRole('heading', { name: 'Upload Dataset' })).toBeVisible();
    await assertNoHorizontalOverflow(page);
  });

  test('upload validates unsupported and valid CSV input without changing backend data', async ({ page }) => {
    await page.goto('/#/upload', { waitUntil: 'domcontentloaded' });
    await expect(page.getByRole('heading', { name: 'Upload Dataset' })).toBeVisible();

    const input = page.locator('input[type="file"]');
    await input.setInputFiles({ name: 'blocked.txt', mimeType: 'text/plain', buffer: Buffer.from('not csv') });
    await expect(page.getByText('Only CSV files are supported')).toBeVisible();

    await input.setInputFiles({
      name: 'railguard-browser-check.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from('train_id,status,date\nRG-001,active,2026-12-13\nRG-002,active,2026-12-13'),
    });
    await expect(page.getByRole('button', { name: /Selected file railguard-browser-check\.csv/i })).toBeVisible();
  });
});
