import { test } from '@playwright/test';

for (const [name, width, height] of [['tablet', 820, 1180], ['mobile', 390, 844]] as const) {
  test(name, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await page.goto('/#/dashboard', { waitUntil: 'networkidle' });
    const report = await page.evaluate(() => {
      const vw = document.documentElement.clientWidth;
      return [...document.querySelectorAll('*')]
        .map((el) => {
          const r = el.getBoundingClientRect();
          return { tag: el.tagName, cls: (el as HTMLElement).className?.toString?.().slice(0, 100), id: el.id, left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width), scrollWidth: (el as HTMLElement).scrollWidth }; 
        })
        .filter((x) => x.right > vw + 2 || x.width > vw + 2)
        .sort((a, b) => Math.max(b.right - vw, b.width - vw) - Math.max(a.right - vw, a.width - vw))
        .slice(0, 30);
    });
    console.log(name, JSON.stringify(report, null, 2));
  });
}
