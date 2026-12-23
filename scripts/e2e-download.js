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
  const readCards = () => run(`Array.from(document.querySelectorAll('#taskList .tcard')).map((c) => ({
    cls: c.className,
    title: c.querySelector('.ttitle').textContent,
    path: c.querySelector('.tpath code').textContent,
    label: c.querySelector('.stlabel').textContent,
    pct: c.querySelector('.pctnum').textContent,
    sub: c.querySelector('.submeta').textContent
  }))`);

  (async () => {
    const result = { errors, samples: [] };
    try {
      await wait(2600);
      await win.webContents.insertCSS('*,*::before,*::after{animation:none!important;transition:none!important}');

      // 打开「保留音频」用于本次真实下载验证
      await run(`document.querySelector('.rnav[data-page="set"]').click()`);
      await wait(500);
      await run(`document.querySelector('[data-stab="download"]').click()`);
      await wait(300);
      const keepWasOn = await run(`document.querySelector('#setKeepAudio').classList.contains('on')`);
      if (!keepWasOn) {
        await run(`document.querySelector('#setKeepAudio').click()`);
        await wait(500);
      }

      await run(`document.querySelector('.rnav[data-page="act"]').click()`);
      await wait(400);
      await run(`(() => {
        const input = document.querySelector('#linkInput');
        input.value = 'https://www.bilibili.com/video/BV1XAmRz1EQy';
        input.dispatchEvent(new Event('input', { bubbles: true }));
        document.querySelector('#btnDownload').click();
      })()`);

      let done = false;
      let lastKey = '';
      for (let i = 0; i < 240; i += 1) {
        await wait(500);
        const cards = await readCards();
        const key = JSON.stringify(cards);
        if (key !== lastKey) {
          lastKey = key;
          if (result.samples.length < 40) result.samples.push({ t: i * 0.5, cards });
          if (i === 4 || i === 16 || i === 40) await snap('live-dl-' + i);
        }
        if (cards.length && cards.every((c) => c.cls.indexOf('stage-success') >= 0 || c.cls.indexOf('stage-failed') >= 0)) {
          done = true;
          break;
        }
      }
      result.done = done;
      result.finalCards = await readCards();
      result.toast = await run(`document.querySelector('#toast').textContent`);
      await snap('live-dl-final');

      const prefs = JSON.parse(fs.readFileSync(path.join(process.env.LOCALAPPDATA, 'MultiDownloader', 'settings.json'), 'utf8')).sections['桌面设置'];
      result.keepAudioInPrefs = String(prefs.keepAudio).toLowerCase() === 'true';
    } catch (err) {
      result.fatal = String(err && err.stack ? err.stack : err);
    }
    console.log('E2E_RESULT ' + JSON.stringify(result, null, 2));
    app.exit(0);
  })();
};
