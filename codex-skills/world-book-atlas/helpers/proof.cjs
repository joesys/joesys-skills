// For the bundled reader only. Run on the extracted index.html.
const fs = require('node:fs'), path = require('node:path'), os = require('node:os')
const { pathToFileURL } = require('node:url')
const assert = require('node:assert/strict')
const { chromium } = require(require.resolve('playwright', { paths: [
  process.cwd(),
  __dirname,
  ...(process.env.NODE_PATH ? process.env.NODE_PATH.split(path.delimiter) : []),
  path.join(os.homedir(), '.cache', 'codex-runtimes', 'codex-primary-runtime', 'dependencies', 'node', 'node_modules'),
]}))

async function proof(browser) {
  const url = pathToFileURL(path.resolve(process.argv[2])).href
  const dir = path.resolve(process.argv[3])
  fs.mkdirSync(dir)
  const target = file => path.join(dir, file)
  const errors = []
  const context = await browser.newContext({ offline: true })
  context.on('requestfailed', r => errors.push(r.url()))
  context.on('request', r => { if (!r.url().startsWith('file:')) errors.push(r.url()) })
  const tab = await context.newPage()
  tab.setDefaultTimeout(4500)
  tab.on('pageerror', e => errors.push(e.message))
  tab.on('console', m => { if (m.type() === 'error') errors.push(m.text()) })
  await tab.goto(url)
  const { pages, maps } = await tab.evaluate(() => ({ pages: book.pages, maps: book.maps || [] }))
  const ids = ['home', ...pages.map(p => p.id), ...maps.map(m => m.id)]
  async function visit(id) {
    await tab.evaluate(id => { history.replaceState(null, '', '#' + id); route() }, id)
    assert.equal(await tab.locator('h1').count(), 1, id)
    assert(await tab.evaluate(() => document.body.scrollWidth <= innerWidth + 1), 'Page overflow on ' + id)
    for (const hash of await tab.locator('a').evaluateAll(links => links.map(a => a.hash.slice(1)))) assert(ids.includes(hash), hash)
    await tab.evaluate(() => Promise.all(Array.from(document.images, img => img.decode())))
  }
  for (const width of [1440, 375]) {
    await tab.setViewportSize({ width, height: width === 375 ? 812 : 960 })
    await visit('home')
    await tab.screenshot({ path: target('cover-' + width + '.jpg'), quality: 90, fullPage: true })
    await tab.locator('.start').click()
    await tab.waitForSelector('article')
    for (const p of pages) {
      await visit(p.id)
      if (p.image) {
        await tab.locator('.picture').click()
        await tab.locator('#detail').click()
        await tab.keyboard.press('Escape')
        await tab.waitForSelector('dialog', { state: 'hidden' })
      }
    }
    for (const m of maps) {
      await visit(m.id)
      await tab.selectOption('#places', '')
      await tab.evaluate(() => { document.querySelector('#chart svg').style.width = ''; scrollTo(0, 0) })
      await tab.screenshot({ path: target(m.id + '-' + width + '.jpg'), quality: 94, fullPage: true })
      for (const [i, s] of m.spots.entries()) {
        const marks = tab.locator('#chart [data-place="' + i + '"]')
        assert.equal(await marks.count(), 2, s.title)
        const selected = async () => {
          assert.equal(await tab.locator('#more a').getAttribute('href'), '#' + s.to)
          assert.equal(await tab.locator('#more h2').textContent(), s.title)
          assert.equal(await tab.locator('#chart .on').count(), 2)
        }
        for (const mark of [marks.first(), marks.last()]) {
          await tab.selectOption('#places', '')
          const dot = mark.locator('circle')
          await dot.scrollIntoViewIfNeeded()
          const box = await dot.boundingBox()
          await tab.mouse.click(box.x + box.width / 2, box.y + box.height / 2)
          await selected()
        }
        await tab.selectOption('#places', '')
        await marks.first().press('Enter')
        await selected()
        await tab.selectOption('#places', String(i))
        await selected()
      }
      await tab.locator('#zoom').click()
      assert(await tab.evaluate(() => document.querySelector('#chart').scrollWidth > document.querySelector('#chart').clientWidth))
      await tab.selectOption('#places', '0')
      await tab.locator('#more a').click()
      await tab.waitForSelector('article')
      await tab.locator('article a[href="#' + m.id + '"]').last().click()
      await tab.waitForSelector('#chart')
      assert.equal(await tab.inputValue('#places'), '0')
      assert(await tab.evaluate(() => !!document.querySelector('#chart svg').style.width))
    }
  }
  if (maps.length) {
    const print = await browser.newPage({ viewport: { width: 1800, height: 1360 }, deviceScaleFactor: 2, offline: true })
    await print.setContent('<style>@page{size:1800px 1360px;margin:0}body{margin:0}svg{display:block;break-after:page}svg:last-child{break-after:auto}</style>' + maps.map(m => m.svg).join(''))
    for (const [i, m] of maps.entries()) {
      const frame = print.locator('svg').nth(i)
      const problems = await frame.evaluate(svg => {
        const boxes = Array.from(svg.querySelectorAll('text'), t => ({ b: t.getBBox(), name: t.textContent }))
        return boxes.filter(({ b }, i) => b.x < 0 || b.y < 0 || b.x + b.width > 1790 || b.y + b.height > 1359 ||
          (b.x < 1246 && b.x + b.width > 1246) || boxes.slice(0, i).some(({ b: a }) =>
            a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height)).map(e => e.name)
      })
      assert.deepEqual(problems, [], m.id + ' text bounds or overlaps: ' + problems.join(', '))
      await frame.screenshot({ path: target(m.id + '.png') })
    }
    await print.pdf({ path: target('atlas.pdf'), preferCSSPageSize: true, printBackground: true })
  }
  assert.deepEqual(errors, [])
  console.log('Offline reader passed at 1440 and 375 px.', pages.length, 'pages,', maps.length, 'plates.', dir)
}

;(async () => {
  assert(process.argv[3], 'Usage: node proof.cjs path/to/index.html new-proof-folder')
  const channel = process.env.CHANNEL || 'chrome'
  const browser = await chromium.launch({ headless: true, channel: channel === 'bundled' ? undefined : channel })
  try { await proof(browser) } finally { await browser.close() }
})().catch(e => { console.error(e); process.exitCode = 1 })
