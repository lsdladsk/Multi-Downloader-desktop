/* 真实后端适配层：通过 preload 暴露的 desktop.backendCall 调 Python 侧 bridge。
   浏览器直接打开 index.html 时没有 desktop，则退回 mock-api.js 演示模式。 */
(function () {
  'use strict';

  window.createBackendApi = function () {
    const desktop = window.desktop || null;
    if (!desktop || typeof desktop.backendCall !== 'function') return null;

    const overrides = {
      pick_folder: (current) => desktop.pickFolder
        ? desktop.pickFolder(current)
        : Promise.resolve({ ok: false, canceled: true }),
      pick_file: (current, kind) => desktop.pickFile
        ? desktop.pickFile(current, kind || 'exe')
        : Promise.resolve({ ok: false, canceled: true }),
    };

    const cache = Object.create(null);
    return new Proxy(cache, {
      get(target, name) {
        if (typeof name !== 'string' || name === 'then') return undefined;
        if (!target[name]) {
          target[name] = (...args) => {
            if (overrides[name]) return overrides[name](...args);
            return desktop.backendCall(name, args);
          };
        }
        return target[name];
      },
      has(target, name) {
        return typeof name === 'string' && name !== 'then';
      },
    });
  };
})();
