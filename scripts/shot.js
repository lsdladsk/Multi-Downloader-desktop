const { app, BrowserWindow } = require('electron');
const path = require('path');
const fs = require('fs');
const out = path.join(__dirname, 'shots');
if (!fs.existsSync(out)) fs.mkdirSync(out);
app.whenReady().then(async () => {
  const win = new BrowserWindow({
    width: 1180, height: 780, show: false,
    webPreferences: { preload: path.join(__dirname, '..', 'preload.js'), contextIsolation: true, nodeIntegration: false },
  });
  await win.loadFile(path.join(__dirname, '..', 'src', 'index.html'));
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const run = (code) => win.webContents.executeJavaScript(code);
  const snap = async (name) => {
    const img = await win.webContents.capturePage();
    fs.writeFileSync(path.join(out, name + '.png'), img.toPNG());
  };
  await wait(500);
  await win.webContents.insertCSS('*,*::before,*::after{animation:none!important;transition:none!important}');
  await wait(300);
  await snap('01-act-empty');
  await run(`(() => {
    const input = document.querySelector('#linkInput');
    input.value = 'https://www.douyin.com/video/111';
    input.dispatchEvent(new Event('input', { bubbles: true }));
    document.querySelector('#btnDownload').click();
  })()`);
  await wait(700);
  await snap('02-act-queued');
  await wait(2600);
  await snap('03-act-downloading');
  await wait(2600);
  await snap('04-act-done');
  await run(`document.querySelector('.rnav[data-page="his"]').click()`);
  await wait(800);
  await snap('05-history');
  await run(`document.querySelector('.rnav[data-page="set"]').click()`);
  await wait(700);
  await snap('06-set-basic');
  await run(`document.querySelector('[data-stab="download"]').click()`);
  await wait(500);
  await snap('07-set-download');
  await run(`document.querySelector('#aiFab').click()`);
  await wait(500);
  await snap('08-ai-panel');
  console.log('shots done');
  app.exit(0);
});
