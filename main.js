/* Multi Downloader · Electron 主进程：窗口外壳 + Python 下载后端子进程 */
const { app, BrowserWindow, Tray, Menu, ipcMain, dialog, Notification, shell, clipboard, nativeImage } = require('electron');
const path = require('path');
const fs = require('fs');
const { spawn } = require('child_process');

const ICON_PATH = path.join(__dirname, 'src', 'assets', 'logo.png');
const APP_TITLE = 'Multi Downloader';
app.setName('MultiDownloader');

// 自测脚本使用独立的 userData 并跳过单实例锁，此时正式窗口可以同时开着
const E2E = !!process.env.MD_E2E_SCRIPT;
if (E2E) {
  try {
    app.setPath('userData', path.join(app.getPath('temp'), 'MultiDownloader-e2e'));
  } catch (err) { /* ignore */ }
}

let win = null;
let tray = null;
let isQuitting = false;

/* ---------------- Python 后端子进程（stdio JSON 行协议） ---------------- */
let backend = null;
let backendRestartTimer = null;
let backendSeq = 0;
const backendPending = new Map();

function resolveBackend() {
  // 打包后：resources/backend/MultiDownloaderBackend.exe（Nuitka 产物，后续打包阶段生成）
  if (app.isPackaged) {
    const exe = path.join(process.resourcesPath, 'backend', 'MultiDownloaderBackend.exe');
    if (fs.existsSync(exe)) {
      return { cmd: exe, args: [], cwd: path.dirname(exe) };
    }
  }
  const root = __dirname;
  const venvPy = path.join(root, '.venv', 'Scripts', 'python.exe');
  const py = process.env.MD_PYTHON || (fs.existsSync(venvPy) ? venvPy : 'python');
  return { cmd: py, args: ['-m', 'backend.server_stdio'], cwd: root };
}

function rejectPending(error) {
  for (const [id, item] of backendPending) {
    backendPending.delete(id);
    item.resolve({ ok: false, error });
  }
}

function startBackend() {
  if (backend || isQuitting) return;
  const { cmd, args, cwd } = resolveBackend();
  let child;
  try {
    child = spawn(cmd, args, {
      cwd,
      stdio: ['pipe', 'pipe', 'pipe'],
      windowsHide: true,
      env: Object.assign({}, process.env, {
        PYTHONIOENCODING: 'utf-8',
        PYTHONUNBUFFERED: '1',
        ELECTRON_RUN_AS_NODE: '',
      }),
    });
  } catch (err) {
    console.error('启动 Python 后端失败：', err);
    scheduleBackendRestart();
    return;
  }
  backend = child;
  let buffer = '';

  child.stdout.setEncoding('utf8');
  child.stdout.on('data', (chunk) => {
    buffer += chunk;
    let idx;
    while ((idx = buffer.indexOf('\n')) >= 0) {
      const line = buffer.slice(0, idx).trim();
      buffer = buffer.slice(idx + 1);
      if (!line) continue;
      let msg;
      try { msg = JSON.parse(line); } catch (err) { continue; }
      if (msg.ready) {
        if (win && !win.isDestroyed()) win.webContents.send('backend:ready', msg);
        continue;
      }
      const item = backendPending.get(msg.id);
      if (!item) continue;
      backendPending.delete(msg.id);
      if (msg.error) item.resolve({ ok: false, error: String(msg.error) });
      else if (msg.result !== undefined) item.resolve(msg.result);
      else item.resolve({ ok: false, error: '后端返回为空' });
    }
  });

  child.stderr.setEncoding('utf8');
  child.stderr.on('data', (text) => {
    // 后端日志转给主进程控制台，别混进协议通道
    if (process.env.MD_BACKEND_LOG) process.stderr.write('[backend] ' + text);
  });

  child.on('error', (err) => {
    console.error('Python 后端进程错误：', err);
  });

  child.on('exit', (code, signal) => {
    if (backend === child) backend = null;
    rejectPending('后端进程已退出');
    if (win && !win.isDestroyed()) win.webContents.send('backend:down', { code, signal });
    if (!isQuitting) scheduleBackendRestart();
  });
}

function scheduleBackendRestart() {
  if (isQuitting || backendRestartTimer) return;
  backendRestartTimer = setTimeout(() => {
    backendRestartTimer = null;
    startBackend();
  }, 1200);
}

function stopBackend() {
  if (backendRestartTimer) {
    clearTimeout(backendRestartTimer);
    backendRestartTimer = null;
  }
  const child = backend;
  backend = null;
  rejectPending('后端进程已停止');
  if (!child) return;
  try { child.stdin.end(); } catch (err) { /* ignore */ }
  try { child.kill(); } catch (err) { /* ignore */ }
}

function callBackend(method, args) {
  return new Promise((resolve) => {
    const name = String(method || '');
    if (!name || name.startsWith('_')) {
      resolve({ ok: false, error: '接口不存在' });
      return;
    }
    if (!backend || !backend.stdin || !backend.stdin.writable) {
      resolve({ ok: false, error: '后端进程未就绪，稍后重试' });
      return;
    }
    const id = ++backendSeq;
    backendPending.set(id, { resolve, method: name });
    try {
      backend.stdin.write(JSON.stringify({ id, method: name, args: Array.isArray(args) ? args : [] }) + '\n');
    } catch (err) {
      backendPending.delete(id);
      resolve({ ok: false, error: '发送请求失败：' + err.message });
    }
  });
}

ipcMain.handle('backend:call', (_evt, method, args) => callBackend(method, args));


function createWindow() {
  win = new BrowserWindow({
    width: 1180,
    height: 780,
    minWidth: 1000,
    minHeight: 660,
    frame: false,
    show: false,
    backgroundColor: '#edf0f5',
    title: APP_TITLE,
    icon: ICON_PATH,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      spellcheck: false,
      backgroundThrottling: false,
    },
  });

  win.loadFile(path.join(__dirname, 'src', 'index.html'));
  win.once('ready-to-show', () => win.show());

  win.on('maximize', () => win.webContents.send('win:maximized', true));
  win.on('unmaximize', () => win.webContents.send('win:maximized', false));

  /* 与旧版一致：点 × 只隐藏到托盘，真正退出走托盘或设置里的「退出」 */
  win.on('close', (e) => {
    if (!isQuitting) {
      e.preventDefault();
      win.hide();
    }
  });
  win.on('closed', () => { win = null; });
}

function showMainWindow() {
  if (!win) {
    createWindow();
    return;
  }
  if (win.isMinimized()) win.restore();
  win.show();
  win.focus();
}

function createTray() {
  try {
    const img = nativeImage.createFromPath(ICON_PATH);
    tray = new Tray(img.isEmpty() ? nativeImage.createEmpty() : img.resize({ width: 32, height: 32 }));
    tray.setToolTip(APP_TITLE);
    tray.setContextMenu(Menu.buildFromTemplate([
      { label: '显示主窗口', click: showMainWindow },
      { type: 'separator' },
      { label: '退出', click: () => { isQuitting = true; app.quit(); } },
    ]));
    tray.on('click', showMainWindow);
    tray.on('double-click', showMainWindow);
  } catch (err) {
    console.error('创建托盘失败：', err);
  }
}

/* ---------------- 窗口控制 ---------------- */
ipcMain.on('win:minimize', () => { if (win) win.minimize(); });
ipcMain.handle('win:toggle-maximize', () => {
  if (!win) return false;
  if (win.isMaximized()) win.unmaximize();
  else win.maximize();
  return win.isMaximized();
});
ipcMain.on('win:close', () => { if (win) win.close(); });
ipcMain.handle('win:set-topmost', (_evt, flag) => {
  if (win) win.setAlwaysOnTop(!!flag);
  return { ok: true };
});
ipcMain.handle('app:quit', () => {
  isQuitting = true;
  app.quit();
  return { ok: true };
});

/* ---------------- 文件对话框 ---------------- */
ipcMain.handle('dialog:pick-folder', async (_evt, current) => {
  try {
    const res = await dialog.showOpenDialog(win, {
      title: '选择文件夹',
      defaultPath: current || undefined,
      properties: ['openDirectory', 'createDirectory'],
    });
    if (res.canceled || !res.filePaths.length) return { ok: false, canceled: true };
    return { ok: true, path: res.filePaths[0] };
  } catch (err) {
    return { ok: false, error: '打开对话框失败：' + err.message };
  }
});

ipcMain.handle('dialog:pick-file', async (_evt, current, ext) => {
  try {
    const extension = String(ext || 'exe').replace(/^\./, '');
    const res = await dialog.showOpenDialog(win, {
      title: '选择文件',
      defaultPath: current || undefined,
      properties: ['openFile'],
      filters: [{ name: extension === 'exe' ? '可执行文件' : extension, extensions: [extension] }],
    });
    if (res.canceled || !res.filePaths.length) return { ok: false, canceled: true };
    return { ok: true, path: res.filePaths[0] };
  } catch (err) {
    return { ok: false, error: '打开对话框失败：' + err.message };
  }
});

/* ---------------- 系统能力 ---------------- */
ipcMain.handle('app:open-path', async (_evt, target) => {
  if (!target) return { ok: false, error: '路径为空' };
  try {
    const err = await shell.openPath(String(target));
    return err ? { ok: false, error: err } : { ok: true };
  } catch (err) {
    return { ok: false, error: err.message };
  }
});

ipcMain.handle('app:open-external', async (_evt, url) => {
  try {
    const target = String(url || '').trim();
    if (!/^https?:\/\//i.test(target)) return { ok: false, error: '链接无效' };
    await shell.openExternal(target);
    return { ok: true };
  } catch (err) {
    return { ok: false, error: err.message };
  }
});

ipcMain.handle('app:notify', (_evt, payload) => {
  try {
    if (Notification.isSupported()) {
      new Notification({
        title: String((payload && payload.title) || APP_TITLE),
        body: String((payload && payload.body) || ''),
        icon: ICON_PATH,
      }).show();
    }
    return { ok: true };
  } catch (err) {
    return { ok: false, error: err.message };
  }
});

ipcMain.handle('clipboard:read', () => clipboard.readText());

if (!E2E && !app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', showMainWindow);

  app.whenReady().then(() => {
    Menu.setApplicationMenu(null);
    startBackend();
    createWindow();
    createTray();
    // 开发自测钩子：MD_E2E_SCRIPT=scripts/xxx.js 时把窗口交给脚本驱动，正常启动不生效
    if (process.env.MD_E2E_SCRIPT) {
      try {
        require(path.resolve(process.env.MD_E2E_SCRIPT))(win, app);
      } catch (err) {
        console.error('E2E 脚本启动失败：', err);
        isQuitting = true;
        app.exit(1);
      }
    }
  });

  app.on('before-quit', () => { isQuitting = true; stopBackend(); });
  app.on('will-quit', () => { stopBackend(); });
  app.on('window-all-closed', () => { /* 关闭到托盘，由托盘菜单退出 */ });
}
