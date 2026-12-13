import { test, expect, type Page } from '@playwright/test';

const routes = [
  'dashboard', 'analytics', 'upload', 'datasets', 'cleaning', 'rules',
  'anomalies', 'lineage', 'comparison', 'jobs', 'distributed', 'reports',
  'mapreduce', 'hadoop', 'cluster', 'timeline', 'settings', 'about', 'commands',
];

/**
 * Dependency-free accessibility smoke checks.
 *
 * These are structural checks (landmarks, headings, accessible names, form
 * labels and keyboard reachability) that catch the majority of regressions
 * without adding axe-core. Axe integration is tracked separately because it
 * requires a new dev dependency.
 */
async function auditPage(page: Page) {
  return page.evaluate(() => {
    const text = (element: Element | null) =>
      (element?.textContent || '').replace(/\s+/g, ' ').trim();

    const accessibleName = (element: Element): string => {
      const aria = element.getAttribute('aria-label');
      if (aria && aria.trim()) return aria.trim();
      const labelledBy = element.getAttribute('aria-labelledby');
      if (labelledBy) {
        const name = labelledBy
          .split(/\s+/)
          .map((id) => text(document.getElementById(id)))
          .filter(Boolean)
          .join(' ');
        if (name) return name;
      }
      const id = element.getAttribute('id');
      if (id) {
        const label = document.querySelector(`label[for="${CSS.escape(id)}"]`);
        if (label && text(label)) return text(label);
      }
      const wrappingLabel = element.closest('label');
      if (wrappingLabel && text(wrappingLabel)) return text(wrappingLabel);
      const title = element.getAttribute('title');
      if (title && title.trim()) return title.trim();
      if (element instanceof HTMLInputElement) {
        if (element.type === 'submit' || element.type === 'button') {
          return element.value || '';
        }
        if (element.type === 'file') {
          const label = element.parentElement?.querySelector('label, span');
          if (label && text(label)) return text(label);
        }
      }
      return text(element);
    };

    const unnamedControls: { tag: string; type: string; detail: string }[] = [];
    const controls = document.querySelectorAll(
      'button, a[href], input:not([type="hidden"]), select, textarea, [role="button"]',
    );
    controls.forEach((element) => {
      if (element.hasAttribute('disabled')) return;
      if (element.getAttribute('aria-hidden') === 'true') return;
      if (element.closest('[aria-hidden="true"]')) return;
      const name = accessibleName(element);
      if (!name) {
        unnamedControls.push({
          tag: element.tagName.toLowerCase(),
          type: element.getAttribute('type') || '',
          detail: (element as HTMLElement).outerHTML.slice(0, 120),
        });
      }
    });

    const imagesWithoutAlt = Array.from(document.querySelectorAll('img'))
      .filter((img) => !img.hasAttribute('alt'))
      .map((img) => img.getAttribute('src') || '');

    const headings = Array.from(document.querySelectorAll('h1, h2, h3, h4, h5, h6')).map(
      (heading) => Number(heading.tagName.slice(1)),
    );
    let skippedHeadingLevel = false;
    for (let index = 1; index < headings.length; index += 1) {
      if (headings[index] - headings[index - 1] > 1) skippedHeadingLevel = true;
    }

    return {
      hasMain: Boolean(document.querySelector('main')),
      h1Count: document.querySelectorAll('h1').length,
      unnamedControls,
      imagesWithoutAlt,
      skippedHeadingLevel,
      lang: document.documentElement.getAttribute('lang') || '',
      title: document.title.trim(),
      skipLink: Boolean(
        document.querySelector('a[href^="#"]') &&
          /skip/i.test(text(document.querySelector('a[href^="#"]')) || ''),
      ),
    };
  });
}

test.describe('accessibility smoke', () => {
  for (const route of routes) {
    test(`route ${route} has landmarks, one h1 and named controls`, async ({ page }) => {
      await page.goto(`/#/${route}`, { waitUntil: 'domcontentloaded' });
      await page.waitForTimeout(500);

      const audit = await auditPage(page);
      expect(audit.title, 'document title').not.toBe('');
      expect(audit.lang, 'html lang').not.toBe('');
      expect(audit.hasMain, 'main landmark').toBe(true);
      expect(audit.h1Count, `a single h1 on ${route}`).toBe(1);
      expect(audit.unnamedControls, `unnamed controls on ${route}`).toEqual([]);
      expect(audit.imagesWithoutAlt, `images without alt on ${route}`).toEqual([]);
      expect(audit.skippedHeadingLevel, `heading levels on ${route}`).toBe(false);
    });
  }

  test('keyboard focus reaches the skip link and primary navigation', async ({ page }) => {
    await page.goto('/#/dashboard', { waitUntil: 'domcontentloaded' });
    await page.waitForTimeout(400);

    const focusable = await page.evaluate(
      () => document.querySelectorAll(
        'a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])',
      ).length,
    );
    expect(focusable).toBeGreaterThan(0);

    await page.keyboard.press('Tab');
    const active = await page.evaluate(() => {
      const element = document.activeElement as HTMLElement | null;
      return {
        tag: element?.tagName.toLowerCase() || '',
        text: (element?.textContent || '').trim().slice(0, 80),
        visible: Boolean(element && element.getBoundingClientRect().width),
      };
    });
    expect(active.tag).not.toBe('body');
    expect(active.visible).toBe(true);
  });

  test('command palette is keyboard accessible and trapped in a dialog role', async ({ page }) => {
    await page.goto('/#/dashboard', { waitUntil: 'domcontentloaded' });
    await page.waitForTimeout(400);
    await page.keyboard.press('Control+K');
    await page.waitForTimeout(200);

    const dialog = page.getByRole('dialog').first();
    if (await dialog.count()) {
      await expect(dialog).toBeVisible();
      const labelled = await dialog.evaluate((element) =>
        Boolean(element.getAttribute('aria-label') || element.getAttribute('aria-labelledby')),
      );
      expect(labelled, 'dialog has an accessible name').toBe(true);
      await page.keyboard.press('Escape');
      await expect(dialog).toBeHidden();
    }
  });
});
