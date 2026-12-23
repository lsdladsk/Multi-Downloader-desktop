const { app, BrowserWindow } = require('electron');
const path = require('path');
const errors = [];
app.whenReady().then(async () => {
  const win = new BrowserWindow({
    width: 1180, height: 780, show: false,
    webPreferences: { preload: path.join(__dirname, '..', 'preload.js'), contextIsolation: true, nodeIntegration: false },
  });
  win.webContents.on('console-message', (e) => {
    if (e && e.level === 'error') errors.push(e.message);
  });
  await win.loadFile(path.join(__dirname, '..', 'src', 'index.html'));
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  await wait(800);
  const run = (code) => win.webContents.executeJavaScript(code);
  await run(`(() => {
    const input = document.querySelector('#linkInput');
    input.value = 'https://www.douyin.com/video/111https://www.bilibili.com/video/BV1xx'.replace('111https', '111\\nhttps');
    input.dispatchEvent(new Event('input', { bubbles: true }));
    document.querySelector('#btnDownload').click();
  })()`);
  await wait(600);
  const afterStart = await run(`({
    cards: document.querySelectorAll('#taskList .tcard').length,
    chips: document.querySelectorAll('#actChips .chip').length,
    count: document.querySelector('#linkCount').textContent,
  })`);
  await wait(3800);
  const afterDone = await run(`({
    stages: Array.from(document.querySelectorAll('#taskList .tcard')).map((c) => c.className + '|' + c.querySelector('.stlabel').textContent),
    stats: document.querySelector('#footStats').textContent,
  })`);
  await run(`document.querySelector('.rnav[data-page="his"]').click()`);
  await wait(700);
  const his = await run(`({
    cards: document.querySelectorAll('#hisList .hcard').length,
    pill: document.querySelector('#hisCountPill').textContent,
  })`);
  await run(`document.querySelector('.rnav[data-page="set"]').click()`);
  await wait(500);
  await run(`document.querySelector('[data-stab="download"]').click()`);
  await wait(300);
  const set = await run(`({
    stab: document.querySelector('#stab-download').hidden,
    head: document.querySelector('#phead').hidden,
    title: document.querySelector('#pTitle').textContent,
    actSeg: document.querySelectorAll('#setCompleteAction button.on').length,
    sw: document.querySelector('#setEnterQuick').getAttribute('aria-checked'),
  })`);
  await run(`document.querySelector('#setEnterQuick').click()`);
  await wait(300);
  const swAfter = await run(`document.querySelector('#setEnterQuick').getAttribute('aria-checked')`);
  await run(`document.querySelector('[data-path-edit="dy"]').click()`);
  await wait(400);
  const modal = await run(`({
    modal: !!document.querySelector('.modal'),
    mt: document.querySelector('.mt') && document.querySelector('.mt').textContent,
  })`);
  await run(`document.querySelector('.modal .x').click()`);
  await wait(300);
  await run(`document.querySelector('#aiFab').click()`);
  await wait(400);
  await run(`(() => {
    const q = document.querySelector('#aiQuestion');
    q.value = '现在任务进度怎么样';
    q.dispatchEvent(new Event('input', { bubbles: true }));
    document.querySelector('#aiSend').click();
  })()`);
  await wait(1500);
  const ai = await run(`({
    hidden: document.querySelector('#aiPanel').hidden,
    msgs: document.querySelectorAll('#aiLog .ai-msg').length,
    badge: document.querySelector('#aiModelBadge').textContent,
  })`);
  await run(`document.querySelector('#aiClose').click()`);
  await run(`document.querySelector('#btnLaunchBrowser').click()`);
  await wait(600);
  const picker = await run(`({
    plats: document.querySelectorAll('.platbtn').length,
    title: document.querySelector('.modal .mt') && document.querySelector('.modal .mt').textContent,
  })`);
  console.log(JSON.stringify({ afterStart, afterDone, his, set, swAfter, modal, ai, picker, errors }, null, 2));
  app.exit(0);
});
