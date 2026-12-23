const { app, BrowserWindow } = require('electron');
const path = require('path');
const errors = [];
app.whenReady().then(async () => {
  const win = new BrowserWindow({ width: 1180, height: 780, show: false, webPreferences: { preload: path.join(__dirname, '..', 'preload.js'), contextIsolation: true } });
  win.webContents.on('console-message', (e) => { if (e && e.level === 'error') errors.push(e.message); });
  await win.loadFile(path.join(__dirname, '..', 'src', 'index.html'));
  await new Promise((r) => setTimeout(r, 900));
  const info = await win.webContents.executeJavaScript(`(() => {
    const q = (s) => document.querySelector(s);
    const on = (s) => q(s).classList.contains('on');
    return {
      act: { chips: document.querySelectorAll('#actChips .chip').length, empty: !q('#taskEmpty').hidden },
      switches: { animOn: on('#setAnimOn'), quoteOn: on('#setQuoteOn'), enterQuick: on('#setEnterQuick'), autoPaste: on('#setAutoPaste'), topmost: on('#setTopmost'), resume: on('#setResume'), keepAudio: on('#setKeepAudio'), soundOn: on('#setSoundOn') },
      seg: { thumb: (q('#setThumbSize button.on') || {}).textContent, action: (q('#setCompleteAction button.on') || {}).textContent },
      key: q('#keyVal').textContent,
      path: q('[data-pathval="dy"]').textContent,
      aiBadge: q('#aiModelBadge').textContent,
      wctrl: !q('#wctrl').hidden,
    };
  })()`);
  await win.webContents.executeJavaScript(`document.querySelector('.rnav[data-page="his"]').click()`);
  await new Promise((r) => setTimeout(r, 600));
  info.history = await win.webContents.executeJavaScript(`({ cards: document.querySelectorAll('#hisList .hcard').length, pill: document.querySelector('#hisCountPill').textContent })`);
  console.log(JSON.stringify({ info, errors }, null, 2));
  app.exit(0);
});
