const { chromium } = require('playwright-core');
const fs = require('fs'), path = require('path');
const EXE = process.env.HOME + '/Library/Caches/ms-playwright/chromium-1255/chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing';
const B = 'http://localhost:8000';
const W = 1600, H = 900;
const sleep = ms => new Promise(r => setTimeout(r, ms));
async function smoothScroll(p, dy, ms) { const n = Math.max(1, Math.round(ms / 40)); for (let i = 0; i < n; i++) { await p.mouse.wheel(0, dy / n); await sleep(40); } }
async function glide(p, x0, y0, x1, y1, ms) { const n = Math.round(ms / 30); for (let i = 0; i <= n; i++) { const t = i / n, e = t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2; await p.mouse.move(x0 + (x1 - x0) * e, y0 + (y1 - y0) * e); await sleep(30); } }
const shots = {
  async hub(p) { await p.goto(B + '/hub.html'); await sleep(2500); await glide(p, 300, 300, 1200, 500, 2500); await smoothScroll(p, 700, 3500); await sleep(800); await smoothScroll(p, -700, 2500); await sleep(800); },
  async teams(p) { await p.goto(B + '/teams.html'); await sleep(3000); await glide(p, 200, 200, 500, 420, 1200);
    const rows = await p.$$('#qbars .row'); if (rows[1]) { const b = await rows[1].boundingBox(); await glide(p, 500, 420, b.x + 150, b.y + b.height / 2, 900); await rows[1].click(); }
    await sleep(2200); const r2 = (await p.$$('#qbars .row'))[0]; if (r2) await r2.click(); await sleep(800); await smoothScroll(p, 650, 3500); await sleep(600);
    const cell = (await p.$$('#heat .cell:not(.gap)'))[2]; if (cell) { const b = await cell.boundingBox(); if (b) await glide(p, 700, 400, b.x + b.width / 2, b.y + b.height / 2, 900); }
    await sleep(1200); await smoothScroll(p, 700, 3000); await sleep(1500); },
  async chat(p) { await p.goto(B + '/teams.html'); await sleep(2500); await p.click('#chatBtn'); await sleep(900);
    await p.click('#chatIn'); await p.type('#chatIn', 'Where does the model fail most, and what should we film next?', { delay: 38 }); await sleep(400); await p.keyboard.press('Enter');
    await p.waitForFunction(() => { const b = [...document.querySelectorAll('#chat .m.bot')]; const l = b[b.length - 1]; return b.length >= 2 && l && !/Thinking/.test(l.textContent) && l.textContent.length > 80; }, null, { timeout: 90000 }).catch(e => console.log('wait', e.message));
    await sleep(1500); await p.evaluate(() => { const l = document.querySelector('#chat .log, #chatLog, #chat [class*=log]'); if (l) l.scrollTop = 0; });
    await sleep(5000); },
  async sfmap(p) { await p.goto(B + '/sf.html?case=20261213-150359-fae9'); await sleep(6000); await glide(p, 400, 450, 900, 400, 3000); await sleep(3000); },
  async about_hero(p) { await p.goto(B + '/about.html'); await sleep(2500); const s = await p.$('.hero .stage'); const b = await s.boundingBox();
    for (let k = 0; k < 2; k++) { await glide(p, b.x + 40, b.y + 40, b.x + b.width - 40, b.y + b.height - 40, 1800); await glide(p, b.x + b.width - 40, b.y + b.height - 40, b.x + 60, b.y + b.height - 60, 1500); }
    await p.mouse.move(10, 10); await sleep(2500); },
  async about_phones(p) { await p.goto(B + '/about.html#app'); await sleep(2500); await glide(p, 200, 500, 500, 520, 1500); await sleep(1000); await glide(p, 500, 520, 1100, 480, 2000); await sleep(1200); await smoothScroll(p, 650, 3000); await glide(p, 600, 400, 1150, 450, 2500); await sleep(1500); },
  async about_web(p) { await p.goto(B + '/about.html#web'); await sleep(2500); await glide(p, 300, 500, 600, 600, 2500); await sleep(1500); await glide(p, 600, 600, 1200, 400, 2500); await sleep(2000); },
  async about_uses(p) { await p.goto(B + '/about.html#uses'); await sleep(2000); await glide(p, 300, 400, 1300, 450, 3000); await smoothScroll(p, 600, 2500); await glide(p, 1300, 450, 300, 500, 2500); await sleep(1000); },
  async about_biz(p) { await p.goto(B + '/about.html#business'); await sleep(2500); await smoothScroll(p, 500, 3500); await sleep(800); await smoothScroll(p, 550, 3500); await sleep(2500); },
};
(async () => {
  const only = process.argv.slice(2);
  const b = await chromium.launch({ executablePath: EXE, args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--autoplay-policy=no-user-gesture-required'] });
  for (const [name, fn] of Object.entries(shots)) {
    if (only.length && !only.includes(name)) continue;
    const dir = path.join(__dirname, '..', 'web', name + '_tmp'); fs.rmSync(dir, { recursive: true, force: true });
    const ctx = await b.newContext({ viewport: { width: W, height: H }, recordVideo: { dir, size: { width: W, height: H } } });
    const p = await ctx.newPage(); const t0 = Date.now();
    try { await fn(p); } catch (e) { console.log(name, 'ERR', e.message); }
    const v = p.video(); await ctx.close(); const f = await v.path();
    fs.renameSync(f, path.join(__dirname, '..', 'web', name + '.webm')); fs.rmSync(dir, { recursive: true, force: true });
    console.log(name, ((Date.now() - t0) / 1000).toFixed(1) + 's');
  }
  await b.close();
})();
