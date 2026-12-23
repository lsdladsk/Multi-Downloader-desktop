const path = require('path');
const fs = require('fs');

module.exports = function runE2E(win, app) {
  const out = path.join(__dirname, 'shots');
  if (!fs.existsSync(out)) fs.mkdirSync(out);
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const run = (code) => win.webContents.executeJavaScript(code);
  const errors = [];

  win.webContents.on('console-message', (e) => {
    if (e && e.level === 'error') errors.push(String(e.message).slice(0, 300));
  });

  const snap = async (name) => {
    const img = await win.webContents.capturePage();
    fs.writeFileSync(path.join(out, name + '.png'), img.toPNG());
  };

  (async () => {
    const result = { errors };
    try {
      await wait(2600);
      await win.webContents.insertCSS('*,*::before,*::after{animation:none!important;transition:none!important}');
      await wait(300);

      result.act = await run(`(() => {
        const q = (s) => document.querySelector(s);
        return {
          chip: q('#backendChipText') && q('#backendChipText').textContent,
          chipClass: q('#backendChip') && q('#backendChip').className,
          quote: q('#footQuote') && q('#footQuote').textContent
        };
      })()`);
      await snap('live-01-act');

      await run(`document.querySelector('.rnav[data-page="his"]').click()`);
      await wait(1200);
      result.his = await run(`(() => {
        const cards = Array.from(document.querySelectorAll('#hisList .hcard'));
        const imgs = Array.from(document.querySelectorAll('#hisList .hcard img'));
        return {
          cards: cards.length,
          pill: document.querySelector('#hisCountPill').textContent,
          chips: Array.from(document.querySelectorAll('#hisChips .chip')).map((c) => c.textContent.trim()),
          imgs: imgs.length,
          loaded: imgs.filter((i) => i.naturalWidth > 0).length,
          firstSrc: imgs[0] ? imgs[0].getAttribute('src').slice(0, 90) : ''
        };
      })()`);
      await snap('live-02-his');
    } catch (err) {
      result.fatal = String(err && err.stack ? err.stack : err);
    }
    console.log('E2E_RESULT ' + JSON.stringify(result, null, 2));
    app.exit(0);
  })();
};
