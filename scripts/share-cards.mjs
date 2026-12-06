import { createHash } from 'node:crypto';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { chromium } from 'playwright';

const publicOrigin = 'https://agentart.work';
const renderOrigin = 'https://share-card.local.invalid';
const imageDirectory = 'assets/share-cards';
const styleDemoCard = new URL('../site/share-cards/style-demo.png', import.meta.url);
const viewport = { width: 800, height: 420 };
const scale = 1.5;
const contentTypes = {
  '.html': 'text/html; charset=utf-8', '.css': 'text/css; charset=utf-8',
  '.ttf': 'font/ttf', '.svg': 'image/svg+xml', '.png': 'image/png',
  '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp',
};

const escapeAttr = value => value.replace(/[&<>"]/g, char =>
  ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[char]);

function tags({ title, description, canonical, image }) {
  return [
    ['property', 'og:title', title],
    ['property', 'og:description', description],
    ['property', 'og:url', canonical],
    ['property', 'og:image', image],
    ['property', 'og:image:width', String(viewport.width * scale)],
    ['property', 'og:image:height', String(viewport.height * scale)],
    ['property', 'og:image:alt', title],
    ['name', 'twitter:card', 'summary_large_image'],
    ['name', 'twitter:title', title],
    ['name', 'twitter:description', description],
    ['name', 'twitter:image', image],
    ['name', 'twitter:image:alt', title],
  ].map(([attribute, key, value]) => `<meta ${attribute}="${key}" content="${escapeAttr(value)}">`)
    .concat(`<link rel="canonical" href="${escapeAttr(canonical)}">`).join('\n');
}

async function frameOpening(page) {
  return page.evaluate(async () => {
    await document.fonts.ready;
    const main = document.querySelector('main');
    const heading = main?.querySelector('h1');
    if (!heading) throw new Error('No main title');
    // Keep the opening with its heading when a long record inserts a contents list.
    for (const control of main.querySelectorAll('.toc, .source-links, .article-back')) {
      control.hidden = true;
    }
    const clean = text => text.trim().replace(/\s+/g, ' ');
    const content = Array.from(main.querySelectorAll('p, h2, li, pre'))
      .filter(element => (heading.compareDocumentPosition(element) & Node.DOCUMENT_POSITION_FOLLOWING)
        && !element.closest('.eyebrow, .article-meta, .evidence-banner, .overview-action, nav')
        && element.getClientRects().length && clean(element.innerText));
    const [opening] = content;
    if (!opening) throw new Error('No readable opening content');
    const title = clean(heading.innerText);
    const lead = clean(opening.innerText);
    const text = lead.length >= 60 ? lead : content.slice(0, 3).map(element => clean(element.innerText)).join(' · ');
    const description = text.length <= 180 ? text : text.slice(0, 177).replace(/\s+\S*$/, '') + '…';
    // Anchor the crop on the real heading and preserve the page's CSS and typography.
    window.scrollTo(0, Math.max(0, Math.round(heading.getBoundingClientRect().top + window.scrollY - 82)));
    const headline = heading.getBoundingClientRect();
    const intro = opening.getBoundingClientRect();
    const font = getComputedStyle(heading).fontFamily;
    const lineHeight = parseFloat(getComputedStyle(opening).lineHeight) || intro.height;
    const fadeHeight = 24;
    if (!title || headline.top < 0 || headline.bottom > innerHeight - fadeHeight
        || intro.top + lineHeight > innerHeight - fadeHeight) {
      throw new Error('The title and opening text do not fit the share-card crop');
    }
    if (font.includes('PT Mono') && !Array.from(document.fonts).some(
      face => face.family.replaceAll('"', '') === 'PT Mono' && face.status === 'loaded',
    )) throw new Error('The page font did not load');
    // Soften clipped lower text while leaving the page's background uninterrupted.
    const bottom = innerHeight - main.getBoundingClientRect().top;
    main.style.maskImage = `linear-gradient(black ${bottom - fadeHeight}px, transparent ${bottom}px)`;
    return { title, description };
  });
}

export async function writeShareCards(output, files, basePath) {
  const browser = await chromium.launch({
    executablePath: process.env.SHARE_CARD_CHROME_EXECUTABLE || undefined,
  });
  try {
    const context = await browser.newContext({
      viewport, deviceScaleFactor: scale, colorScheme: 'light', reducedMotion: 'reduce',
      serviceWorkers: 'block', locale: 'en-US',
    });
    const missingAssets = new Set();
    await context.route('**/*', async route => {
      const url = new URL(route.request().url());
      const pathname = decodeURIComponent(url.pathname);
      if (url.origin !== renderOrigin || !pathname.startsWith(basePath + '/')) {
        await route.abort();
        return;
      }
      const file = path.resolve(output, pathname.slice(basePath.length + 1));
      const contentType = contentTypes[path.extname(file)];
      if (!file.startsWith(output + path.sep) || !contentType) {
        await route.abort();
        return;
      }
      let body;
      try {
        body = await readFile(file);
      } catch {
        missingAssets.add(path.relative(output, file));
        await route.abort();
        return;
      }
      // Fulfill every resource locally. The built pages' scripts never execute.
      await route.fulfill({
        body, contentType,
        headers: { 'Content-Security-Policy': "default-src 'none'; style-src 'self' 'unsafe-inline'; font-src 'self'; img-src 'self' data:" },
      });
    });
    const page = await context.newPage();
    await mkdir(path.join(output, imageDirectory), { recursive: true });
    for (const file of files) {
      try {
        const response = await page.goto(`${renderOrigin}${basePath}/${file}`, { waitUntil: 'load' });
        if (!response?.ok() || missingAssets.size) {
          throw new Error(`Missing page resources: ${[...missingAssets].join(', ')}`);
        }
        const { title, description } = await frameOpening(page);
        // Preserve the reviewed image for this historical design study. Its
        // system fonts can rasterize differently on equivalent CI runners.
        const bytes = file === 'style-demo/index.html'
          ? await readFile(styleDemoCard)
          : await page.screenshot({ animations: 'disabled', caret: 'hide' });
        const digest = createHash('sha256').update(bytes).digest('hex');
        const imageFile = `${imageDirectory}/${digest}.png`;
        await writeFile(path.join(output, imageFile), bytes);
        const pageFile = path.join(output, file);
        const html = await readFile(pageFile, 'utf8');
        const canonical = new URL(file.replace(/(^|\/)index\.html$/, '$1'), `${publicOrigin}/`).href;
        const image = `${publicOrigin}/${imageFile}`;
        await writeFile(pageFile, html.replace('</head>', `\n${tags({ title, description, canonical, image })}\n</head>`));
      } catch (error) {
        throw new Error(`Cannot generate share card for ${file}: ${error.message}`, { cause: error });
      }
    }
  } finally {
    await browser.close();
  }
}
