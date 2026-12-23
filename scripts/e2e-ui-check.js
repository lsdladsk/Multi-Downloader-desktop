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

      result.top = await run(`(() => {
        const q = (s) => document.querySelector(s);
        const foot = q('.foot').getBoundingClientRect();
        return {
          hasChip: !!q('#backendChip'),
          ver: q('#verText') && q('#verText').textContent,
          footH: Math.round(foot.height),
          footBottom: Math.round(innerHeight - foot.bottom)
        };
      })()`);
      await snap('ui-01-act');

      await run(`document.querySelector('.rnav[data-page="his"]').click()`);
      await wait(1000);
      await run(`(() => {
        const btn = Array.from(document.querySelectorAll('#hisList .hcard .hacts .b')).find((b) => b.textContent.trim() === '删除');
        if (btn) btn.click();
      })()`);
      await wait(500);
      result.modal = await run(`(() => {
        const m = document.querySelector('.modal-layer .modal');
        if (!m) return { missing: true };
        const btns = Array.from(m.querySelectorAll('.mfoot .b'));
        return {
          buttons: btns.map((b) => {
            const r = b.getBoundingClientRect();
            const cs = getComputedStyle(b);
            return { text: b.textContent.trim(), top: Math.round(r.top), h: Math.round(r.height), cy: Math.round((r.top + r.bottom) / 2), color: cs.color, bg: cs.backgroundColor };
          })
        };
      })()`);
      await snap('ui-02-modal');
      await run(`(() => { const x = document.querySelector('.modal-layer .x'); if (x) x.click(); })()`);
      await wait(350);

      await run(`document.querySelector('.rnav[data-page="set"]').click()`);
      await wait(700);
      await run(`document.querySelector('[data-stab="about"]').click()`);
      await wait(400);
      result.about = await run(`(() => {
        const q = (s) => document.querySelector(s);
        const row = q('#btnOpenGithub') && q('#btnOpenGithub').closest('.srow');
        const rows = Array.from(document.querySelectorAll('#stab-about .srow')).map((r) => r.innerText.replace(/\\s+/g, ' ').trim());
        const groups = Array.from(document.querySelectorAll('#stab-about .sgroup h2')).map((h) => h.textContent.trim());
        return {
          aboutVer: q('#aboutVer') && q('#aboutVer').textContent,
          hasOldDataBtn: !!q('#btnOpenDataDir'),
          githubRow: row ? row.innerText.replace(/\\s+/g, ' ').trim() : '',
          rows, groups,
          topbarRight: getComputedStyle(document.querySelector('.topbar')).paddingRight,
          closeGap: Math.round(innerWidth - document.querySelector('#wctrl').getBoundingClientRect().right),
          hasUpdateBtn: !!q('#btnCheckUpdate')
        };
      })()`);
      await snap('ui-03-about');

      await run(`document.querySelector('#btnCheckUpdate').click()`);
      await wait(2500);
      result.updateModal = await run(`(() => {
        const m = document.querySelector('.modal-layer .modal');
        if (!m) return { missing: true };
        return { title: (m.querySelector('.mt') || {}).textContent || '', text: (m.querySelector('.mtext') || {}).textContent || '' };
      })()`);
      await snap('ui-04-update');
      await run(`(() => { const x = document.querySelector('.modal-layer .x'); if (x) x.click(); })()`);
      await wait(300);
    } catch (err) {
      result.fatal = String(err && err.stack ? err.stack : err);
    }
    console.log('E2E_UI ' + JSON.stringify(result, null, 2));
    app.exit(0);
  })();
};
