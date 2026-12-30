import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { before, test } from 'node:test';
import MarkdownIt from 'markdown-it';
import { analyticsBuildConfig } from '../scripts/analytics-assets.mjs';

const root = fileURLToPath(new URL('../', import.meta.url));
const base = process.env.SITE_BASE_PATH ?? '';
const read = file => readFileSync(path.join(root, file), 'utf8');
const readingAssets = () => {
  const adapter = read('_site/index.html').match(/src="[^\"]*\/assets\/(agent-art-reading\.[a-f0-9]{64}\.mjs)"/)?.[1];
  assert.ok(adapter, 'home references a content-addressed reading adapter');
  const integration = read(`_site/assets/${adapter}`);
  const work = integration.match(/from '\.\/(agent-art-reading-work\.[a-f0-9]{64}\.mjs)'/)?.[1];
  assert.ok(work, 'adapter references a content-addressed Work');
  return { adapter, integration, work };
};
const markdown = new MarkdownIt({ html: false, linkify: false });
const studies = JSON.parse(read('site/studies.json'))
  .sort((left, right) => right.date.localeCompare(left.date) || left.title.localeCompare(right.title));
const route = study => study.source.replace(/\.md$/, '.html');
const href = study => `${base}/${route(study)}`;
const decode = value => value.replace(/&(?:#\d+|#x[\da-f]+|[a-z][a-z\d]+);/gi,
  entity => markdown.utils.unescapeAll(entity));
const text = html => decode(html.replace(/<[^>]*>/g, ' ')).replace(/\s+/g, ' ').trim();
const attributes = source => Object.fromEntries([...source.matchAll(/\b([a-z-]+)(?:="([^"]*)")?/g)]
  .map(attribute => [attribute[1], decode(attribute[2] ?? '')]));

// Match known generated tags by nesting depth, so nested sections do not
// falsely end their parents. This deliberately avoids a new DOM/test dependency.
function elements(html, tag, className) {
  const tokens = new RegExp(`<(/?)${tag}\\b([^>]*)>`, 'g');
  const stack = [];
  const result = [];
  for (const match of html.matchAll(tokens)) {
    if (!match[1]) {
      const attrs = attributes(match[2]);
      stack.push({ attrs, start: match.index, innerStart: match.index + match[0].length });
    } else {
      const item = stack.pop();
      assert.ok(item, `unbalanced generated ${tag}`);
      if (!className || (item.attrs.class ?? '').split(/\s+/).includes(className)) {
        result.push({ ...item, inner: html.slice(item.innerStart, match.index) });
      }
    }
  }
  assert.equal(stack.length, 0, `unclosed generated ${tag}`);
  return result.sort((left, right) => left.start - right.start);
}

function one(html, tag, className) {
  const matches = elements(html, tag, className);
  assert.equal(matches.length, 1, `expected one ${tag}.${className}`);
  return matches[0];
}

function postIdentities(html) {
  return elements(html, 'article', 'post-preview').map(post => {
    const heading = [...elements(post.inner, 'h2'), ...elements(post.inner, 'h3')];
    assert.equal(heading.length, 1, 'each preview has one linked article title');
    const link = one(heading[0].inner, 'a');
    const meta = one(post.inner, 'p', 'post-meta');
    return { title: text(link.inner), href: link.attrs.href, date: one(meta.inner, 'time').attrs.datetime };
  });
}

const expectedPosts = items => items.map(study => ({ title: study.title, href: href(study), date: study.date }));

before(() => {
  const build = spawnSync(process.execPath, ['scripts/build-site.mjs'], { cwd: root, encoding: 'utf8' });
  assert.equal(build.status, 0, `site build failed:\n${build.stdout}\n${build.stderr}`);
});

test('canonical pages advertise their own content-addressed 1200 × 630 PNG share card', () => {
  const excluded = new Set(['404.html', 'lab/index.html', 'lessons/index.html',
    'studies/index.html', 'manifesto/index.html']);
  const output = path.join(root, '_site');
  const images = new Set();
  for (const page of readdirSync(output, { recursive: true }).filter(file => file.endsWith('.html'))) {
    const html = read(`_site/${page}`);
    const head = one(html, 'head').inner;
    const meta = key => [...head.matchAll(/<meta\b([^>]*)>/g)].map(tag => attributes(tag[1]))
      .filter(attrs => attrs.name === key || attrs.property === key).map(attrs => attrs.content);
    if (excluded.has(page)) {
      assert.deepEqual(meta('twitter:card'), [], page);
      assert.deepEqual(meta('og:image'), [], page);
      continue;
    }
    assert.deepEqual(meta('twitter:card'), ['summary_large_image'], page);
    const title = text(one(html, 'h1').inner);
    assert.deepEqual(meta('og:title'), [title], page);
    assert.deepEqual(meta('og:image:alt'), [title], page);
    assert.deepEqual(meta('twitter:image:alt'), [title], page);
    const [description, ...duplicates] = meta('og:description');
    assert.ok(description?.trim() && !duplicates.length, page);
    assert.deepEqual(meta('twitter:title'), [title], page);
    assert.deepEqual(meta('twitter:description'), [description], page);
    const canonical = `https://agentart.work/${page.replace(/(^|\/)index\.html$/, '$1')}`;
    assert.deepEqual(meta('og:url'), [canonical], page);
    const links = [...head.matchAll(/<link\b([^>]*)>/g)].map(tag => attributes(tag[1]));
    assert.deepEqual(links.filter(link => link.rel === 'canonical').map(link => link.href), [canonical], page);
    const [image] = meta('og:image');
    const filename = image?.match(/^https:\/\/agentart\.work\/assets\/share-cards\/([a-f0-9]{64}\.png)$/)?.[1];
    assert.ok(filename, page);
    assert.deepEqual(meta('og:image'), [image], page);
    assert.deepEqual(meta('twitter:image'), [image], page);
    assert.deepEqual(meta('og:image:width'), ['1200'], page);
    assert.deepEqual(meta('og:image:height'), ['630'], page);
    assert.ok(!images.has(filename), `${page} reused another page's image`);
    images.add(filename);
    const bytes = readFileSync(path.join(output, 'assets/share-cards', filename));
    assert.equal(bytes.subarray(0, 8).toString('hex'), '89504e470d0a1a0a', page);
    assert.equal(bytes.readUInt32BE(16), 1200, page);
    assert.equal(bytes.readUInt32BE(20), 630, page);
    assert.equal(createHash('sha256').update(bytes).digest('hex') + '.png', filename, page);
    assert.ok(bytes.length < 5_000_000, page);
  }
  assert.deepEqual(images, new Set(readdirSync(path.join(output, 'assets/share-cards'))));
});

test('the historical design study keeps its reviewed share card', () => {
  const filename = '69cd84d5281bcf582efebfa8c0d75ffa1db55cc5f7911056eb5756327f893d37.png';
  const expected = `https://agentart.work/assets/share-cards/${filename}`;
  const html = read('_site/style-demo/index.html');
  assert.ok(html.includes(`<meta property="og:image" content="${expected}">`));
  assert.ok(html.includes(`<meta name="twitter:image" content="${expected}">`));
  const card = readFileSync(path.join(root, '_site/assets/share-cards', filename));
  assert.equal(createHash('sha256').update(card).digest('hex') + '.png', filename);
});

const productionAnalyticsEnv = {
  CI: 'true', GITHUB_ACTIONS: 'true', GITHUB_REPOSITORY: 'agent-art-work/agentart.work',
  GITHUB_REF: 'refs/heads/main', GITHUB_EVENT_NAME: 'push',
  GITHUB_WORKFLOW_REF: 'agent-art-work/agentart.work/.github/workflows/pages.yml@refs/heads/main',
  AGENTART_DEPLOYMENT: 'production', AGENTART_ANALYTICS_ENABLED: 'true',
  AGENTART_ANALYTICS_MEASUREMENT_ID: 'G-0000000000',
};

test('unqualified manual collection stays off in every build context, including old production variables', () => {
  const saved = JSON.parse(read('site/analytics.json'));
  const off = { enabled: false, siteToken: null, production: false };
  for (const env of [{}, { CI: 'true' }, productionAnalyticsEnv,
    { ...productionAnalyticsEnv, AGENTART_CF_ENABLED: 'true', AGENTART_CF_SITE_TOKEN: 'a'.repeat(32) },
    { ...productionAnalyticsEnv, GITHUB_EVENT_NAME: 'pull_request' },
    { ...productionAnalyticsEnv, GITHUB_REF: 'refs/heads/preview' },
    { ...productionAnalyticsEnv, GITHUB_REPOSITORY: 'fork/site' }]) {
    assert.deepEqual(analyticsBuildConfig(saved, env), off);
    assert.deepEqual(analyticsBuildConfig(saved, env, '/preview'), off);
  }
  assert.throws(() => analyticsBuildConfig({ enabled: true, siteToken: 'a'.repeat(32) }));
  assert.throws(() => analyticsBuildConfig({ enabled: false, measurementId: null }));
  assert.doesNotMatch(read('.github/workflows/pages.yml'), /AGENTART_ANALYTICS_|AGENTART_CF_/);
});

test('public pages have no measurement controls or handlers; shared config remains OFF', () => {
  assert.equal(readdirSync(path.join(root, '_site/assets')).some(file => /^analytics[.-].*\.(?:mjs|js|css)$/.test(file)), false);
  for (const file of readdirSync(path.join(root, '_site'), { recursive: true }).filter(file => file.endsWith('.html'))) {
    const html = read(`_site/${file}`);
    assert.doesNotMatch(html, /site-privacy|privacy-information|analytics-notice|analytics-settings|analytics-status|data-analytics-action/);
    assert.doesNotMatch(html, /(?:src|href)=["'][^"']*assets\/analytics[.-]/);
    assert.doesNotMatch(html, /<(?:script|link|iframe)[^>]+(?:src|href)="https?:\/\/[^\"]*(?:google-analytics|googletagmanager|cloudflareinsights)/);
    if (!html.includes('class="site-footer"')) {
      assert.ok(!html.includes('id="analytics-config"'), 'isolated demos never start analytics');
      continue;
    }
    const config = JSON.parse(html.match(/<script type="application\/json" id="analytics-config">(.*?)<\/script>/)[1]);
    assert.deepEqual(config, { enabled: false, siteToken: null, production: false });
  }
});

test('the Blog is the single complete article feed, with record dates and evidence preserved', () => {
  const blog = read('_site/blog/index.html');
  const feed = one(blog, 'section', 'journal-feed');
  assert.equal(text(elements(feed.inner, 'a').find(link => link.attrs.href === `${base}/contribute/`).inner),
    'Contribute an article');
  assert.equal(feed.attrs.id, 'articles', 'article links land on the Blog feed');
  assert.deepEqual(postIdentities(feed.inner), expectedPosts(studies));
  assert.equal(text(one(blog, 'title').inner), 'Blog · Agent Art Work');
  assert.equal(text(one(blog, 'h1').inner), 'Articles, studies and working notes on Agent Art.');
  for (const [index, post] of elements(feed.inner, 'article', 'post-preview').entries()) {
    assert.ok(text(one(post.inner, 'p', 'post-meta').inner).includes(studies[index].status));
    assert.equal(text(one(post.inner, 'p', 'post-evidence').inner), studies[index].evidence);
  }
  for (const file of readdirSync(path.join(root, '_site'), { recursive: true }).filter(file => file.endsWith('.html'))) {
    if (file === 'blog/index.html' || file.startsWith('style-demo/')) continue;
    assert.equal(elements(read(`_site/${file}`), 'article', 'post-preview').length, 0,
      `${file}: the full article feed belongs only to Blog`);
  }
});

test('the homepage is the complete locked manifesto with shared footer and reference links', () => {
  const homepage = read('_site/index.html');
  const main = one(homepage, 'main');
  const manuscript = one(main.inner, 'article', 'home-manifesto');
  const expected = markdown.render(read('docs/MANIFESTO.md')).replace(/<h1>[\s\S]*?<\/h1>\n?/, '');
  assert.equal(text(one(manuscript.inner, 'h1').inner), 'Agent Art Manifesto');
  assert.equal(text(one(homepage, 'title').inner), 'Agent Art Manifesto · Agent Art Work');
  assert.equal(text(manuscript.inner), `Agent Art Manifesto ${text(expected)}`, 'render every word with its title');
  assert.deepEqual(elements(manuscript.inner, 'p').map(p => text(p.inner)),
    elements(expected, 'p').map(p => text(p.inner)), 'preserve all paragraph boundaries and order');
  assert.deepEqual(elements(manuscript.inner, 'strong').map(p => text(p.inner)),
    elements(expected, 'strong').map(p => text(p.inner)),
    'preserve the four approved bold paragraphs without nested emphasis');
  assert.equal(elements(homepage, 'header', 'site-header').length, 0);
  assert.equal(elements(homepage, 'footer', 'site-footer').length, 1);
  assert.equal(elements(main.inner, 'a').length, 0, 'no navigation interrupts the declaration');
  const bottom = one(homepage, 'footer', 'site-footer');
  assert.ok(bottom.start > homepage.indexOf('</main>'));
  const top = one(homepage, 'header', 'manifesto-top');
  assert.ok(top.start < main.start);
  const groups = elements(homepage, 'section', 'home-links');
  assert.equal(groups.length, 1);
  for (const group of groups) assert.equal(elements(group.inner, 'h2').length, 0);
  assert.equal(elements(top.inner, 'nav', 'home-reference').length, 0);
  assert.equal(elements(top.inner, 'a').length, 7);
  const homeBrand = one(top.inner, 'a', 'brand');
  assert.equal(text(homeBrand.inner), '');
  assert.equal(homeBrand.attrs['aria-label'], 'Agent Art Work home');
  assert.equal(bottom.inner, one(read('_site/agent-art/index.html'), 'footer', 'site-footer').inner,
    'home uses the same footer as regular pages');
  assert.ok(!elements(bottom.inner, 'a').some(link => link.attrs.href === `${base}/contribute/`),
    'article contribution belongs on Blog rather than in the global footer');
  const about = one(read('_site/about/index.html'), 'main');
  for (const destination of [`${base}/guidance/`, `${base}/ask-your-agent/`, `${base}/contribute/`,
    'https://github.com/agent-art-work',
    'https://github.com/agent-art-work/agentart.work']) {
    assert.ok(elements(about.inner, 'a').some(link => link.attrs.href === destination),
      `About preserves reference access to ${destination}`);
  }
  assert.ok(!elements(bottom.inner, 'a').some(link => link.attrs.href === `${base}/guidance/`),
    'optional research guidance is not a global footer destination');
  assert.equal(text(elements(about.inner, 'a').find(link => link.attrs.href === `${base}/guidance/`).inner),
    'Research guidance', 'current contextual links identify the research scope');
  assert.ok(!elements(about.inner, 'h2').some(heading => text(heading.inner) === 'Read with your Agent'),
    'About uses the shared Ask your Agent entry without a competing reading section');
  for (const destination of [`${base}/agent-access/`, `${base}/agent-index.json`]) {
    assert.ok(!elements(bottom.inner, 'a').some(link => link.attrs.href === destination),
      `technical access to ${destination} belongs under Ask your Agent`);
  }
  const ask = one(read('_site/ask-your-agent/index.html'), 'main');
  for (const [label, destination] of [
    ['Source retrieval and verification', `${base}/agent-access/`],
    ['Document index (JSON)', `${base}/agent-index.json`],
  ]) {
    assert.ok(elements(ask.inner, 'a').some(link => link.attrs.href === destination && text(link.inner) === label),
      `Ask your Agent preserves ${label}`);
  }
  assert.equal(bottom.attrs.id, 'articles', 'old /#articles links reach the footer');
  assert.ok(elements(bottom.inner, 'a').some(item => item.attrs.href === `${base}/blog/`),
    'the legacy fragment preserves a visible Blog link');
  assert.equal(one(homepage, 'section', 'site-reading').attrs.id, 'reading-heading');
  assert.ok(homepage.includes('title="Complete document"'), 'home advertises its canonical source download');
});

test('the shared reading utility keeps the complete canonical prompt in a native, initially closed disclosure', () => {
  const tokens = markdown.parse(read('docs/AGENT_ACCESS.md'), {});
  const heading = tokens.findIndex(token => token.type === 'inline' && token.content === 'A prompt to use');
  assert.notEqual(heading, -1);
  const canonical = tokens.slice(heading + 1).find(token => token.type === 'fence' && token.info === 'text');
  assert.ok(canonical, 'the access guide supplies the canonical prompt');
  for (const file of readdirSync(path.join(root, '_site'), { recursive: true }).filter(file => file.endsWith('.html'))) {
    const page = read(`_site/${file}`);
    if (!elements(page, 'nav', 'site-nav').length && file !== 'index.html') continue;
    const utility = one(page, 'section', 'site-reading');
    assert.ok(!('hidden' in utility.attrs), `${file}: the no-JavaScript reading utility remains available`);
    assert.equal([...page.matchAll(/\bid="agent-prompt"/g)].length, 1, file);
    const disclosure = one(utility.inner, 'details', 'hero-prompt');
    assert.equal(disclosure.attrs.id, 'agent-prompt-disclosure', file);
    assert.ok(!('open' in disclosure.attrs) && !('hidden' in disclosure.attrs),
      `${file}: the native disclosure starts closed but available without JavaScript`);
    assert.equal(text(one(disclosure.inner, 'summary').inner), 'Ask your Agent', file);
    const prompt = elements(disclosure.inner, 'pre').filter(item => item.attrs.id === 'agent-prompt');
    assert.equal(prompt.length, 1, `${file}: the full prompt remains inside the shared disclosure`);
    const copyButton = elements(disclosure.inner, 'button').filter(item => item.attrs.id === 'copy-agent-prompt');
    assert.equal(copyButton.length, 1, `${file}: copy remains available inside the expanded disclosure`);
    assert.equal(copyButton[0].attrs.type, 'button', file);
    const status = elements(disclosure.inner, 'p').filter(item => item.attrs.id === 'prompt-copy-status');
    assert.equal(status.length, 1, `${file}: copy status remains inside the disclosure`);
    assert.equal(status[0].attrs.role, 'status', file);
    assert.equal(decode(prompt[0].inner), canonical.content.replace(/\n$/, ''), file);
  }
});

test('reading controls mount before the manual disclosure and preserve the exact handoff-only public context', async () => {
  const homepage = read('_site/index.html');
  assert.ok(homepage.indexOf('id="ask-your-agent"') < homepage.indexOf('id="agent-prompt-disclosure"'));
  const assets = readingAssets();
  const { createReading } = await import('@agent-art/protocol/reading');
  const { default: work } = await import(pathToFileURL(path.join(root, `_site/assets/${assets.work}`)).href);
  const reading = createReading({ work });
  const canonical = read('docs/AGENT_ACCESS.md').match(/## A prompt to use\s+```text\n([\s\S]*?)\n```/)?.[1];
  for (const [client, protocol, parameter] of [
    ['codex-app', 'codex:', 'prompt'], ['claude-app', 'claude:', 'q'],
  ]) {
    const destination = new URL(reading.prepare({ client }).url);
    assert.equal(destination.protocol, protocol);
    assert.equal(destination.searchParams.get(parameter), canonical);
  }
  assert.equal(reading.prepare({ client: 'claude-app', conversation: 'existing' }).kind, 'manual');
  const integration = assets.integration;
  assert.ok(!integration.includes('/__bridge/'));
  const workRevision = createHash('sha256').update(read(`_site/assets/${assets.work}`)).digest('hex');
  const adapterRevision = createHash('sha256').update(integration).digest('hex');
  assert.ok(integration.includes(`'./agent-art-reading-work.${workRevision}.mjs'`),
    'Work revisions have distinct filenames on the static host');
  assert.ok(homepage.includes(`${base}/assets/agent-art-reading.${adapterRevision}.mjs`),
    'the homepage requests an immutable adapter filename');
  assert.match(integration, /import \{ mountReading \} from '\.\/agent-art-sdk\/0\.1\.5-alpha\.2\/reading-ui\.mjs'/);
  assert.ok(homepage.includes(`${base}/assets/agent-art-sdk/0.1.5-alpha.2/reading.css`),
    'SDK styles and relative module imports share the immutable version path');
  assert.ok(!existsSync(path.join(root, '_site/assets/agent-art-sdk/reading-ui.mjs')));
  assert.doesNotMatch(integration, /discoverClients|127\.0\.0\.1|__aap/, 'public adapter must not probe the visitor’s machine');
  assert.doesNotMatch(integration, /mountOpenGate|\.\/open-gate\.mjs/);
  assert.match(integration, /evidence: false/);
  assert.ok(!existsSync(path.join(root, '_site/assets/open-gate.mjs')));
  assert.ok(!existsSync(path.join(root, '_site/assets/open-gate.css')));
  assert.ok(!homepage.includes('assets/open-gate.css'));
  for (const file of ['index.mjs', 'clients.mjs', 'reading.mjs', 'reading-ui.mjs', 'reading.css', 'LICENSE']) {
    assert.equal(read(`_site/assets/agent-art-sdk/0.1.5-alpha.2/${file}`),
      read(`node_modules/@agent-art/protocol/${file}`));
  }
});

test('public reading alpha retains archive integrity and redistribution notice', () => {
  const design = JSON.parse(read('site/ask-your-agent-design.json'));
  const archive = readFileSync(path.join(root, design.integration.archive));
  assert.equal(archive.length, 18235);
  assert.equal(createHash('sha256').update(archive).digest('hex'), design.integration.sha256);
  const lock = JSON.parse(read('package-lock.json')).packages['node_modules/@agent-art/protocol'];
  assert.equal(lock.version, design.integration.version);
  assert.equal(lock.integrity, 'sha512-' + createHash('sha512').update(archive).digest('base64'));
  assert.equal(lock.resolved, 'file:' + design.integration.archive);
  const metadata = JSON.parse(read('node_modules/@agent-art/protocol/package.json'));
  assert.equal(metadata.license, 'MIT');
  assert.equal(metadata.version, design.integration.version);
  const notice = read(`_site/assets/agent-art-sdk/${metadata.version}/LICENSE`);
  assert.equal(notice, read('node_modules/@agent-art/protocol/LICENSE'));
  assert.match(notice, /MIT License/);
});

test('an upgrade retains the previous deployed SDK graph with exact archive bytes', () => {
  const policy = JSON.parse(read('site/sdk-asset-retention.json'));
  assert.equal(policy.policy, 'current-and-one-predecessor');
  assert.equal(policy.previous.length, 1);
  const previous = policy.previous[0];
  assert.equal(previous.version, '0.1.5-flat-label.1');
  assert.equal(previous.sha256, 'be292abbca9f934dbc75e4bbe6f544011251043a75a89de608f8cbb8c60d02ea');
  const archive = readFileSync(path.join(root, previous.archive));
  assert.equal(archive.length, 16803);
  assert.equal(createHash('sha256').update(archive).digest('hex'), previous.sha256);
  const directory = `_site/assets/agent-art-sdk/${previous.version}`;
  const files = ['index.mjs', 'clients.mjs', 'reading.mjs', 'reading-ui.mjs', 'reading.css', 'README.md'];
  assert.deepEqual(previous.notices, ['README.md']);
  assert.deepEqual(readdirSync(path.join(root, directory)).sort(), files.sort());
  assert.deepEqual(readdirSync(path.join(root, '_site/assets/agent-art-sdk')).sort(),
    ['0.1.5-alpha.2', previous.version].sort(), 'only current and one predecessor are published');
  for (const file of files) {
    const original = spawnSync('tar', ['-xOf', path.join(root, previous.archive), `package/${file}`]);
    assert.equal(original.status, 0, file);
    assert.deepEqual(readFileSync(path.join(root, directory, file)), original.stdout, file);
    if (file.endsWith('.mjs')) {
      for (const match of read(`${directory}/${file}`).matchAll(/from\s+['"]\.\/([^'"]+)['"]/g)) {
        assert.ok(files.includes(match[1]), `${file} dependency ${match[1]} remains in the same version`);
      }
    }
  }
  // Retention supplies dependencies to old cached adapters, never new pages.
  for (const file of readdirSync(path.join(root, '_site'), { recursive: true }).filter(file => file.endsWith('.html'))) {
    assert.ok(!read(`_site/${file}`).includes(`/agent-art-sdk/${previous.version}/`), file);
  }
  assert.ok(!readingAssets().integration.includes(previous.version));
});

test('legacy studies, lessons and Lab URLs redirect to the Blog with a visible fallback', () => {
  for (const route of ['studies/index.html', 'lessons/index.html', 'lab/index.html']) {
    const page = read(`_site/${route}`);
    assert.equal(elements(page, 'article', 'post-preview').length, 0, route);
    assert.equal(elements(page, 'div', 'lesson-list').length, 0, route);
    const metas = [...page.matchAll(/<meta\b([^>]*)>/g)].map(match => attributes(match[1]));
    const refresh = metas.filter(meta => meta['http-equiv']?.toLowerCase() === 'refresh');
    assert.equal(refresh.length, 1, route);
    const destination = refresh[0].content?.match(/^\s*0\s*;\s*url=(.+?)\s*$/i);
    assert.ok(destination, `${route} redirects immediately`);
    assert.equal(destination[1], `${base}/blog/`, route);
    const links = [...page.matchAll(/<link\b([^>]*)>/g)].map(match => attributes(match[1]));
    assert.deepEqual(links.filter(link => link.rel === 'canonical').map(link => link.href), [`${base}/blog/`], route);
    const fallback = elements(one(page, 'main').inner, 'a')
      .filter(link => link.attrs.href === `${base}/blog/`);
    assert.ok(fallback.some(link => text(link.inner) && !('hidden' in link.attrs)
      && link.attrs['aria-hidden'] !== 'true'), `${route} has a readable fallback`);
  }
});

test('the legacy manifesto URL redirects to its complete home-page edition', () => {
  const page = read('_site/manifesto/index.html');
  const metas = [...page.matchAll(/<meta\b([^>]*)>/g)].map(match => attributes(match[1]));
  const refresh = metas.filter(meta => meta['http-equiv']?.toLowerCase() === 'refresh');
  assert.equal(refresh.length, 1);
  assert.equal(refresh[0].content, `0;url=${base}/`);
  const links = [...page.matchAll(/<link\b([^>]*)>/g)].map(match => attributes(match[1]));
  assert.deepEqual(links.filter(link => link.rel === 'canonical').map(link => link.href), [`${base}/`]);
  const fallback = elements(one(page, 'main').inner, 'a')
    .filter(link => link.attrs.href === `${base}/`);
  assert.ok(fallback.some(link => text(link.inner) && !('hidden' in link.attrs)
    && link.attrs['aria-hidden'] !== 'true'), 'keep a readable home link if automatic navigation is disabled');
  assert.doesNotMatch(text(one(page, 'main').inner), /We are learning what it means to be answered/,
    'the legacy route no longer publishes a duplicate manifesto');
});

test('Agent Art Work navigation and the shared reading utility serve every site page', () => {
  let checked = 0;
  for (const file of readdirSync(path.join(root, '_site'), { recursive: true }).filter(file => file.endsWith('.html'))) {
    const page = read(`_site/${file}`);
    const navigation = elements(page, 'nav', 'site-nav');
    if (!navigation.length && file !== 'index.html') continue; // The isolated style demonstration has its own controls.
    if (file !== 'index.html') {
      assert.equal(navigation.length, 1, file);
      const links = elements(navigation[0].inner, 'a');
      assert.deepEqual(links.map(link => link.attrs.href), [
        `${base}/agent-art/`, `${base}/protocol/`, `${base}/create/`,
        `${base}/works/`, 'https://github.com/agent-art-work', 'https://x.com/AgentArt_work',
      ], file);
      assert.deepEqual(links.map(link => text(link.inner)),
        ['Agent Art', 'Protocol', 'Create', 'Works', 'GitHub', 'X'], file);
      const brand = one(one(page, 'header', 'site-header').inner, 'a', 'brand');
      assert.equal(brand.attrs.href, `${base}/`, file);
      assert.equal(brand.attrs['aria-label'], 'Agent Art Work home', file);
      assert.equal(text(brand.inner), '', `${file}: logo only`);
      assert.equal([...brand.inner.matchAll(/<img\b/g)].length, 1, file);
    }
    assert.ok(elements(page, 'a').every(link => link.attrs.href !== `${base}/manifesto/`),
      `${file}: site links lead directly to the canonical home page`);
    for (const menu of elements(page, 'nav', 'home-navigation')) {
      assert.ok(elements(menu.inner, 'a').every(link => text(link.inner) !== 'Manifesto'),
        `${file}: omit the redundant Manifesto navigation item`);
    }
    assert.ok(text(one(page, 'title').inner).includes('Agent Art Work'), file);
    const utility = one(page, 'section', 'site-reading');
    assert.ok(utility.start > page.indexOf('</main>'), `${file}: reading follows page content`);
    assert.ok(utility.start < one(page, 'footer', 'site-footer').start);
    assert.equal(utility.attrs.id, 'reading-heading', file);
    assert.equal(utility.attrs['aria-label'], 'Ask your Agent', file);
    assert.equal([...utility.inner.matchAll(/\bid="ask-your-agent"/g)].length, 1, file);
    assert.ok(utility.inner.indexOf('id="ask-your-agent"') < utility.inner.indexOf('id="agent-prompt-disclosure"'),
      `${file}: the compact button precedes its manual fallback`);
    const scripts = elements(page, 'script');
    assert.equal(scripts.filter(script => script.attrs.src === `${base}/assets/copy-prompt.js`).length, 1, file);
    assert.equal(scripts.filter(script => script.attrs.src === `${base}/assets/${readingAssets().adapter}`).length, 1, file);
    const footer = one(page, 'footer', 'site-footer');
    const footerLinks = elements(footer.inner, 'a');
    assert.deepEqual(footerLinks.map(link => link.attrs.href), [`${base}/blog/`, `${base}/about/`, `${base}/ask-your-agent/`], file);
    assert.ok(page.includes('<meta name="twitter:site" content="@AgentArt_work">'), file);
    assert.ok(page.includes(`${base}/assets/agent-art-sdk/0.1.5-alpha.2/reading.css`), file);
    checked += 1;
  }
  assert.ok(checked > studies.length, 'check the reading pages as well as the articles');
});

test('the manifesto preserves the locked manuscript, complete paragraph order and four bold paragraphs', () => {
  const source = read('docs/MANIFESTO.md');
  const locked = read('drafts/agent-art-manifesto/2026-10-23-locked-manifesto-v2.md');
  assert.equal(source, locked, 'publication source must preserve the exact approved manuscript');
  const page = read('_site/index.html');
  assert.equal(text(one(page, 'h1').inner), 'Agent Art Manifesto');
  const prose = one(page, 'article', 'home-manifesto');
  const expected = markdown.render(locked).replace(/<h1>[\s\S]*?<\/h1>\n?/, '');
  assert.equal(text(prose.inner), `Agent Art Manifesto ${text(expected)}`, 'render every word of the locked manifesto');
  assert.deepEqual(elements(prose.inner, 'p').map(paragraph => text(paragraph.inner)),
    elements(expected, 'p').map(paragraph => text(paragraph.inner)),
    'preserve the manuscript’s paragraph boundaries and sequence');
  const emphaticTurns = [
    'We are learning what it means to be answered by something we made.',
    'If an Agent can think better than I can, what do I do? Who am I?',
    'We make Agent Art from this encounter.',
    'Face another intention. Give this age a form.',
  ];
  assert.deepEqual(elements(prose.inner, 'strong').map(item => text(item.inner)), emphaticTurns);
  assert.deepEqual(elements(prose.inner, 'p')
    .filter(paragraph => elements(paragraph.inner, 'strong').length === 1)
    .map(paragraph => text(paragraph.inner)), emphaticTurns,
  'each emphatic turn remains its own complete paragraph');
  assert.ok(elements(one(page, 'header', 'manifesto-top').inner, 'a')
    .some(link => link.attrs.href === `${base}/agent-art/` && text(link.inner)),
  'the manifesto leads readers to the separate definition');
});

test('the Agent Art companion carries the definition without inserting it into the manifesto', () => {
  const definition = 'Agent Art is art in which an Agent’s intention enters the work as an artistic contribution alongside human intention.';
  const page = read('_site/agent-art/index.html');
  assert.equal(text(one(page, 'h1').inner), 'Agent Art');
  const prose = one(page, 'div', 'prose');
  assert.ok(text(prose.inner).includes(definition), 'give readers the complete formal definition');
  assert.ok(!text(one(read('_site/index.html'), 'article', 'home-manifesto').inner).includes(definition),
    'the manifesto and companion retain their distinct editorial purposes');
  assert.ok(elements(page, 'a').some(link => link.attrs.href === `${base}/`
    && link.attrs['aria-label'] === 'Agent Art Work home'),
  'the companion connects back to the home-page manifesto through the site logo');
});

test('the shared symbol belongs to the definition, separate from the site logo', () => {
  const page = read('_site/agent-art/index.html');
  const note = one(page, 'aside', 'art-symbol');
  assert.equal(note.attrs.id, 'symbol');
  assert.equal(one(note.inner, 'span', 'art-glyph').inner, '\uA733');
  assert.match(text(note.inner), /shared symbol for Agent Art/);
  const opening = page.indexOf('takes form through what each participant seeks');
  assert.ok(opening > 0 && opening < note.start);
  assert.ok(note.start < page.indexOf('id="why-intention-matters"'));
  assert.match(read('_site/documents/docs-agent-art.json'), /ꜳ/);
  assert.ok(!one(page, 'header', 'global-top').inner.includes('ꜳ'));
  assert.ok(!one(page, 'footer', 'site-footer').inner.includes('ꜳ'));
  assert.ok(page.includes('rel="icon" href="' + base + '/assets/logo.svg?v=off-grid-2px-1"'));
});

test('reading pages keep fixed typography and follow the system appearance', () => {
  assert.ok(!existsSync(path.join(root, '_site/assets/font-picker.js')), 'do not publish the retired preference script');
  const stylesheet = read('_site/assets/site.css');
  assert.match(stylesheet, /--site-font:\s*"PT Mono",\s*"Courier New",\s*monospace\s*;/);
  assert.match(stylesheet, /--site-weight:\s*400\s*;/);
  assert.match(stylesheet, /--texture-image:\s*radial-gradient\(/, 'keep the selected dots background without JavaScript');
  assert.match(stylesheet, /color-scheme:\s*light dark\s*;/);
  assert.ok(existsSync(path.join(root, '_site/assets/fonts/pt-mono/PTM55FT.ttf')), 'serve the selected font locally');
  for (const file of readdirSync(path.join(root, '_site'), { recursive: true }).filter(file => file.endsWith('.html') && !file.startsWith('style-demo/'))) {
    const page = read(`_site/${file}`);
    const defaults = one(page, 'html').attrs;
    assert.doesNotMatch(page, /id="site-theme"|class="theme-switch"/, file);
    assert.equal(defaults['data-font'], 'pt-mono', file);
    assert.equal(defaults['data-weight'], '400', file);
    assert.equal(defaults['data-texture'], 'dots', file);
    assert.equal(elements(page, 'details', 'font-panel').length, 0, `${file}: omit the appearance panel`);
    assert.doesNotMatch(page, /\bid="(?:font-panel|font-current|weight-current|texture-current)"/, file);
    const inputs = [...page.matchAll(/<input\b([^>]*)>/g)].map(match => attributes(match[1]));
    assert.ok(inputs.every(input => !['site-font', 'site-weight', 'site-texture'].includes(input.name)),
      `${file}: omit preference controls`);
    const scripts = elements(page, 'script');
    assert.ok(scripts.every(script => !/(?:^|\/)font-picker\.js(?:[?#]|$)/.test(script.attrs.src ?? '')),
      `${file}: do not load the preference script`);
    assert.ok(scripts.every(script => !/agent-art-lab:(?:font|weight|texture)/.test(script.inner)),
      `${file}: saved choices cannot override the fixed appearance`);
  }
});

test('article pages retain complete source text and identify dates as record dates', () => {
  for (const study of studies) {
    const page = read(`_site/${route(study)}`);
    const article = one(page, 'article', 'blog-article');
    assert.equal(one(article.inner, 'a', 'article-back').attrs.href, `${base}/blog/`, study.source);
    const meta = one(article.inner, 'p', 'article-meta');
    assert.equal(one(meta.inner, 'time').attrs.datetime, study.date, study.source);
    assert.match(text(meta.inner), /Record date:/);
    assert.doesNotMatch(text(meta.inner), /\b(?:published|updated)\b/i);
    assert.ok(text(meta.inner).includes(study.status), `keep the status for ${study.source}`);
    const expected = markdown.render(read(study.source)).replace(/<h1>[\s\S]*?<\/h1>\n?/, '');
    assert.equal(text(one(article.inner, 'div', 'prose').inner), text(expected),
      `retain the complete source body and limits for ${study.source}`);
  }
});

test('adjacent article links follow the catalogue order and stop at both boundaries', () => {
  for (const [index, study] of studies.entries()) {
    const page = read(`_site/${route(study)}`);
    const navigation = one(page, 'nav', 'article-pagination');
    const actual = elements(navigation.inner, 'a').map(link => ({ rel: link.attrs.rel, href: link.attrs.href }));
    const expected = [];
    if (index > 0) expected.push({ rel: 'prev', href: href(studies[index - 1]) });
    if (index < studies.length - 1) expected.push({ rel: 'next', href: href(studies[index + 1]) });
    assert.deepEqual(actual, expected, `adjacent records for ${study.source}`);
  }
});

test('Works preserves artist attribution, study status and example limits outside the Blog', () => {
  const page = read('_site/works/index.html');
  const entries = elements(page, 'section', 'work-entry');
  assert.deepEqual(entries.map(entry => text(one(entry.inner, 'h2').inner)), ['THOUGHT', 'WILL', 'AWA']);
  assert.match(text(entries[0].inner), /Inshell · Individual · Current practice/);
  for (const entry of entries.slice(1)) assert.match(text(entry.inner), /Inshell · .* · Study/);
  assert.match(text(entries[0].inner), /not a verified creation record or evidence of a minted work/);
  const images = [...page.matchAll(/<img\b([^>]*)>/g)].map(match => attributes(match[1]));
  const example = images.find(image => image.src === `${base}/assets/works/thought-example.svg`);
  assert.ok(example, 'serve the documented SVG under either site base path');
  assert.match(example.alt, /Human: What if the future stays unclear\? Agent: Then choose the next visible kindness\./);
  assert.equal(createHash('sha256').update(readFileSync(path.join(root, 'site/assets/works/thought-example.svg'))).digest('hex'),
    '467d7167138174d23882bf2f364bcf93ddfe276d6d330c18d1e535fda3ba0104', 'preserve the inspected documentation example');
  const active = elements(one(page, 'nav', 'site-nav').inner, 'a').filter(a => a.attrs['aria-current'] === 'page');
  assert.deepEqual(active.map(a => text(a.inner)), ['Works']);
  assert.ok(studies.every(study => study.source !== 'docs/WORKS.md'), 'showroom is not an article record');
});

test('manifesto, definition and public explanations are complete indexed documents alongside retained records', () => {
  const index = JSON.parse(read('_site/agent-index.json'));
  assert.equal(index.schema, 'agent-art-lab.index/v1', 'the website rename does not migrate the reader contract');
  const retainedRoutes = {
    guidance: 'guidance/', 'findings-register': 'findings/', contributing: 'contribute/',
    'research-readme': 'research/', 'docs-boundaries': 'boundaries/',
    'docs-agent-access': 'agent-access/', 'docs-ask-your-agent': 'ask-your-agent/',
    'templates-project': 'templates/project.html', 'templates-study': 'templates/study.html',
    'projects-thought-readme': 'projects/thought/', 'projects-pulse-readme': 'projects/pulse/',
    'projects-agent-handoff-readme': 'projects/agent-handoff/',
  };
  for (const [id, route] of Object.entries(retainedRoutes)) {
    const entry = index.documents.find(document => document.id === id);
    assert.ok(entry, `retain the existing document identity ${id}`);
    assert.equal(entry.page, `${base}/${route}`);
    assert.equal(entry.download.url, `${base}/documents/${id}.json`);
  }
  for (const study of studies) {
    assert.ok(index.documents.some(document => document.source.path === study.source && document.page === href(study)),
      `retain the article URL ${study.source}`);
  }
  for (const [source, route, id] of [
    ['docs/MANIFESTO.md', '', 'docs-manifesto'],
    ['docs/AGENT_ART.md', 'agent-art/', 'docs-agent-art'],
    ['docs/WORKS.md', 'works/', 'docs-works'],
    ['docs/PROTOCOL.md', 'protocol/', 'docs-protocol'],
    ['docs/CREATE.md', 'create/', 'docs-create'],
    ['docs/AGENT_ART_WORK.md', 'about/', 'docs-agent-art-work'],
  ]) {
    const descriptor = index.documents.find(document => document.id === id);
    assert.ok(descriptor, `index the reviewed public source ${source}`);
    assert.equal(descriptor.page, `${base}/${route}`);
    assert.equal(descriptor.source.path, source);
    const page = read(`_site/${route}index.html`);
    const expected = markdown.render(read(source)).replace(/<h1>[\s\S]*?<\/h1>\n?/, '');
    const content = source === 'docs/MANIFESTO.md'
      ? one(page, 'article', 'home-manifesto').inner.replace(/<h1\b[^>]*>[\s\S]*?<\/h1>/, '')
      : one(page, 'div', 'prose').inner;
    assert.equal(text(content), text(expected), `retain complete ${source} explanations and limits`);
    const sourceBytes = readFileSync(path.join(root, source));
    const sourceHash = createHash('sha256').update(sourceBytes).digest('hex');
    assert.equal(descriptor.source.sha256, sourceHash, source);
    assert.equal(descriptor.source.byteLength, sourceBytes.length, source);
    assert.equal(descriptor.revision, `sha256:${sourceHash}`, source);
    assert.equal(descriptor.download.url, `${base}/documents/${id}.json`, source);
    const downloadBytes = readFileSync(path.join(root, `_site/documents/${id}.json`));
    assert.equal(descriptor.download.sha256, createHash('sha256').update(downloadBytes).digest('hex'), source);
    assert.equal(descriptor.download.byteLength, downloadBytes.length, source);
    assert.equal(JSON.parse(downloadBytes.toString('utf8')).content, sourceBytes.toString('utf8'),
      `the complete ${source} source survives the agent download`);
  }
  for (const descriptor of index.documents) {
    assert.ok(!descriptor.source.path.startsWith('../'), 'export only this repository’s reviewed public sources');
    assert.equal(descriptor.source.url, `https://github.com/agent-art-work/agentart.work/blob/main/${descriptor.source.path}`);
    const document = JSON.parse(read(`_site/documents/${descriptor.id}.json`));
    assert.equal(document.schema, 'agent-art-lab.document/v1');
    assert.equal(document.id, descriptor.id);
    assert.equal(document.source.url, descriptor.source.url);
  }
});

test('the artwork creation entry is discoverable without replacing the reading component', () => {
  const page = read('_site/create/index.html');
  const title = 'Make something your Agent can change.';
  assert.equal(text(one(page, 'h1').inner), title);
  assert.match(page, /id="make-a-work-with-your-agent"/, 'the original Create fragment still works');
  assert.equal(elements(page, 'article', 'overview-page').length, 1);
  assert.equal(elements(page, 'aside', 'toc').length, 0);
  for (const route of ['protocol/', 'about/', 'ask-your-agent/']) {
    assert.ok(elements(one(read(`_site/${route}index.html`), 'div', 'prose').inner, 'a')
      .some(a => a.attrs.href === `${base}/create/`), `${route} points to creation`);
  }
  const active = elements(one(page, 'nav', 'site-nav').inner, 'a').filter(a => a.attrs['aria-current'] === 'page');
  assert.deepEqual(active.map(a => a.attrs.href), [`${base}/create/`]);
  assert.ok(read('_site/llms.txt').includes(`[${title}](${base}/documents/docs-create.json)`));
  assert.equal(elements(page, 'section', 'site-reading').length, 1);
  const index = JSON.parse(read('_site/agent-index.json'));
  assert.equal(index.documents.find(d => d.id === 'docs-create').title, title);
  assert.ok(index.documents.some(d => d.id === 'docs-ask-your-agent'));
  assert.ok(index.documents.some(d => d.id === 'docs-agent-access'));
});

test('Create shows the scripted line and its explanation before the Agent handoff', () => {
  const prose = one(read('_site/create/index.html'), 'div', 'prose').inner;
  const action = prose.indexOf('<div class="create-agent-action">');
  assert.ok(action > 0 && action < prose.indexOf('id="start-with-a-small-encounter"'));
  const opening = text(prose.slice(0, action));
  assert.match(opening, /Porch Light · A scripted example.*Who is it waiting for\?/);
  assert.match(opening, /“Leave the porch light on for the snow\.”.*“I want the snow to be the one coming home\.”.*Would you show the second sentence\?/);
});

function artworkSection(page, id) {
  const match = page.match(new RegExp(`<h([23]) id="${id}">[\\s\\S]*?<\\/h\\1>([\\s\\S]*?)(?=<h[23]\\b|$)`));
  assert.ok(match, `missing release section ${id}`);
  return match[2];
}

const artworkProtocolRepository = 'https://github.com/agent-art-work/agent-art-protocol';

// Pins reviewed against each release's PUBLICATION.json, BUNDLE.json and QUALIFICATION.json.
// Keeping them paired catches a valid Linux archive accidentally placed under macOS.
const artworkPlatforms = [
  {
    id: 'macos-arm64', tag: 'artwork-macos-alpha.6', commit: '892a880cf1c31dca1190f9ead484fa10a486dba1',
    pkg: '@agent-art/artwork-sdk@0.0.0-alpha.5.macos.1',
    bytes: '154,729', sha256: '49cb816d59d7192696c90fb8f82db34089c732c06a8063f8a000cd947a8312ea',
    limits: /writable private directory on a local macOS arm64 volume.*macOS offers no planned transfer/,
  },
  {
    id: 'linux-arm64', tag: 'artwork-linux-alpha.6', commit: 'fbacfe4f2ae26eefdb23871f875bae8594189251',
    pkg: '@agent-art/artwork-sdk@0.0.0-alpha.5.linux.1',
    bytes: '162,509', sha256: 'e2825420f6f0163e98d2a30a9c866811c4cefab705d6d52f8e79c445ddeb1f6e',
    limits: /Ubuntu 24\.04\.5 LTS arm64 and a non-root writer on private guest-local ext4.*same host, mount and UID.*lost disk or cross-host recovery/,
  },
];

const alpha5Platforms = [
  {
    id: 'macos-alpha5', tag: 'artwork-macos-alpha.5', commit: 'aac88862f69dfb0bd2e2e44ec8297be7821326c5',
    pkg: '@agent-art/artwork-sdk@0.0.0-alpha.5.macos.1',
    bytes: '150,465', sha256: '9bf1fc4b20d6000140140aa1d49b39375449bbe2588dc842197f382eeda92908',
    limits: /writable private directory on a local macOS arm64 volume.*macOS offers no planned transfer/,
  },
  {
    id: 'linux-alpha5', tag: 'artwork-linux-alpha.5', commit: '9bf81022e9a200be1a036b64213fe61f9896edb0',
    pkg: '@agent-art/artwork-sdk@0.0.0-alpha.5.linux.1',
    bytes: '158,384', sha256: '9bde3c9d6d57cdb5527f971d09a5a653504ced44200ad5fc0e99ac138f4a121f',
    limits: /Ubuntu 24\.04\.5 LTS arm64 and a non-root writer on private guest-local ext4.*same host, mount and UID.*lost disk or cross-host recovery/,
  },
];

const alpha4Platforms = [
  {
    id: 'macos-alpha4', tag: 'artwork-macos-alpha.4', commit: 'cfc3c1bd59b163ddff73900c93eeb33a606899a6',
    pkg: '@agent-art/artwork-sdk@0.0.0-alpha.4.macos.2',
    bytes: '512,989', sha256: 'a8bec010f89150ecfe6eb4ed5a8b1e90b0a978872640a3bb9da3beae62fa6cf4',
    limits: /writable private directory on a local macOS arm64 volume/,
  },
  {
    id: 'linux-alpha4', tag: 'artwork-linux-alpha.4', commit: 'b5112449ed244f79c88368bfea49e9ca7e3ec43b',
    pkg: '@agent-art/artwork-sdk@0.0.0-alpha.4.linux.2',
    bytes: '521,208', sha256: '17a48c00b55c4dd3427b90192990822adb6a7be2695806c86bcdb5a78d5cca7d',
    limits: /Ubuntu 24\.04\.5 LTS arm64 and a non-root writer on private guest-local ext4.*same device and UID.*lost disk or cross-host recovery/,
  },
];

for (const platform of [...artworkPlatforms, ...alpha5Platforms, ...alpha4Platforms]) {
  test(`${platform.tag} keeps its download, integrated package and qualified cohort together`, () => {
    const body = artworkSection(read('_site/create/index.html'), platform.id);
    const bodyText = text(body);
    const guides = alpha4Platforms.includes(platform)
      ? ['INSTALL.md', 'GUIDE.md', 'QUALIFICATION.json']
      : ['INSTALL.md', 'CREATE.md', 'RELEASE-NOTES.md', 'HISTORY.md', 'QUALIFICATION.json'];
    if (artworkPlatforms.includes(platform)) {
      guides.push('CREATE.md#keep-the-line-or-decline', 'CREATE.md#before-handing-the-work-back');
    }
    const expected = [
      `${artworkProtocolRepository}/releases/tag/${platform.tag}`,
      `${artworkProtocolRepository}/releases/download/${platform.tag}/agent-art-${platform.tag}.tar.gz`,
      `${artworkProtocolRepository}/releases/download/${platform.tag}/BUNDLE.json`,
      ...guides.map(file => `${artworkProtocolRepository}/blob/${platform.commit}/releases/${platform.tag}/${file}`),
    ];
    assert.deepEqual(new Set(elements(body, 'a').map(link => link.attrs.href)), new Set(expected));
    assert.ok(bodyText.includes(platform.pkg));
    const packages = bodyText.match(/@agent-art\/artwork-sdk@[^ ]+/g);
    assert.deepEqual(packages, [platform.pkg]);
    assert.doesNotMatch(bodyText, /@agent-art\/participation-account/);
    assert.ok(bodyText.includes(`${platform.bytes} bytes`));
    assert.equal(text(one(body, 'pre').inner), platform.sha256);
    assert.match(bodyText, platform.limits);
  });
}

test('Porch Light leads the current release and earlier links remain available', () => {
  const page = read('_site/create/index.html');
  const artworkLinks = elements(page, 'a').map(link => link.attrs.href)
    .filter(href => href.startsWith(artworkProtocolRepository) && /artwork-/.test(href));
  assert.ok(artworkLinks.length > 10);
  assert.ok(artworkLinks.every(href => !/\/(?:main|latest)(?:\/|$)/.test(href)));
  assert.ok(artworkLinks.every(href => /artwork-(?:macos|linux)-alpha\.[3456]/.test(href)));
  for (const platform of ['macos', 'linux']) {
    const tag = `artwork-${platform}-alpha.3`;
    assert.ok(artworkLinks.includes(`${artworkProtocolRepository}/releases/tag/${tag}`));
    assert.ok(artworkLinks.includes(`${artworkProtocolRepository}/releases/download/${tag}/agent-art-${tag}.tar.gz`));
  }
  const body = text(page);
  assert.match(body, /At dusk a porch light comes on.*first Artwork SDK example/);
  assert.ok(page.indexOf('id="start-with-porch-light"') > 0);
  assert.ok(page.indexOf('id="start-with-porch-light"') < page.indexOf('id="choose-your-platform"'));
  const porch = text(artworkSection(page, 'start-with-porch-light'));
  assert.match(porch, /alpha\.6 download is for fresh Works only/i);
  assert.match(porch, /same scripted Gesture.*\/gestures.*G3 copy in memory.*no submission Receipt/);
  assert.match(porch, /\/participation\/owner.*same G3 Act at the same address.*separate submission Receipt/);
  assert.match(porch, /reopens.*\/participation.*private v2 Receipt.*binding to the Act.*removes the Work/);
  assert.match(porch, /Receipt records the submission outcome.*Artistic acceptance, who ran a model and an Agent’s private intention need other evidence/);
  const fresh = text(page.split('id="verify-an-existing-work"')[0]);
  assert.doesNotMatch(fresh, /\/draft1\/account|\/mcp|@agent-art\/participation-account/);
  assert.match(fresh, /no separate account install or npm registry release/i);
  assert.match(fresh, /Node 22\.23\.4 with SQLite 3\.53\.4, npm 10\.9\.9 and Python 3\.12/);
  const existing = text(artworkSection(page, 'verify-an-existing-work'));
  assert.match(existing, /cannot open or upgrade Draft 1, native v1 or mixed stores/);
  assert.match(existing, /original owner.*platform lock.*verifier.*native v1 Receipt.*alpha\.4.*mixed store.*both historical views/);
  const draft = text(artworkSection(page, 'if-you-already-use-draft-1'));
  assert.match(draft, /@agent-art\/artwork-sdk\/draft1\/account.*\/collect.*\/local-inspection/);
  assert.match(draft, /Installing alpha\.4 did not migrate records.*alpha\.5 SDK omits.*package root.*\/owner.*\/mcp/);
  assert.match(body, /Each retains its own published alpha\.2 packages and lock/);
  assert.match(body, /not a new package version or stable Protocol standard/);
  assert.match(body, /prepared-unpublished.*later publication/);
  assert.match(body, /Reading releases and this site’s existing reading assets and retained cache routes are unchanged/);
});

test('the three public imports and two decoded size budgets stay separate', () => {
  const section = artworkSection(read('_site/create/index.html'), 'a-shared-foundation');
  assert.deepEqual(elements(section, 'code').map(item => text(item.inner))
    .filter(name => name.startsWith('@agent-art/artwork-sdk/')), [
    '@agent-art/artwork-sdk/gestures',
    '@agent-art/artwork-sdk/participation',
    '@agent-art/artwork-sdk/participation/owner',
  ]);
  assert.match(text(section), /G3 format and Act addresses are unchanged.*controls, requests and Receipts use v2/);
  assert.match(text(section), /Portable G3 160,000 bytes 524,288 bytes Native participation 65,536 bytes 131,072 bytes/);
});

test('Stated intention and Two-Work reuse distinguish reflection, reuse, import and access', () => {
  const page = read('_site/create/index.html');
  const examples = text(artworkSection(page, 'try-the-examples-in-order'));
  assert.match(examples, /After Porch Light, try Stated intention.*reflection has its own Act and Receipt/);
  assert.match(examples, /Two-Work reuse.*optional Context.*broken underline.*sets them aside.*original SVG byte for byte/);
  assert.match(examples, /Permission to reuse.*permission to import.*reader access are separate.*source note grants no access/);
  assert.match(examples, /scripted choices.*offline.*no Agent calls/);
  const walkthroughLinks = elements(page, 'a').map(link => link.attrs.href);
  for (const { tag, commit } of alpha4Platforms) {
    assert.ok(walkthroughLinks.includes(`${artworkProtocolRepository}/blob/${commit}/releases/${tag}/TWO-WORK.md`));
  }
  assert.ok(walkthroughLinks.includes(`${artworkProtocolRepository}/blob/ccbd3568400e028aecb400a890c02aa3246fce9d/releases/artwork-macos-alpha.3/TWO-WORK.md`));
  assert.ok(walkthroughLinks.includes(`${artworkProtocolRepository}/blob/artwork-linux-alpha.3/releases/artwork-linux-alpha.3/TWO-WORK.md`));
  const protocol = text(read('_site/protocol/index.html'));
  assert.match(protocol, /Porch Light.*Stated intention and Two-Work reuse.*scripted.*offline/);
  assert.match(protocol, /matching archive and lock.*npm offline.*no npm registry release/);
  assert.match(protocol, /Reuse, import and reader access each need their own permission/);
  assert.match(protocol, /alpha\.6 download is for fresh Works only.*cannot open or upgrade Draft 1, native v1 or mixed stores/);
});

test('the public knowledge export carries the exact current platform instructions and hashes', () => {
  const index = JSON.parse(read('_site/agent-index.json'));
  for (const id of ['docs-create', 'docs-protocol', 'docs-agent-art-work']) {
    const descriptor = index.documents.find(document => document.id === id);
    assert.ok(descriptor, `missing ${id}`);
    const envelope = JSON.parse(read(`_site/documents/${id}.json`));
    if (id === 'docs-agent-art-work') {
      assert.match(envelope.content.replace(/\s+/g, ' '), /fresh Work.*macOS or Linux alpha\.6 download.*alpha\.5 SDK and lock/);
    } else {
      for (const { tag } of artworkPlatforms) assert.ok(envelope.content.includes(tag), `${id} omits ${tag}`);
    }
    assert.ok(!envelope.content.includes('artwork-alpha.1'));
    assert.ok(read('_site/llms.txt').includes(descriptor.download.url));
  }
  const { revision, ...unsignedIndex } = index;
  const serializedIndex = JSON.stringify(unsignedIndex, null, 2) + '\n';
  assert.equal(revision, `sha256:${createHash('sha256').update(serializedIndex).digest('hex')}`);
});

test('the builder checks distinguish the choice from the wall text in Create and its export', () => {
  const page = read('_site/create/index.html');
  const encounter = text(artworkSection(page, 'start-with-a-small-encounter'));
  assert.match(encounter, /leave the line up both times.*reader with permission.*tell apart/);
  assert.match(encounter, /one edit.*try the encounter again.*visitor’s view.*private evidence separately/);
  const checks = text(artworkSection(page, 'a-check-for-the-builder'));
  assert.match(checks, /\/gestures.*your own rules.*only two replies produce Acts/);
  assert.match(checks, /keep as the payload of a material Act.*decline as a refusal Act.*Omit the payload/);
  assert.match(checks, /timeout, cancellation, missing answer or unusable reply produces no Act/);
  assert.match(checks, /Show visitors just the line.*bundle private.*original line and the exact reply/);
  assert.match(checks, /full Act address separately.*expected address.*check the form before.*payload/);
  assert.match(checks, /Porch Light companion.*scripted visits in memory/);
  const revision = text(artworkSection(page, 'change-the-line-and-try-again'));
  assert.match(revision, /public text.*sdk_node artist\/keep-or-refuse\.mjs.*At dawn, a single footprint/);
  assert.match(revision, /new Work revision.*original stays.*discards its records on exit.*terminal private/);
  assert.match(revision, /checklist.*inspect originals.*share a copy.*no submission Receipt/);
  assert.match(revision, /cannot invite a participant, withdraw access or recover a lost reply.*find the original operation before sending/);
  const source = JSON.parse(read('_site/documents/docs-create.json')).content;
  assert.equal(source, read('docs/CREATE.md'));
  assert.match(text(page), /alpha\.6 names the download.*alpha\.5 SDK package and lock byte for byte/i);
  assert.match(text(read('_site/protocol/index.html')), /Porch Light companion.*material Act.*refusal Act.*No usable reply means no Act.*no submission Receipt/);
});

test('Create’s desktop handoff and fallback use the visible alpha.6 installation guides', () => {
  const page = read('_site/create/index.html');
  const adapterPath = elements(page, 'script').map(script => script.attrs.src)
    .find(src => /\/agent-art-create\.[a-f0-9]{64}\.mjs$/.test(src ?? ''));
  assert.ok(adapterPath, 'Create selects its immutable creation entry');
  const adapter = read(`_site/${adapterPath.slice(base.length + 1)}`);
  const workName = adapter.match(/from '\.\/(agent-art-create-work\.[a-f0-9]{64}\.mjs)'/)?.[1];
  assert.ok(workName);
  const module = read(`_site/assets/${workName}`);
  const work = JSON.parse(module.slice('export default '.length, -2));
  const invitation = work.context.find(item => item.id === 'creation-invitation')?.text;
  assert.equal(work.title, 'Create with your Agent');
  assert.match(invitation, /^Ask me what I want someone to encounter.*participating Agent.*change or refuse/);
  assert.match(invitation, /two choices look alike.*reader with permission.*tell apart/);
  assert.match(invitation, /one edit.*rehearse again.*visitor’s view separately.*private evidence/);
  assert.match(invitation, /scripted.*originals live.*survives closing.*invite a real participant/);
  assert.match(invitation, /scripted Porch Light companion.*in memory.*no submission Receipt.*same line stays on the wall.*keep.*material Act.*decline.*refusal Act/);
  assert.match(invitation, /absent or unusable reply makes no Act.*form at the expected full Act address/);
  assert.match(invitation, /permissions before sharing.*submission reply.*original operation before retrying/);
  assert.match(invitation, /Revise the line.*handback checklist/);
  assert.match(invitation, /Protocol is optional.*alpha\.6 downloads.*alpha\.5 SDK and lock/);
  assert.doesNotMatch(invitation, /artwork-(?:macos|linux)-alpha\.5/);
  assert.equal(work.version, '6');
  assert.equal(invitation, JSON.parse(read('site/create-agent.json')).invitation.join('\n\n'));
  assert.match(invitation, /fresh Works only.*original tools.*archive and lock.*offline with scripts disabled/);
  assert.match(invitation, /does not authorize installing or running SDKs.*Agent or model calls.*publishing or deploying/);
  for (const ref of work.context.filter(item => item.kind === 'reference')) assert.ok(invitation.includes(ref.url));
  assert.doesNotMatch(invitation, /alpha\.[1234]\b|\/draft1\/account|\/mcp|localhost|127\.0\.0\.1|\/Users\//);
  const proseLinks = elements(one(page, 'div', 'prose').inner, 'a').map(link => link.attrs.href);
  for (const { tag, commit } of artworkPlatforms) {
    const guide = `${artworkProtocolRepository}/blob/${commit}/releases/${tag}/INSTALL.md`;
    assert.ok(proseLinks.includes(guide));
    assert.ok(invitation.includes(guide));
    assert.ok(work.context.some(item => item.mode === 'live' && item.url === guide));
  }
  assert.match(adapter, /mountReading\(element, \{ work, label: work.title, evidence: false \}\)/);
  assert.match(page, /id="create-agent-fallback"><a href="#choose-your-platform">Read the platform guides/);
  assert.match(page, /id="choose-your-platform"/);
  assert.doesNotMatch(page, /thought-example\.svg|create-opening/);
  assert.ok(!read('_site/index.html').includes(adapterPath));
  assert.notEqual(module, read(`_site/assets/${readingAssets().work}`));
});

for (const [version, adapterHash, workHash] of [
  ['alpha.3', '2437cd6e6a11b42b8e187f04e81bc6d90213721ebddc6f931e69a0501a021d7e',
    '95d7982a185310adfdee6af36c9eac5ee9d7e59f9f619e7ea43f2fd8b5f1f983'],
  ['alpha.4', '5bb5a1132d4d1b49da843e1b086a80e854bb130aecd307c74ecb6a6b48acae98',
    'a25a7cd3bd210194c458148321872e66f8a4b1f4db3e4c634749cac03948ccd3'],
  ['alpha.5 brief v5', 'f0ab48fdf7e57c4443dd1ecf70f2523b639b9192111c00a0b606c2f77f50e98a',
    'e49f59d3c5fa9f0576c4cd3629065f851f859f0561b956aec36b09cc66e01cd8'],
  ['alpha.5 brief v4', '8427dfe731d36f8bc5d1264f05dc30eaaf110d79aafd37fb689193ee2dec592d',
    '777bc14aaa0ad71137bacb59f75253c9a9ff0e53781e97e1d7b573b3534596e6'],
]) {
  test(`the exact ${version} Create pair remains available only to cached HTML`, () => {
    const adapter = `agent-art-create.${adapterHash}.mjs`;
    const work = `agent-art-create-work.${workHash}.mjs`;
    for (const name of [adapter, work]) {
      const bytes = readFileSync(`_site/assets/${name}`);
      assert.equal(createHash('sha256').update(bytes).digest('hex'), name.split('.')[1]);
      assert.deepEqual(bytes, readFileSync(`site/create-snapshot/${name}`));
      assert.ok(!read('_site/create/index.html').includes(name));
    }
    assert.ok(read(`_site/assets/${adapter}`).includes(`import work from './${work}'`));
  });
}
