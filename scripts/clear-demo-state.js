const { app, BrowserWindow } = require('electron');
const path = require('path');
app.whenReady().then(async () => {
  const win = new BrowserWindow({ show: false });
  await win.loadFile(path.join(__dirname, '..', 'src', 'index.html'));
  const res = await win.webContents.executeJavaScript("(() => { const before = !!localStorage.getItem('md.mock.v1'); localStorage.removeItem('md.mock.v1'); return { removed: before, left: localStorage.getItem('md.mock.v1') }; })()");
  console.log(JSON.stringify(res));
  app.exit(0);
});
