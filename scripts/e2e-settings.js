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
      await run(`document.querySelector('.rnav[data-page="set"]').click()`);
      await wait(1000);
      result.basic = await run(`(() => {
        const q = (s) => document.querySelector(s);
        const t = (s) => (q(s) ? q(s).textContent.trim() : null);
        return {
          key: t('#keyVal'), err: t('#errVal'),
          aiBase: t('#aiBaseVal'), aiModel: t('#aiModelVal'), aiKey: t('#aiKeyVal'),
          paths: Array.from(document.querySelectorAll('[data-pathval]')).map((n) => n.getAttribute('data-pathval') + '=' + n.textContent.trim().slice(-28)),
          switches: ['#setAnimOn','#setQuoteOn','#setEnterQuick','#setAutoPaste','#setTopmost','#setResume','#setKeepAudio','#setSoundOn'].map((s) => s + '=' + q(s).classList.contains('on'))
        };
      })()`);
      await snap('live-03-set-basic');

      await run(`document.querySelector('[data-stab="browser"]').click()`);
      await wait(500);
      result.browser = await run(`(() => {
        const q = (s) => document.querySelector(s);
        return {
          launch: q('#bpLaunch').textContent.trim(),
          folder: q('#bpUserFolder').textContent.trim(),
          port: q('#bpPort').textContent.trim(),
          flags: Array.from(document.querySelectorAll('[data-bflag]')).map((b) => b.dataset.bflag + '=' + b.classList.contains('on'))
        };
      })()`);
      await snap('live-04-set-browser');

      await run(`document.querySelector('[data-stab="download"]').click()`);
      await wait(500);
      result.downloadTab = await run(`(() => {
        const q = (s) => document.querySelector(s);
        return { keepOn: q('#setKeepAudio').classList.contains('on'), enterOn: q('#setEnterQuick').classList.contains('on'), soundOn: q('#setSoundOn').classList.contains('on') };
      })()`);
      await snap('live-05-set-download');

      // 保留音频开 -> 校验落盘 -> 关回
      await run(`document.querySelector('#setKeepAudio').click()`);
      await wait(700);
      const readSettings = () => JSON.parse(fs.readFileSync(path.join(process.env.LOCALAPPDATA, 'MultiDownloader', 'settings.json'), 'utf8')).sections['桌面设置'];
      const prefsOn = readSettings();
      result.keepOn = String(prefsOn.keepAudio).toLowerCase() === 'true';
      await run(`document.querySelector('#setKeepAudio').click()`);
      await wait(700);
      const prefsOff = readSettings();
      result.keepOff = String(prefsOff.keepAudio).toLowerCase() === 'true';

      // 返回下载页，点启动浏览器弹出真实平台列表，然后关闭弹窗
      await run(`document.querySelector('.rnav[data-page="act"]').click()`);
      await wait(400);
      await run(`document.querySelector('#btnLaunchBrowser').click()`);
      await wait(900);
      result.picker = await run(`(() => ({
        plats: Array.from(document.querySelectorAll('.platbtn')).map((b) => b.textContent.trim()),
        title: document.querySelector('.modal .mt') ? document.querySelector('.modal .mt').textContent : null
      }))()`);
      await snap('live-06-picker');
      await run(`document.querySelector('.modal .x').click()`);
      await wait(300);
      // 输入无效内容点击下载，确认真实后端返回的错误提示能到界面
      await run(`(() => {
        const input = document.querySelector('#linkInput');
        input.value = '这不是链接';
        input.dispatchEvent(new Event('input', { bubbles: true }));
        document.querySelector('#btnDownload').click();
      })()`);
      await wait(800);
      result.toast = await run(`document.querySelector('#toast').textContent`);
    } catch (err) {
      result.fatal = String(err && err.stack ?  err.stack : err);
    }
    console.log('E2E_RESULT ' + JSON.stringify(result, null, 2));
    app.exit(0);
  })();
};
