/* 预加载脚本：只暴露窗口与系统能力，不暴露 Node */
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('desktop', {
  isElectron: true,
  minimize: () => ipcRenderer.send('win:minimize'),
  toggleMaximize: () => ipcRenderer.invoke('win:toggle-maximize'),
  close: () => ipcRenderer.send('win:close'),
  quit: () => ipcRenderer.invoke('app:quit'),
  pickFolder: (current) => ipcRenderer.invoke('dialog:pick-folder', current),
  pickFile: (current, ext) => ipcRenderer.invoke('dialog:pick-file', current, ext),
  openPath: (target) => ipcRenderer.invoke('app:open-path', target),
  openExternal: (url) => ipcRenderer.invoke('app:open-external', url),
  notify: (title, body) => ipcRenderer.invoke('app:notify', { title, body }),
  readClipboard: () => ipcRenderer.invoke('clipboard:read'),
  setAlwaysOnTop: (flag) => ipcRenderer.invoke('win:set-topmost', flag),
  backendCall: (method, args) => ipcRenderer.invoke('backend:call', method, args),
  onBackendReady: (cb) => {
    const handler = (_evt, info) => cb(info);
    ipcRenderer.on('backend:ready', handler);
    return () => ipcRenderer.removeListener('backend:ready', handler);
  },
  onBackendDown: (cb) => {
    const handler = (_evt, info) => cb(info);
    ipcRenderer.on('backend:down', handler);
    return () => ipcRenderer.removeListener('backend:down', handler);
  },
  onMaximizedChange: (cb) => {
    const handler = (_evt, value) => cb(value);
    ipcRenderer.on('win:maximized', handler);
    return () => ipcRenderer.removeListener('win:maximized', handler);
  },
});
