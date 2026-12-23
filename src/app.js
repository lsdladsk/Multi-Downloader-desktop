/* Multi Downloader · 界面主逻辑
   当前运行在演示模式：数据来自 mock-api.js。
   接入 Python 后端时，把 createMockApi() 换成旧 web_server 的 /api 代理即可。 */
(function () {
  'use strict';

  const $ = (sel, root) => (root || document).querySelector(sel);
  const $$ = (sel, root) => Array.from((root || document).querySelectorAll(sel));

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach((key) => {
        const val = attrs[key];
        if (val === undefined || val === null || val === false) return;
        if (key === 'class') node.className = val;
        else if (key === 'text') node.textContent = val;
        else if (key.startsWith('on') && typeof val === 'function') node.addEventListener(key.slice(2), val);
        else node.setAttribute(key, val === true ? '' : String(val));
      });
    }
    (Array.isArray(children) ? children : [children]).forEach((child) => {
      if (child === undefined || child === null || child === false) return;
      node.appendChild(typeof child === 'string' || typeof child === 'number'
        ? document.createTextNode(String(child)) : child);
    });
    return node;
  }

  const SVG_NS = 'http://www.w3.org/2000/svg';
  function icon(d, extra) {
    const node = document.createElementNS(SVG_NS, 'svg');
    node.setAttribute('viewBox', '0 0 24 24');
    if (extra) node.setAttribute('class', extra);
    const path = document.createElementNS(SVG_NS, 'path');
    path.setAttribute('d', d);
    node.appendChild(path);
    return node;
  }

  /* 12 项采集类型（名称与提示语取自旧版 app.js） */
  const TYPES = [
    { no: '01', name: '采集视频', prompt: '请输入抖音/小红书/哔哩哔哩/新片场/快手视频分享链接' },
    { no: '02', name: '采集图片', prompt: '请输入抖音/小红书/哔哩哔哩图文分享链接' },
    { no: '03', name: '采集主页信息', prompt: '请输入抖音/小红书/哔哩哔哩个人主页链接' },
    { no: '04', name: '采集视频评论区', prompt: '请输入抖音/小红书/哔哩哔哩视频分享链接' },
    { no: '05', name: '采集图片评论区', prompt: '请输入抖音/小红书/哔哩哔哩图文分享链接' },
    { no: '06', name: '采集视频弹幕', prompt: '请输入抖音/小红书/哔哩哔哩视频分享链接' },
    { no: '07', name: '采集直播间弹幕', prompt: '请输入抖音直播间分享链接' },
    { no: '08', name: '采集批量视频', prompt: '请输入哔哩哔哩个人主页链接' },
    { no: '09', name: '采集番剧视频', prompt: '请输入哔哩哔哩番剧分享链接' },
    { no: '10', name: '采集选集视频', prompt: '请输入哔哩哔哩选集分享链接' },
    { no: '11', name: '采集合集视频', prompt: '请输入哔哩哔哩合集分享链接' },
    { no: '12', name: '采集音频文件', prompt: '请输入爱给网音频文件分享链接' },
  ];
  const NUMBER_TYPES = new Set(['08', '09', '10', '11']);

  /* 历史记录里存的是 save_type 名称，映射回 01-12 的功能编号（兼容改名前的旧记录） */
  const TYPE_NO_FALLBACK = {
    '采集评论区': '04',
    '采集图文评论区': '05',
    '采集动态评论区': '05',
    '采集直播弹幕': '07',
    '采集音频': '12',
  };
  function typeNoOf(name, no) {
    if (no) return String(no);
    const hit = TYPES.find((t) => t.name === name);
    return hit ? hit.no : (TYPE_NO_FALLBACK[name] || '');
  }

  const PLATFORMS = [
    { code: 'all', name: '全部', cls: 'all', pathKey: '' },
    { code: 'DY', name: '抖音', cls: 'dy', pathKey: 'dy' },
    { code: 'XHS', name: '小红书', cls: 'xhs', pathKey: 'xhs' },
    { code: 'BILIBILI', name: '哔哩哔哩', cls: 'bili', pathKey: 'bilibili' },
    { code: 'XINPIANCHANG', name: '新片场', cls: 'xpc', pathKey: 'xinpianchang' },
    { code: 'KS', name: '快手', cls: 'ks', pathKey: 'ks' },
    { code: 'AGW', name: '爱给网', cls: 'agw', pathKey: 'agw' },
  ];
  const PLATFORM_BY_CODE = {};
  PLATFORMS.forEach((p) => { PLATFORM_BY_CODE[p.code] = p; });

  const SETTING_DEFAULTS = {
    animOn: true,
    animSpeed: 1,
    thumbSize: 'large',
    quoteOn: true,
    enterQuick: false,
    autoPaste: true,
    topmost: true,
    resume: true,
    keepAudio: false,
    transcode: false,
    soundOn: false,
    completeAction: 'open_folder',
  };

  const APP_VERSION = '1.4.1';
  const desktop = window.desktop || null;
  const api = (window.createBackendApi && window.createBackendApi())
    || (window.createMockApi ? window.createMockApi() : null);

  const state = {
    page: 'act',
    settings: Object.assign({}, SETTING_DEFAULTS),
    paths: {},
    browser: {},
    aiInfo: {},
    keyInfo: {},
    errInfo: { count: 0 },
    tasks: [],
    cards: new Map(),
    history: [],
    currentType: TYPES[0],
    filterAct: 'all',
    filterHis: 'all',
    viewAct: 'card',
    viewHis: 'card',
    polling: false,
    quoteTimer: null,
    batchRunning: false,
    stopping: false,
    totalSuccess: 0,
    totalFailed: 0,
    historyDbDown: false,
    appliedTopmost: null,
  };

  /* ================= 轻提示 ================= */
  let toastTimer = null;
  function toast(message) {
    const node = $('#toast');
    if (!node) return;
    node.textContent = String(message || '');
    node.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => node.classList.remove('show'), 1900);
  }

  /* ================= 弹层框架（支持叠层） ================= */
  const modalRoot = $('#modalRoot');
  const layers = [];

  function pushLayer(opts) {
    const layerEl = el('div', { class: 'modal-layer' });
    const veil = el('div', { class: 'modal-veil' });
    const modal = el('section', { class: 'modal', role: 'dialog', 'aria-modal': 'true' });
    const head = el('div', { class: 'mhead' });
    const title = el('span', { class: 'mt', text: opts.title || '' });
    const closeBtn = el('button', { class: 'x', type: 'button', 'aria-label': '关闭', text: '×' });
    head.appendChild(title);
    head.appendChild(closeBtn);
    const body = el('div', { class: 'mbody' });
    const foot = el('div', { class: 'mfoot' });

    modal.appendChild(head);
    modal.appendChild(body);
    if (opts.buttons && opts.buttons.length) modal.appendChild(foot);
    layerEl.appendChild(veil);
    layerEl.appendChild(modal);
    modalRoot.appendChild(layerEl);

    let closed = false;
    let resolveClosed;
    const closedPromise = new Promise((resolve) => { resolveClosed = resolve; });

    const ctrl = {
      layerEl,
      modal,
      body,
      foot,
      title,
      closed: closedPromise,
      close(result) {
        if (closed) return;
        closed = true;
        const idx = layers.indexOf(ctrl);
        if (idx >= 0) layers.splice(idx, 1);
        layerEl.classList.add('closing');
        setTimeout(() => layerEl.remove(), 190);
        resolveClosed(result);
        if (typeof opts.onClose === 'function') opts.onClose(result);
      },
      setClosable(flag) {
        closable = !!flag;
        veil.style.pointerEvents = flag ? 'auto' : 'none';
      },
    };
    let closable = opts.closable !== false;

    if (opts.buildBody) opts.buildBody(body, ctrl);
    (opts.buttons || []).forEach((btnOpt) => {
      const kind = btnOpt.kind || 'ghost';
      const isPrimary = kind.split(/\s+/).includes('primary');
      const btn = el('button', {
        class: 'b ' + kind + (isPrimary ? '' : ' sm'),
        type: 'button',
        text: btnOpt.label || '确定',
      });
      if (btnOpt.id) btn.id = btnOpt.id;
      if (btnOpt.disabled) btn.disabled = true;
      btn.addEventListener('click', () => {
        Promise.resolve(btnOpt.onClick ? btnOpt.onClick(ctrl, btn) : ctrl.close(false)).catch((err) => {
          toast('操作失败：' + (err && err.message ? err.message : err));
        });
      });
      foot.appendChild(btn);
    });

    veil.addEventListener('click', () => { if (closable) ctrl.close(false); });
    closeBtn.addEventListener('click', () => { if (closable) ctrl.close(false); });
    layers.push(ctrl);
    if (opts.onMount) opts.onMount(ctrl);
    return ctrl;
  }

  function askConfirm(title, text, okLabel, danger) {
    return new Promise((resolve) => {
      pushLayer({
        title,
        onClose: (result) => resolve(result === true),
        buildBody: (body) => {
          body.appendChild(el('p', { class: 'mtext', text: text || '' }));
        },
        buttons: [
          { label: '取消', kind: 'ghost', onClick: (ctrl) => ctrl.close(false) },
          {
            label: okLabel || '继续',
            kind: 'primary' + (danger ? ' danger' : ''),
            onClick: (ctrl) => ctrl.close(true),
          },
        ],
        onMount: (ctrl) => {
          const okBtn = ctrl.foot.querySelector('.b.primary');
          if (okBtn) setTimeout(() => okBtn.focus(), 20);
        },
      });
    });
  }

  function alertBox(title, text, okLabel) {
    return new Promise((resolve) => {
      pushLayer({
        title,
        onClose: (result) => resolve(result === true),
        buildBody: (body) => {
          body.appendChild(el('p', { class: 'mtext', text: text || '' }));
        },
        buttons: [
          { label: okLabel || '知道了', kind: 'primary', onClick: (ctrl) => ctrl.close(true) },
        ],
        onMount: (ctrl) => {
          const okBtn = ctrl.foot.querySelector('.b.primary');
          if (okBtn) setTimeout(() => okBtn.focus(), 20);
        },
      });
    });
  }

  async function pickRule(kind, current) {
    if (!desktop) {
      toast('选择文件或文件夹仅在桌面程序中可用');
      return null;
    }
    if (kind === 'file') return desktop.pickFile(current, 'exe');
    return desktop.pickFolder(current);
  }

  function openEditModal(opts) {
    return new Promise((resolve) => {
      let inputEl = null;
      let hintEl = null;
      let saveCtrl = null;
      let busy = false;

      const doSave = async () => {
        if (!saveCtrl || busy || !inputEl) return;
        busy = true;
        if (hintEl) hintEl.classList.remove('err');
        try {
          const res = await opts.onSave(inputEl.value.trim());
          if (res && res.ok) {
            saveCtrl.close(true);
            if (opts.toastOnSuccess !== false) toast(opts.successToast || '已保存');
          } else if (hintEl) {
            hintEl.classList.add('err');
            hintEl.textContent = (res && res.error) || '保存失败';
          }
        } catch (err) {
          if (hintEl) {
            hintEl.classList.add('err');
            hintEl.textContent = '保存失败：' + (err && err.message ? err.message : err);
          }
        } finally {
          busy = false;
        }
      };

      saveCtrl = pushLayer({
        title: opts.title,
        onClose: (result) => resolve(result === true),
        buildBody: (body) => {
          body.appendChild(el('label', { for: 'mdEditInput', text: opts.label || '值' }));
          const row = el('div', { class: 'irow' });
          inputEl = el('input', {
            id: 'mdEditInput',
            type: opts.secret ? 'password' : 'text',
            autocomplete: 'off',
            spellcheck: 'false',
            placeholder: opts.placeholder || '',
          });
          inputEl.value = opts.value || '';
          row.appendChild(inputEl);
          if (opts.pick) {
            const browseBtn = el('button', {
              class: 'b soft sm',
              type: 'button',
              text: opts.browseLabel || '浏览…',
            });
            browseBtn.addEventListener('click', async () => {
              const res = await pickRule(opts.pick, inputEl.value.trim());
              if (res && res.ok && res.path) {
                inputEl.value = res.path;
                inputEl.focus();
                inputEl.setSelectionRange(res.path.length, res.path.length);
              } else if (res && res.error) {
                toast(res.error);
              }
            });
            row.appendChild(browseBtn);
          }
          body.appendChild(row);
          hintEl = el('p', { class: 'mhint', text: opts.hint || '' });
          body.appendChild(hintEl);
        },
        buttons: [
          { label: '取消', kind: 'ghost', onClick: (ctrl) => ctrl.close(false) },
          { label: opts.okLabel || '确定', kind: 'primary', onClick: () => doSave() },
        ],
        onMount: () => {
          setTimeout(() => {
            if (!inputEl) return;
            inputEl.focus();
            if (opts.secret) inputEl.select();
          }, 30);
          if (inputEl) {
            inputEl.addEventListener('keydown', (e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                doSave();
              }
            });
          }
          if (opts.load) {
            Promise.resolve(opts.load()).then((data) => {
              if (!data || !inputEl) return;
              if (data.value !== undefined && data.value !== null) inputEl.value = data.value;
              if (data.hint !== undefined && hintEl) {
                hintEl.classList.remove('err');
                hintEl.textContent = data.hint;
              }
            }).catch((err) => {
              if (hintEl) {
                hintEl.classList.add('err');
                hintEl.textContent = '读取失败：' + (err && err.message ? err.message : err);
              }
            });
          }
        },
      });
    });
  }

  function askNumber() {
    return new Promise((resolve) => {
      let inputEl = null;
      let closeFn = null;
      const submit = () => {
        if (!inputEl) return;
        const raw = (inputEl.value || '').trim();
        if (!/^\d+$/.test(raw)) {
          toast('请输入非负整数');
          inputEl.focus();
          return;
        }
        if (closeFn) closeFn(parseInt(raw, 10));
      };
      pushLayer({
        title: '采集数量',
        onClose: (result) => resolve(result === null || result === undefined ? null : result),
        buildBody: (body) => {
          body.appendChild(el('label', { for: 'numInput', text: '想采集多少个？' }));
          inputEl = el('input', {
            id: 'numInput', type: 'number', min: '0', step: '1', value: '0', inputmode: 'numeric',
          });
          body.appendChild(inputEl);
          body.appendChild(el('p', { class: 'mhint', text: '填 0 表示全部采集' }));
        },
        buttons: [
          { label: '取消', kind: 'ghost', onClick: (ctrl) => ctrl.close(null) },
          { label: '开始采集', kind: 'primary', onClick: () => submit() },
        ],
        onMount: (ctrl) => {
          closeFn = (value) => ctrl.close(value);
          setTimeout(() => {
            if (!inputEl) return;
            inputEl.focus();
            inputEl.select();
          }, 30);
          if (inputEl) {
            inputEl.addEventListener('keydown', (e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                submit();
              }
            });
          }
        },
      });
    });
  }

  /* ================= 采集类型 ================= */
  const linkInput = $('#linkInput');
  const typeMenu = $('#typeMenu');
  const typeLabel = $('#typeLabel');
  const btnClear = $('#btnClear');

  function closeMenus() {
    $$('.menu.open').forEach((menu) => menu.classList.remove('open'));
    $$('[aria-haspopup]').forEach((btn) => btn.setAttribute('aria-expanded', 'false'));
  }

  let countTimer = null;
  let countSeq = 0;

  function setLinkCount(n) {
    const countEl = $('#linkCount');
    if (!countEl) return;
    const value = Number(n) || 0;
    if (countEl.dataset.count === String(value)) return;
    countEl.dataset.count = String(value);
    countEl.replaceChildren(
      document.createTextNode('已输入 '),
      el('b', { text: String(value) }),
      document.createTextNode(' 条')
    );
  }

  function fallbackCount(text) {
    const seen = new Set();
    String(text || '').replace(/https?:\/\/[^\s\u4e00-\u9fa5]+/g, (m) => {
      seen.add(m);
      return m;
    });
    return seen.size;
  }

  /* 条数按「实际会建几个任务」算：调后端正则提取+去重后的链接数，不再按行数。
     输入变化后稍作防抖再请求，期间保留上一次的数字，避免闪错。 */
  function updateLinks() {
    const text = linkInput.value;
    btnClear.disabled = !text.trim();
    clearTimeout(countTimer);
    const seq = ++countSeq;
    if (!text.trim()) {
      setLinkCount(0);
      return;
    }
    const typeNo = state.currentType.no;
    countTimer = setTimeout(async () => {
      let n = fallbackCount(text);
      try {
        if (api && typeof api.count_links === 'function') {
          const res = await api.count_links(text, typeNo);
          if (seq !== countSeq) return;
          if (res && res.ok) n = Number(res.count) || 0;
        }
      } catch (err) { /* 后端不可用时退回地址粗数 */ }
      if (seq !== countSeq) return;
      setLinkCount(n);
    }, 140);
  }

  function buildTypeMenu() {
    typeMenu.replaceChildren();
    TYPES.forEach((t) => {
      const btn = el('button', { class: 'di', type: 'button', role: 'option' });
      btn.dataset.no = t.no;
      btn.appendChild(el('span', { class: 'no', text: t.no }));
      btn.appendChild(el('span', { class: 'nm', text: t.name }));
      btn.appendChild(el('i', { class: 'ck' }));
      btn.addEventListener('click', () => selectType(t));
      typeMenu.appendChild(btn);
    });
  }

  function selectType(type) {
    state.currentType = type;
    typeLabel.textContent = type.name;
    linkInput.placeholder = type.prompt + '，一行一个，可直接 Ctrl+V';
    $$('.di', typeMenu).forEach((item) => {
      const on = item.dataset.no === type.no;
      item.classList.toggle('sel', on);
      item.setAttribute('aria-selected', String(on));
    });
    closeMenus();
    updateLinks();
  }

  function bindTypeMenu() {
    const btn = $('#typeBtn');
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      const willOpen = !typeMenu.classList.contains('open');
      closeMenus();
      if (willOpen) {
        typeMenu.classList.add('open');
        btn.setAttribute('aria-expanded', 'true');
      }
    });
    document.addEventListener('click', (e) => {
      if (!e.target.closest('.wrap')) closeMenus();
    });
  }

  async function pasteFromClipboard() {
    let text = '';
    try {
      if (desktop && desktop.readClipboard) {
        text = await desktop.readClipboard();
      } else if (navigator.clipboard && navigator.clipboard.readText) {
        text = await navigator.clipboard.readText();
      } else {
        linkInput.focus();
        toast('请按 Ctrl+V 粘贴');
        return;
      }
    } catch (err) {
      linkInput.focus();
      toast('剪贴板不可用，请按 Ctrl+V 粘贴');
      return;
    }
    const add = String(text || '').trim();
    if (!add) {
      toast('剪贴板是空的');
      return;
    }
    const current = linkInput.value.trimEnd();
    linkInput.value = current ? current + '\n' + add : add;
    updateLinks();
    linkInput.focus();
  }

  function bindInputArea() {
    linkInput.addEventListener('input', updateLinks);

    /* 展开/收起输入框：多条链接时拉高输入区，方便查看完整内容 */
    const btnExpand = $('#btnExpand');
    const hero = linkInput.closest('.hero');
    if (btnExpand && hero) {
      btnExpand.addEventListener('click', () => {
        const expanded = hero.classList.toggle('expanded');
        btnExpand.setAttribute('aria-expanded', String(expanded));
        btnExpand.textContent = expanded ? '收起' : '展开';
        btnExpand.title = expanded ? '收起输入框' : '展开输入框查看完整内容';
        linkInput.focus();
      });
    }

    btnClear.addEventListener('click', () => {
      linkInput.value = '';
      updateLinks();
      linkInput.focus();
    });

    $('#btnPaste').addEventListener('click', pasteFromClipboard);

    /* 回车快速执行：默认关闭；开启后 Enter 执行、Shift+Enter 换行 */
    linkInput.addEventListener('keydown', (e) => {
      if (e.key !== 'Enter' || e.shiftKey || e.isComposing || e.keyCode === 229) return;
      if (!state.settings.enterQuick) return;
      e.preventDefault();
      startVideoDownload();
    });
  }

  /* ================= 页面切换 ================= */
  const PAGE_TITLES = { act: '下载', his: '历史', set: '设置' };

  function goPage(key) {
    if (!PAGE_TITLES[key]) return;
    state.page = key;
    $$('.rnav').forEach((btn) => {
      const on = btn.dataset.page === key;
      btn.classList.toggle('on', on);
      if (on) btn.setAttribute('aria-current', 'page');
      else btn.removeAttribute('aria-current');
    });
    const map = { act: '#pAct', his: '#pHis', set: '#pSet' };
    Object.keys(map).forEach((name) => {
      const page = $(map[name]);
      const on = name === key;
      page.hidden = !on;
      if (on) {
        page.style.animation = 'none';
        void page.offsetWidth;
        page.style.animation = '';
      }
    });
    const phead = $('#phead');
    phead.hidden = key === 'set';
    if (key !== 'set') $('#pTitle').textContent = PAGE_TITLES[key];
    closeMenus();
    const views = $('#views');
    if (views) views.scrollTop = 0;
    if (key === 'his') loadHistory();
    if (key === 'set') refreshSettings();
    updateFootStats();
  }

  /* ================= 底部语录 ================= */
  async function refreshQuote() {
    if (!api || !api.get_quote) return;
    try {
      const res = await api.get_quote();
      if (!res || !res.ok || !res.quote) return;
      const node = $('#footQuote');
      node.textContent = res.quote;
      node.title = res.quote;
    } catch (err) { /* 保持上一条 */ }
  }

  function startQuotes() {
    refreshQuote();
    if (!state.quoteTimer) state.quoteTimer = setInterval(refreshQuote, 60 * 1000);
  }

  /* ================= 开始下载与事件轮询 ================= */
  function normalizeTask(raw) {
    const pf = PLATFORM_BY_CODE[raw.platform] || {};
    return {
      id: raw.id,
      platform: raw.platform || 'DY',
      platformName: raw.platformName || pf.name || '抖音',
      platformClass: raw.platformClass || pf.cls || 'dy',
      typeNo: raw.typeNo || raw.type || '01',
      url: raw.url || '',
      title: raw.title || '',
      folder: raw.folder || '',
      stage: raw.stage || 'queued',
      progress: typeof raw.progress === 'number' ? raw.progress : null,
      text: raw.text || '',
      meta: raw.meta || '等待前面的任务完成',
      error: raw.error || '',
      sizeText: raw.sizeText || '',
      thumb: raw.thumb || '',
    };
  }

  async function startVideoDownload() {
    if (state.batchRunning) return;
    const hasLine = linkInput.value.split(/\r?\n/).some((line) => line.trim());
    if (!hasLine) {
      toast('请先粘贴链接');
      linkInput.focus();
      return;
    }
    if (!api || !api.start_video_download) {
      toast('后端未就绪');
      return;
    }
    let number = 0;
    if (NUMBER_TYPES.has(state.currentType.no)) {
      const picked = await askNumber();
      if (picked === null) return;
      number = picked;
    }
    if (btnDownload) btnDownload.disabled = true;
    try {
      const res = await api.start_video_download(linkInput.value, state.currentType.no, number);
      if (!res || !res.ok) {
        if (res && res.show_dialog) {
          alertBox('无法开始下载', res.error, '知道了');
        } else {
          toast((res && res.error) || '启动下载失败');
        }
        return;
      }
      const list = res.tasks || [];
      const added = [];
      list.forEach((raw, idx) => {
        if (state.tasks.some((t) => t.id === raw.id)) return;
        const task = normalizeTask(raw);
        state.tasks.push(task);
        addTaskCard(task, idx);
        added.push(task);
      });
      if (state.filterAct !== 'all' && added.some((t) => t.platform !== state.filterAct)) {
        state.filterAct = 'all';
        syncChipStates($('#actChips'), state.filterAct);
      }
      renderChips($('#actChips'), countByPlatform(state.tasks), state.filterAct, setActFilter);
      applyTaskFilter();
      updateFootStats();
      if (added.length) setBatchState(true);
      toast('已加入 ' + added.length + ' 个任务');
    } catch (err) {
      toast('启动下载失败：' + (err && err.message ? err.message : err));
    } finally {
      renderDownloadButton();
    }
  }

  /* ---------- 终止下载：下载中把「一键下载」换成红色「终止下载」 ---------- */
  function renderDownloadButton() {
    if (!btnDownload) return;
    const running = !!state.batchRunning;
    const stopping = running && !!state.stopping;
    btnDownload.classList.toggle('stop', running);
    btnDownload.classList.toggle('stopping', stopping);
    btnDownload.disabled = stopping;
    const label = $('#btnDownloadLabel');
    if (label) label.textContent = running ? (stopping ? '正在终止…' : '终止下载') : '一键下载';
    btnDownload.title = running ? '终止当前这一批下载' : '';
  }

  function setBatchState(running) {
    state.batchRunning = !!running;
    if (!state.batchRunning) state.stopping = false;
    renderDownloadButton();
  }

  async function stopVideoDownload() {
    if (!state.batchRunning || state.stopping) return;
    if (!api || typeof api.stop_download !== 'function') {
      toast('当前后端不支持终止下载，请重启应用');
      return;
    }
    state.stopping = true;
    renderDownloadButton();
    try {
      const res = await api.stop_download();
      if (!res || !res.ok) {
        state.stopping = false;
        renderDownloadButton();
        toast((res && res.error) || '终止失败');
        return;
      }
      if (!res.stopped) setBatchState(false);
    } catch (err) {
      state.stopping = false;
      renderDownloadButton();
      toast('终止失败：' + (err && err.message ? err.message : err));
    }
  }

  async function syncBatchState() {
    if (!api || !api.get_backend_status) return;
    try {
      const res = await api.get_backend_status();
      if (res && res.ok && res.running) setBatchState(true);
    } catch (err) { /* 忽略 */ }
  }

  function startPolling() {
    if (state.polling) return;
    state.polling = true;
    setInterval(async () => {
      if (!api || !api.poll_events) return;
      try {
        const res = await api.poll_events();
        const events = Array.isArray(res) ? res : ((res && res.events) || []);
        events.forEach(handleBackendEvent);
      } catch (err) { /* 静默重试 */ }
    }, 300);
  }

  function handleBackendEvent(ev) {
    if (!ev) return;
    if (ev.type === 'task') {
      updateTaskEvent(ev);
    } else if (ev.type === 'batch_done') {
      const okCount = Number(ev.success) || 0;
      const badCount = Number(ev.failed) || 0;
      const cancelCount = Number(ev.cancelled) || 0;
      state.totalSuccess += okCount;
      state.totalFailed += badCount;
      setBatchState(false);
      if (cancelCount > 0) {
        toast('已终止本次下载：成功 ' + okCount + ' 条，已终止 ' + cancelCount + ' 条');
      } else {
        toast('本次结束：成功 ' + okCount + ' 条，失败 ' + badCount + ' 条');
      }
      if (state.page === 'his') loadHistory();
      updateFootStats();
    } else if (ev.type === 'notice') {
      toast(ev.message || ev.title || '提示');
    } else if (ev.type === 'autopaste') {
      if (!state.settings.autoPaste) return;
      linkInput.value = ev.text || '';
      updateLinks();
      if (state.settings.topmost) flashTopmost();
    } else if (ev.type === 'browser') {
      if (ev.state === 'ok') {
        toast(ev.message || '完成');
      } else {
        toast((ev.name ? ev.name + '：' : '') + (ev.message || '操作失败'));
      }
    } else if (ev.type === 'barrage') {
      appendBarrage(ev.lines, ev.id);
    }
  }

  function flashTopmost() {
    if (!desktop || !desktop.setAlwaysOnTop) return;
    try { desktop.setAlwaysOnTop(true); } catch (err) { /* 忽略 */ }
    setTimeout(() => {
      try { desktop.setAlwaysOnTop(false); } catch (err) { /* 忽略 */ }
    }, 300);
  }

  function updateTaskEvent(ev) {
    const task = state.tasks.find((t) => t.id === ev.id);
    if (!task) return;
    const prevStage = task.stage;
    if (ev.title !== undefined) task.title = ev.title;
    if (ev.folder !== undefined) task.folder = ev.folder;
    if (ev.thumb !== undefined) task.thumb = ev.thumb;
    if (ev.stage !== undefined) task.stage = ev.stage;
    if ('progress' in ev) task.progress = typeof ev.progress === 'number' ? ev.progress : null;
    if (ev.meta !== undefined) task.meta = ev.meta;
    if (ev.text !== undefined) task.text = ev.text;
    if (ev.error !== undefined) task.error = ev.error;
    updateTaskCard(task);
    updateFootStats();
    if (task.stage === 'success' && prevStage !== 'success') onTaskSuccess(task);
  }

  function playChime() {
    try {
      const AudioCtor = window.AudioContext || window.webkitAudioContext;
      if (!AudioCtor) return;
      const ctx = new AudioCtor();
      const now = ctx.currentTime;
      [880, 1320].forEach((freq, idx) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.value = freq;
        const start = now + idx * 0.13;
        gain.gain.setValueAtTime(0.0001, start);
        gain.gain.exponentialRampToValueAtTime(0.16, start + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.28);
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(start);
        osc.stop(start + 0.3);
      });
    } catch (err) { /* 忽略音频失败 */ }
  }

  function onTaskSuccess(task) {
    if (state.settings.soundOn) playChime();
    if (state.settings.completeAction === 'notify') {
      const title = task.title || '任务已完成';
      if (desktop && desktop.notify) desktop.notify('下载完成', title);
      else toast('完成通知：' + title);
    }
  }

  /* ================= 任务卡片 ================= */
  function createTaskCard(task) {
    const card = el('article', { class: 'tcard', 'data-id': task.id });
    const typeNo = typeNoOf('', task.typeNo) || '01';
    const thumbWrap = el('div', { class: 'thumbwrap' });
    const thumb = el('div', { class: 'thumb' });
    thumb.appendChild(el('div', { class: 'frame' }));
    thumb.appendChild(el('span', { class: 'tnum', text: typeNo }));
    thumb.appendChild(el('span', { class: 'hd', text: typeNo }));
    thumb.appendChild(el('div', { class: 'shine' }));
    thumb.appendChild(el('span', { class: 'play', text: '▶' }));
    thumbWrap.appendChild(thumb);

    const info = el('div', { class: 'tinfo' });
    const row1 = el('div', { class: 'trow1' });
    const pf = PLATFORM_BY_CODE[task.platform] || { cls: 'dy', name: '抖音' };
    const plat = el('span', { class: 'plat ' + (task.platformClass || pf.cls) });
    plat.appendChild(el('i'));
    plat.appendChild(document.createTextNode(task.platformName || pf.name));
    const typeChip = el('span', { class: 'typechip', text: typeNo, title: '功能编号' });
    const title = el('span', { class: 'ttitle' });
    const skTitle = el('span', { class: 'skel sk-line sk-title' });
    row1.appendChild(plat);
    row1.appendChild(typeChip);
    row1.appendChild(title);
    row1.appendChild(skTitle);

    const url = el('div', { class: 'turl' });
    const skUrl = el('span', { class: 'skel sk-line sk-url' });
    const pathRow = el('div', { class: 'tpath' });
    pathRow.appendChild(icon('M3 7.5h6l1.8 2H21V19H3z'));
    pathRow.appendChild(el('code'));
    info.appendChild(row1);
    info.appendChild(url);
    info.appendChild(skUrl);
    info.appendChild(pathRow);

    const tstate = el('div', { class: 'tstate' });
    const stline = el('div', { class: 'stline' });
    const label = el('span', { class: 'stlabel' });
    const stright = el('span', { class: 'stright' });
    const pct = el('span', { class: 'pctnum' });
    const check = el('span', { class: 'check' });
    check.appendChild(icon('M5 12.5l4.5 4.5L19 7.5'));
    stright.appendChild(pct);
    stright.appendChild(check);
    stline.appendChild(label);
    stline.appendChild(stright);
    const track = el('div', { class: 'track' });
    const fill = el('div', { class: 'fill' });
    track.appendChild(fill);
    const submeta = el('div', { class: 'submeta' });
    tstate.appendChild(stline);
    tstate.appendChild(track);
    tstate.appendChild(submeta);

    card.appendChild(el('span', { class: 'seq', text: '' }));
    card.appendChild(thumbWrap);
    card.appendChild(info);
    card.appendChild(tstate);
    attachTilt(thumbWrap, thumb);
    return card;
  }

  function attachTilt(wrap, thumb) {
    wrap.addEventListener('mousemove', (e) => {
      if (!state.settings.animOn) return;
      if (thumb.classList.contains('skel')) return;
      const rect = wrap.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const x = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
      const y = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
      thumb.style.transition = 'transform .1s linear, box-shadow .3s var(--ease)';
      thumb.style.transform = 'rotateX(' + ((0.5 - y) * 10).toFixed(2) + 'deg) rotateY('
        + ((x - 0.5) * 10).toFixed(2) + 'deg) scale(1.03)';
      thumb.style.setProperty('--mx', (x * 100) + '%');
      thumb.style.setProperty('--my', (y * 100) + '%');
    });
    wrap.addEventListener('mouseleave', () => {
      thumb.style.transition = '';
      thumb.style.transform = '';
    });
  }

  function updateTaskCard(task) {
    const card = state.cards.get(task.id);
    if (!card) return;
    card.className = 'tcard stage-' + task.stage;
    card.dataset.platform = task.platform;

    const thumb = card.querySelector('.thumb');
    const pf = PLATFORM_BY_CODE[task.platform] || { cls: 'dy' };
    const thumbClass = task.platformClass || pf.cls || 'dy';
    const hadImg = thumb.classList.contains('has-img');
    if (task.stage === 'parsing') {
      thumb.className = 'thumb skel';
    } else {
      thumb.className = 'thumb t-' + thumbClass + (hadImg ? ' has-img' : '');
      if (task.thumb) {
        let img = thumb.querySelector('img');
        if (!img) {
          img = el('img', { alt: '' });
          img.addEventListener('load', () => thumb.classList.add('has-img'));
          img.addEventListener('error', () => {
            img.remove();
            thumb.classList.remove('has-img');
          });
          thumb.insertBefore(img, thumb.firstChild);
        }
        if (img.getAttribute('src') !== task.thumb) img.src = task.thumb;
        else if (img.complete && img.naturalWidth) thumb.classList.add('has-img');
      } else {
        const oldImg = thumb.querySelector('img');
        if (oldImg) oldImg.remove();
        thumb.classList.remove('has-img');
      }
    }

    card.querySelector('.ttitle').textContent = task.title || '等待解析…';
    card.querySelector('.turl').textContent = task.url || '';
    card.querySelector('.tpath code').textContent = task.folder || '等待保存路径…';

    const tstate = card.querySelector('.tstate');
    tstate.dataset.state = task.stage;
    const label = card.querySelector('.stlabel');
    const pct = card.querySelector('.pctnum');
    const check = card.querySelector('.check');
    const track = card.querySelector('.track');
    const fill = card.querySelector('.fill');
    const submeta = card.querySelector('.submeta');

    label.className = 'stlabel';
    pct.hidden = true;
    pct.textContent = '';
    check.hidden = true;
    submeta.classList.remove('bad');
    submeta.title = '';
    track.hidden = false;

    if (task.stage === 'queued') {
      label.classList.add('gray');
      label.textContent = task.text || '排队中';
      track.hidden = true;
      submeta.textContent = task.meta || '等待前面的任务完成';
    } else if (task.stage === 'parsing') {
      label.classList.add('blue');
      label.textContent = '解析中…';
      fill.className = 'fill indet';
      fill.style.width = '';
      submeta.textContent = task.meta || '正在读取视频信息';
    } else if (task.stage === 'downloading') {
      label.classList.add('green');
      label.textContent = task.text || '下载中';
      if (typeof task.progress === 'number') {
        const value = Math.max(0, Math.min(100, task.progress));
        pct.hidden = false;
        pct.textContent = Math.round(value) + '%';
        fill.className = 'fill';
        fill.style.width = value + '%';
      } else {
        fill.className = 'fill indet';
        fill.style.width = '';
      }
      submeta.textContent = task.meta || '正在下载…';
    } else if (task.stage === 'success') {
      label.classList.add('green');
      label.textContent = task.text || '已完成';
      check.hidden = false;
      fill.className = 'fill';
      fill.style.width = '100%';
      track.hidden = true;
      submeta.textContent = task.meta || task.sizeText || '';
    } else if (task.stage === 'cancelled') {
      label.classList.add('gray');
      label.textContent = '已终止';
      track.hidden = true;
      submeta.textContent = task.meta || '已手动终止';
    } else {
      label.classList.add('red');
      label.textContent = task.text || '下载失败';
      track.hidden = true;
      submeta.classList.add('bad');
      submeta.textContent = task.error || task.meta || '下载失败';
      submeta.title = task.error || task.meta || '下载失败';
    }
  }

  function addTaskCard(task, orderIdx) {
    const list = $('#taskList');
    const card = createTaskCard(task);
    const delay = Math.min(Number(orderIdx) || 0, 12) * 0.03;
    card.style.animationDelay = delay.toFixed(2) + 's';
    list.appendChild(card);
    state.cards.set(task.id, card);
    updateTaskCard(task);
    renumberCards(list, '.tcard');
  }

  /* 序号按当前可见卡片连续编号（筛选后也不会跳号） */
  function renumberCards(list, selector) {
    if (!list) return;
    let n = 0;
    $$(selector, list).forEach((card) => {
      if (card.hidden) return;
      n += 1;
      const seq = card.querySelector('.seq');
      if (seq) seq.textContent = String(n);
    });
  }

  function countByPlatform(items) {
    const counts = { all: items.length };
    PLATFORMS.forEach((p) => {
      if (p.code !== 'all') counts[p.code] = 0;
    });
    items.forEach((item) => {
      const code = item.platform || 'DY';
      if (counts[code] === undefined) counts[code] = 0;
      counts[code] += 1;
    });
    return counts;
  }

  function syncChipStates(container, active) {
    $$('.chip', container).forEach((chip) => {
      chip.classList.toggle('on', chip.dataset.filter === active);
    });
  }

  function renderChips(container, counts, active, onPick) {
    if (!container) return;
    container.replaceChildren();
    PLATFORMS.forEach((p) => {
      const chip = el('button', {
        class: 'chip' + (p.code === active ? ' on' : ''),
        type: 'button',
      });
      chip.dataset.filter = p.code;
      chip.appendChild(el('span', { class: 'dot ' + p.cls }));
      chip.appendChild(document.createTextNode(p.name));
      const num = el('span', { class: 'n', text: String(counts[p.code] || 0) });
      chip.appendChild(num);
      chip.addEventListener('click', () => onPick(p.code));
      container.appendChild(chip);
    });
  }

  function setEmptyText(elNode, title, sub) {
    if (!elNode) return;
    const t = $('.empty-t', elNode);
    const s = $('.empty-s', elNode);
    if (t) t.textContent = title;
    if (s) s.textContent = sub;
  }

  function setActFilter(code) {
    state.filterAct = code;
    syncChipStates($('#actChips'), code);
    applyTaskFilter();
    updateFootStats();
  }

  function applyTaskFilter() {
    let shown = 0;
    state.cards.forEach((card) => {
      const hit = state.filterAct === 'all' || card.dataset.platform === state.filterAct;
      card.hidden = !hit;
      if (hit) shown += 1;
    });
    const empty = $('#taskEmpty');
    if (state.tasks.length === 0) {
      setEmptyText(empty, '还没有任务', '粘贴链接后点「一键下载」');
      empty.hidden = false;
    } else if (shown === 0) {
      setEmptyText(empty, '这个平台还没有任务', '点上方「全部」查看其它平台');
      empty.hidden = false;
    } else {
      empty.hidden = true;
    }
    const pill = $('#taskCount');
    if (pill) pill.textContent = String(state.tasks.length);
    renumberCards($('#taskList'), '.tcard');
    return shown;
  }

  function taskSummary(list) {
    if (!list.length) return '0 个任务';
    let downloading = 0;
    let parsing = 0;
    let done = 0;
    let failed = 0;
    let cancelled = 0;
    let queued = 0;
    list.forEach((t) => {
      if (t.stage === 'downloading') downloading += 1;
      else if (t.stage === 'parsing') parsing += 1;
      else if (t.stage === 'success') done += 1;
      else if (t.stage === 'failed') failed += 1;
      else if (t.stage === 'cancelled') cancelled += 1;
      else queued += 1;
    });
    const parts = [];
    if (downloading) parts.push(downloading + ' 个下载中');
    if (parsing) parts.push(parsing + ' 个解析中');
    if (done) parts.push(done + ' 个已完成');
    if (failed) parts.push(failed + ' 个失败');
    if (cancelled) parts.push(cancelled + ' 个已终止');
    if (queued) parts.push(queued + ' 个排队');
    return parts.join(' · ');
  }

  function updateFootStats() {
    const node = $('#footStats');
    if (!node) return;
    if (state.page === 'act') {
      const visible = state.tasks.filter((t) => state.filterAct === 'all' || t.platform === state.filterAct);
      node.textContent = taskSummary(visible);
    } else if (state.page === 'his') {
      const shown = state.history.filter((it) => state.filterHis === 'all' || it.platform === state.filterHis).length;
      node.textContent = shown + ' 条记录';
    } else {
      node.textContent = taskSummary(state.tasks);
    }
  }

  function bindViewSwitch(switcher, list, key) {
    if (!switcher || !list) return;
    switcher.addEventListener('click', (e) => {
      const btn = e.target.closest('button');
      if (!btn) return;
      const view = btn.dataset.view;
      $$('button', switcher).forEach((b) => b.classList.toggle('on', b === btn));
      state[key] = view;
      list.classList.toggle('compact', view === 'compact');
    });
  }

  function applyThumbSize() {
    const mode = state.settings.thumbSize;
    ['#taskList', '#hisList'].forEach((sel) => {
      const node = $(sel);
      if (!node) return;
      node.classList.toggle('thumb-small', mode === 'small');
      node.classList.toggle('thumb-off', mode === 'off');
    });
  }

  /* ================= 历史页 ================= */
  function fmtSize(bytes) {
    const n = Number(bytes) || 0;
    if (n <= 0) return '—';
    if (n < 1024) return n + ' B';
    if (n < 1048576) return Math.round(n / 1024) + ' KB';
    if (n < 1073741824) return (n / 1048576).toFixed(1) + ' MB';
    return (n / 1073741824).toFixed(2) + ' GB';
  }

  async function openHistoryFolder(item) {
    if (!api || !api.open_folder) return;
    try {
      const res = await api.open_folder(item.folder);
      if (!res || !res.ok) toast((res && res.error) || '目录不存在');
    } catch (err) {
      toast('打开失败：' + (err && err.message ? err.message : err));
    }
  }

  function toFileUrl(path) {
    const text = String(path || '').trim();
    if (!text) return '';
    if (/^(data:|https?:|file:)/i.test(text)) return text;
    return 'file:///' + encodeURI(text.replace(/\\/g, '/').replace(/^\/+/, ''));
  }

  function historyCard(item) {
    const pf = PLATFORM_BY_CODE[item.platform] || {};
    const cls = item.platformClass || pf.cls || 'dy';
    const card = el('article', {
      class: 'hcard',
      'data-id': item.id,
      'data-platform': item.platform || '',
    });

    const typeNo = typeNoOf(item.typeName, item.typeNo || item.type || '');
    const thumbWrap = el('div', { class: 'thumbwrap' });
    const thumb = el('div', { class: 'thumb t-' + cls });
    thumb.appendChild(el('div', { class: 'frame' }));
    thumb.appendChild(el('span', { class: 'tnum', text: typeNo }));
    thumb.appendChild(el('span', { class: 'hd', text: typeNo }));
    thumb.appendChild(el('div', { class: 'shine' }));
    thumb.appendChild(el('span', { class: 'play', text: '▶' }));
    const coverSrc = item.thumb || toFileUrl(item.cover);
    if (coverSrc) {
      const img = el('img', { alt: '' });
      img.addEventListener('load', () => thumb.classList.add('has-img'));
      img.addEventListener('error', () => {
        img.remove();
        thumb.classList.remove('has-img');
      });
      img.src = coverSrc;
      thumb.insertBefore(img, thumb.firstChild);
    }
    thumbWrap.appendChild(thumb);
    attachTilt(thumbWrap, thumb);

    const info = el('div', { class: 'tinfo' });
    const name = el('div', { class: 'hname' });
    name.appendChild(el('span', { class: 'hname-t', text: item.title || '(无标题)' }));
    if (item.state && item.state.indexOf('成功') === -1) {
      name.appendChild(el('span', { class: 'flag', text: item.state || '失败' }));
    }
    const meta = el('div', { class: 'hmeta' });
    if (item.platformName) {
      const plat = el('span', { class: 'plat ' + cls });
      plat.appendChild(el('i'));
      plat.appendChild(document.createTextNode(item.platformName));
      meta.appendChild(plat);
    } else {
      meta.appendChild(el('span', { text: item.typeName || '—' }));
    }
    if (typeNo) meta.appendChild(el('span', { class: 'typechip', text: typeNo, title: '功能编号' }));
    meta.appendChild(el('span', { text: item.resolution || '—' }));
    meta.appendChild(el('span', { class: 'sep' }));
    meta.appendChild(el('span', { text: item.sizeText || fmtSize(item.size) }));
    meta.appendChild(el('span', { class: 'sep' }));
    const timeText = (item.time || '').slice(0, 16) || '—';
    meta.appendChild(el('span', { text: timeText }));
    if (item.author || item.link) {
      meta.appendChild(el('span', { class: 'sep' }));
      const author = el('span', { class: 'hauthor', text: item.author || item.link || '' });
      author.title = item.author || item.link || '';
      meta.appendChild(author);
    }
    info.appendChild(name);
    info.appendChild(meta);

    const acts = el('div', { class: 'hacts' });
    const openBtn = el('button', { class: 'b lblue mini', type: 'button', text: '打开' });
    openBtn.addEventListener('click', () => openHistoryFolder(item));
    const delBtn = el('button', { class: 'b soft mini danger-text', type: 'button', text: '删除' });
    delBtn.addEventListener('click', () => removeHistory(item));
    acts.appendChild(openBtn);
    acts.appendChild(delBtn);

    card.appendChild(el('span', { class: 'seq', text: '' }));
    card.appendChild(thumbWrap);
    card.appendChild(info);
    card.appendChild(acts);
    return card;
  }

  function setHisFilter(code) {
    state.filterHis = code;
    syncChipStates($('#hisChips'), code);
    applyHistoryFilter();
    updateFootStats();
  }

  function applyHistoryFilter() {
    let shown = 0;
    $$('#hisList .hcard').forEach((card) => {
      const hit = state.filterHis === 'all' || card.dataset.platform === state.filterHis;
      card.hidden = !hit;
      if (hit) shown += 1;
    });
    const empty = $('#hisEmpty');
    if (state.history.length === 0) {
      if (state.historyDbDown) setEmptyText(empty, '连不上本地数据库', '请确认本地数据文件可访问');
      else setEmptyText(empty, '还没有下载记录', '下载完成后会出现在这里');
      empty.hidden = false;
    } else if (shown === 0) {
      setEmptyText(empty, '这个平台还没有记录', '点上方「全部」查看其它平台');
      empty.hidden = false;
    } else {
      empty.hidden = true;
    }
    const pill = $('#hisCountPill');
    if (pill) pill.textContent = String(state.history.length);
    const clearBtn = $('#btnClearHistory');
    if (clearBtn) clearBtn.hidden = state.history.length === 0;
    renumberCards($('#hisList'), '.hcard');
    return shown;
  }

  function renderHistory() {
    const list = $('#hisList');
    if (!list) return;
    list.replaceChildren();
    state.history.forEach((item, idx) => {
      const card = historyCard(item);
      card.style.animationDelay = (Math.min(idx, 10) * 0.03).toFixed(2) + 's';
      list.appendChild(card);
    });
    renderChips($('#hisChips'), countByPlatform(state.history), state.filterHis, setHisFilter);
    applyHistoryFilter();
    updateFootStats();
  }

  async function loadHistory() {
    if (!api || !api.get_history) return;
    try {
      const res = await api.get_history();
      if (!res || !res.ok) {
        toast((res && res.error) || '读取历史记录失败');
        return;
      }
      state.history = (res.items || []).map((item) => {
        if (item.thumb || !item.cover) return item;
        return Object.assign({}, item, { thumb: toFileUrl(item.cover) });
      });
      state.historyDbDown = !res.db_available && state.history.length === 0;
      renderHistory();
    } catch (err) {
      toast('读取历史记录失败：' + (err && err.message ? err.message : err));
    }
  }

  async function removeHistory(item) {
    if (!api || !api.delete_history) return;
    const title = (item.title || '这条记录').slice(0, 24);
    const go = await askConfirm(
      '删除这条记录？',
      '「' + title + '」只从数据库里去掉这条历史，已经下载到磁盘的文件不会被删。',
      '删除',
      true
    );
    if (!go) return;
    try {
      const res = await api.delete_history(item.id);
      if (!res || !res.ok) {
        toast((res && res.error) || '删除失败');
        return;
      }
      state.history = state.history.filter((one) => String(one.id) !== String(item.id));
      renderHistory();
      toast('已删除这条记录');
    } catch (err) {
      toast('删除失败：' + (err && err.message ? err.message : err));
    }
  }

  async function clearHistory() {
    if (!api || !api.clear_history) return;
    const count = state.history.length;
    if (!count) {
      toast('还没有历史记录');
      return;
    }
    const go = await askConfirm(
      '清空全部历史记录？',
      '将删除数据库里的 ' + count + ' 条记录，已下载的文件不会被删。这个操作不能撤销。',
      '全部清空',
      true
    );
    if (!go) return;
    try {
      const res = await api.clear_history();
      if (!res || !res.ok) {
        toast((res && res.error) || '清空失败');
        return;
      }
      state.history = [];
      renderHistory();
      toast('已清空 ' + ((res && res.removed) || count) + ' 条记录');
    } catch (err) {
      toast('清空失败：' + (err && err.message ? err.message : err));
    }
  }

  /* ================= 设置页 ================= */
  const SWITCH_BINDINGS = [
    ['#setAnimOn', 'animOn'],
    ['#setQuoteOn', 'quoteOn'],
    ['#setEnterQuick', 'enterQuick'],
    ['#setAutoPaste', 'autoPaste'],
    ['#setTopmost', 'topmost'],
    ['#setResume', 'resume'],
    ['#setKeepAudio', 'keepAudio'],
    ['#setTranscode', 'transcode'],
    ['#setSoundOn', 'soundOn'],
  ];

  function setSwitch(node, on) {
    if (!node) return;
    node.classList.toggle('on', !!on);
    node.setAttribute('aria-checked', String(!!on));
  }

  function setSegValue(node, value) {
    if (!node) return;
    $$('button', node).forEach((btn) => {
      btn.classList.toggle('on', btn.dataset.val === String(value));
    });
  }

  function applyUiSettings() {
    const st = state.settings;
    document.body.classList.toggle('no-anim', !st.animOn);
    document.body.classList.toggle('motion-off', !st.animOn);
    const speed = Number(st.animSpeed) || 1;
    document.documentElement.style.setProperty('--sp', String(speed));
  }

  function applySettingsValues(raw) {
    if (!raw) return;
    Object.keys(SETTING_DEFAULTS).forEach((key) => {
      if (raw[key] !== undefined) state.settings[key] = raw[key];
    });
    SWITCH_BINDINGS.forEach(([sel, key]) => setSwitch($(sel), state.settings[key]));
    const speedEl = $('#setAnimSpeed');
    if (speedEl) speedEl.value = String(state.settings.animSpeed);
    const speedVal = $('#setAnimSpeedVal');
    if (speedVal) speedVal.textContent = (Number(state.settings.animSpeed) || 1).toFixed(1) + 'x';
    setSegValue($('#setThumbSize'), state.settings.thumbSize);
    setSegValue($('#setCompleteAction'), state.settings.completeAction);
    const quote = $('#footQuote');
    if (quote) quote.hidden = !state.settings.quoteOn;
    applyUiSettings();
    applyThumbSize();
  }

  function applyBrowserToDom(b) {
    if (!b) return;
    state.browser = Object.assign({}, state.browser, b);
    const launch = $('#bpLaunch');
    if (launch) {
      launch.textContent = b.launch_path || '（未设置）';
      launch.title = b.launch_path || '';
    }
    const folder = $('#bpUserFolder');
    if (folder) {
      folder.textContent = b.user_folder || '（未设置）';
      folder.title = b.user_folder || '';
    }
    const port = $('#bpPort');
    if (port) port.textContent = b.port ? '当前 ' + b.port : '（未设置）';
    $$('[data-bflag]').forEach((btn) => setSwitch(btn, !!b[btn.dataset.bflag]));
  }

  function setText(sel, text, title) {
    const node = $(sel);
    if (!node) return;
    node.textContent = text;
    node.title = title === undefined ? text : title;
  }

  function applyPathsToDom(paths) {
    Object.keys(paths || {}).forEach((key) => {
      const value = paths[key] || '';
      setText('[data-pathval="' + key + '"]', value || '（未设置）', value);
    });
  }

  async function refreshSettings() {
    if (!api) return;
    try {
      const appRes = api.get_app_settings ? await api.get_app_settings() : null;
      const cfgRes = api.get_config ? await api.get_config() : null;
      const setRes = api.get_settings ? await api.get_settings() : null;
      const keyRes = api.get_key ? await api.get_key() : null;
      const errRes = api.get_error_log ? await api.get_error_log() : null;
      const aiRes = api.ai_options ? await api.ai_options() : null;

      if (appRes && appRes.ok && appRes.settings) applySettingsValues(appRes.settings);
      if (cfgRes && cfgRes.ok) applyPathsToDom(cfgRes.paths);
      if (setRes && setRes.ok) {
        (setRes.save || []).forEach((row) => {
          setText('[data-pathval="' + row.key + '"]', row.path || '（未设置）', row.path || '');
        });
        applyBrowserToDom(setRes.browser || {});
      }
      if (keyRes && keyRes.ok) {
        state.keyInfo = keyRes;
        const used = Number(keyRes.used_times) || 0;
        const tail = keyRes.key ? String(keyRes.key).slice(-4) : '';
        setText('#keyVal', (keyRes.activated ? '已激活' : '未激活') + ' · 今日 ' + used + '/20',
          tail ? '当前密钥尾号 ' + tail : '');
      }
      if (errRes && errRes.ok) {
        state.errInfo = errRes;
        setText('#errVal', errRes.count > 0 ? '最近 ' + errRes.count + ' 条' : '暂无报错');
      }
      if (aiRes && aiRes.ok) {
        state.aiInfo = aiRes;
        setText('#aiBaseVal', aiRes.api_base || '（未设置）');
        setText('#aiModelVal', aiRes.model || '（未设置）');
        const badge = $('#aiModelBadge');
        if (badge) badge.textContent = aiRes.configured ? (aiRes.model || '已连接') : '未连接';
        setText('#aiKeyVal', aiRes.configured ? '已设置 · 尾号 ' + (aiRes.key_hint || '') : '未设置');
      }
    } catch (err) {
      toast('读取设置失败：' + (err && err.message ? err.message : err));
    }
  }

  async function saveSetting(key, value) {
    state.settings[key] = value;
    applyUiSettings();
    if (!api || !api.set_setting) return true;
    try {
      const res = await api.set_setting(key, value);
      return !!(res && res.ok);
    } catch (err) {
      return false;
    }
  }

  function bindSwitches() {
    SWITCH_BINDINGS.forEach(([sel, key]) => {
      const node = $(sel);
      if (!node) return;
      node.addEventListener('click', async () => {
        const next = !node.classList.contains('on');
        setSwitch(node, next);
        const ok = await saveSetting(key, next);
        if (!ok) {
          await saveSetting(key, !next);
          setSwitch(node, !next);
          toast('保存失败');
        }
      });
    });
  }

  function bindSettingsTabs() {
    const snav = $('#snav');
    if (!snav) return;
    snav.addEventListener('click', (e) => {
      const btn = e.target.closest('[data-stab]');
      if (!btn) return;
      const key = btn.dataset.stab;
      $$('button', snav).forEach((b) => {
        const on = b === btn;
        b.classList.toggle('on', on);
        b.setAttribute('aria-selected', String(on));
      });
      $$('.stab').forEach((pane) => {
        const on = pane.id === 'stab-' + key;
        pane.hidden = !on;
        if (!on) return;
        pane.style.animation = 'none';
        void pane.offsetWidth;
        pane.style.animation = '';
      });
      const views = $('#views');
      if (views) views.scrollTop = 0;
    });
  }

  function bindSpeedControl() {
    const speed = $('#setAnimSpeed');
    const label = $('#setAnimSpeedVal');
    if (!speed) return;
    speed.addEventListener('input', () => {
      const value = Number(speed.value) || 1;
      if (label) label.textContent = value.toFixed(1) + 'x';
      document.documentElement.style.setProperty('--sp', String(value));
      state.settings.animSpeed = value;
    });
    speed.addEventListener('change', async () => {
      const ok = await saveSetting('animSpeed', Number(speed.value) || 1);
      if (!ok) toast('保存失败');
    });
  }

  function bindSegControls() {
    const thumbSeg = $('#setThumbSize');
    if (thumbSeg) {
      thumbSeg.addEventListener('click', async (e) => {
        const btn = e.target.closest('button[data-val]');
        if (!btn) return;
        const value = btn.dataset.val;
        setSegValue(thumbSeg, value);
        state.settings.thumbSize = value;
        applyThumbSize();
        if (!(await saveSetting('thumbSize', value))) toast('保存失败');
      });
    }
    const actSeg = $('#setCompleteAction');
    if (actSeg) {
      actSeg.addEventListener('click', async (e) => {
        const btn = e.target.closest('button[data-val]');
        if (!btn) return;
        const value = btn.dataset.val;
        setSegValue(actSeg, value);
        state.settings.completeAction = value;
        if (!(await saveSetting('completeAction', value))) toast('保存失败');
      });
    }
  }

  function bindPathEdits() {
    $$('[data-path-edit]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        if (!api || !api.set_save_path) return;
        const key = btn.dataset.pathEdit;
        const name = btn.dataset.pathName || key;
        const node = $('[data-pathval="' + key + '"]');
        const cur = node && node.textContent !== '（未设置）' ? node.textContent.trim() : '';
        const ok = await openEditModal({
          title: '修改保存路径',
          label: name + ' 保存到',
          value: cur,
          placeholder: '例如 D:\\下载\\' + name,
          hint: '点「浏览…」选目录，或直接粘贴；目录不存在会自动创建。',
          pick: 'folder',
          onSave: (value) => api.set_save_path(key, value),
          successToast: '保存路径已更新',
        });
        if (ok) refreshSettings();
      });
    });
  }

  const BEDIT = {
    launch_path: { title: '修改浏览器启动路径', label: '浏览器 exe 完整路径', hint: '点「选择 exe…」挑浏览器，或直接粘贴完整路径。', pick: 'file', browse: '选择 exe…' },
    user_folder: { title: '修改用户文件夹', label: '浏览器用户数据目录', hint: '存放登录态的目录，换目录等于换一份登录态。', pick: 'folder' },
    port: { title: '换调试端口', label: '调试端口（1-65535）', hint: '默认 9222；被其他程序占用时换一个。', pick: null },
  };

  function bindBrowserEdits() {
    $$('[data-bedit]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        if (!api || !api.set_browser_option) return;
        const name = btn.dataset.bedit;
        const conf = BEDIT[name] || { title: '修改', label: '值', hint: '' };
        let cur = '';
        if (name === 'launch_path') cur = state.browser.launch_path || '';
        else if (name === 'user_folder') cur = state.browser.user_folder || '';
        else if (name === 'port') cur = state.browser.port ? String(state.browser.port) : '';
        const ok = await openEditModal({
          title: conf.title, label: conf.label, value: cur, hint: conf.hint,
          pick: conf.pick, browseLabel: conf.browse,
          onSave: (value) => api.set_browser_option(name, value),
        });
        if (ok) refreshSettings();
      });
    });
  }


  function bindBrowserFlags() {
    $$('[data-bflag]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const name = btn.dataset.bflag;
        const next = !btn.classList.contains('on');
        setSwitch(btn, next);
        if (!api || !api.set_browser_flag) return;
        try {
          const res = await api.set_browser_flag(name, next);
          if (!res || !res.ok) throw new Error((res && res.error) || '保存失败');
          state.browser[name] = next;
        } catch (err) {
          setSwitch(btn, !next);
          toast('保存失败：' + (err && err.message ? err.message : err));
        }
      });
    });
  }

  const AIEDIT = {
    api_base: { title: '修改接口地址', label: '接口地址', hint: 'OpenAI 兼容接口，例如 https://api.deepseek.com', secret: false },
    model: { title: '修改模型', label: '模型名称', hint: '填服务商给的模型 id，例如 deepseek-chat。', secret: false },
    api_key: { title: '填写 API Key', label: 'API Key', hint: '只保存在本机，界面上只显示尾号。', secret: true },
  };

  function bindAiEdits() {
    $$('[data-aiedit]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        if (!api || !api.set_ai_option) return;
        const name = btn.dataset.aiedit;
        const conf = AIEDIT[name] || { title: '修改', label: '值', hint: '', secret: false };
        let cur = '';
        if (name !== 'api_key') {
          if (name === 'api_base') cur = state.aiInfo.api_base || '';
          else if (name === 'model') cur = state.aiInfo.model || '';
        }
        const ok = await openEditModal({
          title: conf.title, label: conf.label, value: cur, hint: conf.hint, secret: conf.secret,
          onSave: (value) => api.set_ai_option(name, value),
        });
        if (ok) refreshSettings();
      });
    });
  }

  function bindBasicActions() {
    const keyBtn = $('#btnKeyEdit');
    if (keyBtn) {
      keyBtn.addEventListener('click', async () => {
        if (!api || !api.save_key) return;
        const info = state.keyInfo || {};
        const hint = (info.activated ? '已激活' : '未激活') + ' · 今日 ' + (Number(info.used_times) || 0) + '/20';
        const ok = await openEditModal({
          title: '修改授权密钥', label: '授权密钥', value: info.key || '', hint,
          secret: true, onSave: (value) => api.save_key(value),
        });
        if (ok) refreshSettings();
      });
    }

    const logBtn = $('#btnOpenLog');
    if (logBtn) {
      logBtn.addEventListener('click', async () => {
        if (!api || !api.open_error_log) return;
        try {
          const res = await api.open_error_log();
          if (!res || !res.ok) toast((res && res.error) || '打开日志失败');
        } catch (err) {
          toast('打开日志失败：' + (err && err.message ? err.message : err));
        }
      });
    }

    const dirBtn = $('#btnOpenDir');
    if (dirBtn) {
      dirBtn.addEventListener('click', async () => {
        if (!api || !api.open_download_folder) return;
        try {
          const res = await api.open_download_folder();
          if (!res || !res.ok) toast((res && res.error) || '打开目录失败');
        } catch (err) {
          toast('打开目录失败：' + (err && err.message ? err.message : err));
        }
      });
    }
  }

  function bindClearActions() {
    const clearDirs = $('#btnClearDirs');
    if (clearDirs) {
      clearDirs.addEventListener('click', async () => {
        if (!api || !api.scan_save_files) return;
        try {
          const scan = await api.scan_save_files();
          if (!scan || !scan.ok) { toast((scan && scan.error) || '扫描失败'); return; }
          if (!scan.total) { toast('这些目录里没有可清理的文件'); return; }
          const detail = (scan.items || []).filter((i) => i.count > 0)
            .map((i) => i.name + ' ' + i.count + ' 个').join('，');
          const go = await askConfirm('清空保存目录',
            '共 ' + scan.total + ' 个文件（' + detail + '）会被移到回收站，可以再从回收站还原。',
            '移到回收站', true);
          if (!go) return;
          const res = await api.clear_save_folders();
          toast(res && res.ok ? (res.message || '已清空') : ((res && res.error) || '清空失败'));
          refreshSettings();
        } catch (err) {
          toast('清空失败：' + (err && err.message ? err.message : err));
        }
      });
    }

    const clearUser = $('#btnClearUserData');
    if (clearUser) {
      clearUser.addEventListener('click', async () => {
        if (!api || !api.clear_user_folder) return;
        const go = await askConfirm('清空用户文件夹',
          '浏览器登录态会一起清掉，下次要重新登录。整个目录会移到回收站。',
          '移到回收站', true);
        if (!go) return;
        try {
          const res = await api.clear_user_folder();
          toast(res && res.ok ? (res.message || '已清空') : ((res && res.error) || '清空失败'));
          refreshSettings();
        } catch (err) {
          toast('清空失败：' + (err && err.message ? err.message : err));
        }
      });
    }
  }

  function bindAboutActions() {
    const upd = $('#btnCheckUpdate');
    if (upd) {
      upd.addEventListener('click', async () => {
        if (!api || !api.check_update) return;
        toast('正在检查更新…');
        try {
          const res = await api.check_update();
          if (!res || !res.ok) { toast('检查失败：' + ((res && res.error) || '网络不可用')); return; }
          if (res.no_release) {
            await alertBox('暂无发布版本', 'GitHub 仓库还没有发布安装包，等打包发布后再来检查。', '知道了');
            return;
          }
          if (!res.has_update) {
            await alertBox('已是最新版本', '当前版本 v' + res.local + '，已经是最新。', '知道了');
            return;
          }
          const parts = ['当前 v' + res.local + ' → 新版 v' + res.version];
          if (res.date) parts.push('发布日期：' + res.date);
          if (res.note) parts.push('', res.note);
          const go = await askConfirm('发现新版本', parts.join('\n'), '前往下载');
          const target = res.url || res.page_url;
          if (go && target && api.open_update_url) await api.open_update_url(target);
        } catch (err) {
          toast('检查失败：' + (err && err.message ? err.message : err));
        }
      });
    }

    const openGithub = async () => {
      const url = 'https://github.com/lsdladsk/Multi-Downloader-desktop';
      try {
        if (desktop && desktop.openExternal) {
          const res = await desktop.openExternal(url);
          if (res && res.ok) return;
          toast('打开失败：' + ((res && res.error) || '未知错误'));
          return;
        }
        if (api && api.open_update_url) {
          const res = await api.open_update_url(url);
          if (!res || !res.ok) toast('打开失败：' + ((res && res.error) || '未知错误'));
          return;
        }
        window.open(url, '_blank');
      } catch (err) {
        toast('打开失败：' + (err && err.message ? err.message : err));
      }
    };
    ['#btnOpenGithub', '#verLink'].forEach((sel) => {
      const node = $(sel);
      if (node) node.addEventListener('click', openGithub);
    });

    const quitBtn = $('#btnQuitApp');
    if (quitBtn) {
      quitBtn.addEventListener('click', async () => {
        const go = await askConfirm('退出程序', '会完全退出应用并结束后台任务。', '退出', true);
        if (!go) return;
        if (desktop && desktop.quit) { desktop.quit(); return; }
        if (api && api.quit_app) await api.quit_app();
        toast('演示模式：接入桌面后端后可直接退出');
      });
    }

    const resetBtn = $('#btnResetDefaults');
    if (resetBtn) {
      resetBtn.addEventListener('click', async () => {
        if (!api || !api.reset_settings) return;
        const go = await askConfirm('恢复默认',
          '保存路径、浏览器设置与全部开关会回到默认值。', '恢复', true);
        if (!go) return;
        try {
          const res = await api.reset_settings();
          if (res && res.ok) { toast('已恢复默认'); refreshSettings(); }
          else toast((res && res.error) || '恢复失败');
        } catch (err) {
          toast('恢复失败：' + (err && err.message ? err.message : err));
        }
      });
    }
  }

  /* ================= 采集前准备：启动浏览器 / 获取 cookies ================= */
  async function choosePlatform(item, action, ctrl) {
    if (action === 'cookies' && item.ready) {
      const go = await askConfirm('替换已有 cookies',
        item.name + ' 之前存过 cookies，重新获取会覆盖原来的，继续吗？', '重新获取');
      if (!go) return;
    }
    if (ctrl) ctrl.close();
    const isLaunch = action === 'launch';
    toast(isLaunch ? '正在打开 ' + item.name + ' 浏览器…' : '正在获取 ' + item.name + ' cookies…');
    try {
      const res = isLaunch ? await api.launch_browser(item.code) : await api.fetch_cookies(item.code);
      if (!res || !res.ok) toast((res && res.error) || '操作失败');
    } catch (err) {
      toast('操作失败：' + (err && err.message ? err.message : err));
    }
  }

  function openPlatformPicker(action) {
    const isLaunch = action === 'launch';
    pushLayer({
      title: isLaunch ? '启动浏览器' : '获取 cookies',
      buildBody: (body, ctrl) => {
        const grid = el('div', { class: 'platgrid' });
        const hint = el('p', { class: 'mhint' });
        body.appendChild(grid);
        body.appendChild(hint);
        (async () => {
          if (!api || !api.get_cookies_status) { hint.textContent = '接口不可用'; return; }
          try {
            const res = await api.get_cookies_status();
            if (!res || !res.ok) { hint.textContent = (res && res.error) || '读取平台失败'; return; }
            if (res.busy) hint.textContent = '浏览器正在运行，等这次结束再试';
            (res.items || []).forEach((item) => {
              const btn = el('button', { class: 'platbtn', type: 'button' });
              btn.appendChild(el('span', { class: 'dot ' + (item.css || 'all') }));
              btn.appendChild(el('span', { text: item.name + (!isLaunch && item.ready ? ' · 已存' : '') }));
              btn.addEventListener('click', () => choosePlatform(item, action, ctrl));
              grid.appendChild(btn);
            });
          } catch (err) {
            hint.textContent = '读取平台失败：' + (err && err.message ? err.message : err);
          }
        })();
      },
    });
  }

  /* ================= AI 助手面板 ================= */
  const aiPanel = $('#aiPanel');
  const aiLog = $('#aiLog');
  const aiQuestion = $('#aiQuestion');
  const aiSend = $('#aiSend');
  const aiModelBadge = $('#aiModelBadge');
  const aiFab = $('#aiFab');
  let aiHistory = [];
  let aiBusy = false;

  function aiResize() {
    if (!aiQuestion) return;
    aiQuestion.style.height = 'auto';
    aiQuestion.style.height = Math.min(aiQuestion.scrollHeight, 110) + 'px';
  }

  function aiAppend(role, text, thinking) {
    if (role === 'thinking') role = 'ai';
    const div = el('div', { class: 'ai-msg ' + role });
    if (thinking) {
      div.classList.add('thinking');
      for (let i = 0; i < 3; i += 1) div.appendChild(el('i'));
    } else {
      div.textContent = text || '';
    }
    aiLog.appendChild(div);
    aiLog.scrollTop = aiLog.scrollHeight;
    return div;
  }

  async function aiCheck() {
    if (!api || !api.ai_status) return;
    try {
      const st = await api.ai_status();
      if (st && st.ok && aiModelBadge) aiModelBadge.textContent = st.configured ? st.model : '未连接';
    } catch (err) { /* 忽略 */ }
  }

  function aiSnapshot() {
    const tasks = [];
    const targets = [];
    let running = 0;
    let done = 0;
    let failed = 0;
    state.tasks.forEach((t, idx) => {
      let status = '排队中';
      if (t.stage === 'parsing') status = '解析中';
      else if (t.stage === 'downloading') status = '下载中';
      else if (t.stage === 'success') status = '已完成';
      else if (t.stage === 'failed') status = '失败';
      if (status === '失败') failed += 1;
      else if (status === '已完成') done += 1;
      else running += 1;
      const kind = TYPES.find((x) => x.no === t.typeNo);
      tasks.push({
        n: idx + 1,
        platform: t.platformName,
        type: kind ? kind.name : t.typeNo,
        title: t.title,
        url: t.url,
        status,
        progress: typeof t.progress === 'number' ? t.progress + '%' : '',
      });
      targets.push({ no: idx + 1, title: t.title, folder: t.folder, file: '' });
    });
    return {
      context: { total: tasks.length, running, done, failed, tasks },
      targets,
    };
  }

  function aiRunConfirm(info, depth) {
    return new Promise((resolve) => {
      const box = el('div', { class: 'ai-msg ai' });
      box.appendChild(el('div', { text: (info && info.summary) || '要执行一个操作' }));
      const bar = el('div', { style: 'display:flex;gap:6px;margin-top:8px' });
      const yes = el('button', { class: 'b primary sm', type: 'button', text: '确认执行' });
      const no = el('button', { class: 'b soft sm', type: 'button', text: '取消' });
      bar.appendChild(yes);
      bar.appendChild(no);
      box.appendChild(bar);
      aiLog.appendChild(box);
      aiLog.scrollTop = aiLog.scrollHeight;
      const finish = async (approve) => {
        yes.disabled = true;
        no.disabled = true;
        try {
          const res = await api.ai_confirm(approve);
          if (res && res.ok && res.answer) aiAppend('ai', res.answer);
          if (res && res.need_confirm && depth < 6) {
            await aiRunConfirm(res.need_confirm, depth + 1);
          }
        } catch (err) {
          aiAppend('err', '执行失败：' + (err && err.message ? err.message : err));
        }
        resolve(true);
      };
      yes.addEventListener('click', () => finish(true));
      no.addEventListener('click', () => finish(false));
    });
  }

  async function aiAsk() {
    if (aiBusy || !aiQuestion) return;
    const text = aiQuestion.value.trim();
    if (!text) return;
    if (!api || !api.ask_ai) { toast('AI 助手不可用'); return; }
    aiBusy = true;
    aiSend.disabled = true;
    aiQuestion.value = '';
    aiResize();
    aiAppend('me', text);
    const waiting = aiAppend('ai', '', true);
    try {
      const snap = aiSnapshot();
      const res = await api.ask_ai(text, aiHistory, snap.context, snap.targets);
      waiting.remove();
      if (!res || !res.ok) {
        aiAppend('err', (res && res.error) || '请求失败');
        return;
      }
      if (res.answer) aiAppend('ai', res.answer);
      if (res.need_confirm) await aiRunConfirm(res.need_confirm, 0);
      aiHistory.push({ role: 'user', content: text });
      aiHistory.push({ role: 'assistant', content: res.answer || '' });
      if (aiHistory.length > 20) aiHistory = aiHistory.slice(-20);
    } catch (err) {
      waiting.remove();
      aiAppend('err', '请求失败：' + (err && err.message ? err.message : err));
    } finally {
      aiBusy = false;
      aiSend.disabled = false;
      aiQuestion.focus();
    }
  }

  function bindAiPanel() {
    if (!aiFab || !aiPanel) return;
    const setOpen = (open) => {
      aiPanel.hidden = !open;
      aiFab.classList.toggle('on', open);
      if (open) {
        aiCheck();
        if (!aiLog.childElementCount) aiAppend('ai', '你好，我可以帮你查看任务进度、失败原因和下载记录。');
        setTimeout(() => aiQuestion.focus(), 30);
      }
    };
    aiFab.addEventListener('click', () => setOpen(aiPanel.hidden));
    const closeBtn = $('#aiClose');
    if (closeBtn) closeBtn.addEventListener('click', () => setOpen(false));
    if (aiQuestion) {
      aiQuestion.addEventListener('input', () => {
        aiResize();
        aiSend.disabled = !aiQuestion.value.trim();
      });
      aiQuestion.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
          e.preventDefault();
          aiAsk();
        }
      });
    }
    if (aiSend) aiSend.addEventListener('click', aiAsk);
    aiResize();
  }

  /* ================= 直播间弹幕浮层 ================= */
  const barragePanel = $('#barragePanel');
  const barrageBody = $('#barrageBody');
  const barrageNum = $('#barrageNum');
  const barragePause = $('#barragePause');
  const BARRAGE_MAX = 300;
  const BARRAGE_STICK = 28;
  let barrageTaskId = null;
  let barragePaused = false;
  let barrageTotal = 0;

  function barrageLineEl(text) {
    const line = el('div', { class: 'barrage-line' });
    const hit = /^【(.+?)】([\s\S]*)$/.exec(text);
    if (!hit) {
      line.textContent = text;
      return line;
    }
    const tag = el('span', { class: 'barrage-tag' + (/礼物|点赞|统计/.test(hit[1]) ? ' hot' : ''), text: '【' + hit[1] + '】' });
    line.appendChild(tag);
    line.appendChild(document.createTextNode(hit[2]));
    return line;
  }

  function appendBarrage(lines, taskId) {
    if (!Array.isArray(lines) || !lines.length || !barrageBody) return;
    if (taskId) {
      if (barrageTaskId && taskId !== barrageTaskId) {
        barrageBody.textContent = '';
        barrageTotal = 0;
      }
      barrageTaskId = taskId;
    }
    barragePanel.hidden = false;
    if (barragePaused) return;
    const stick = barrageBody.scrollTop + barrageBody.clientHeight >= barrageBody.scrollHeight - BARRAGE_STICK;
    const frag = document.createDocumentFragment();
    lines.forEach((t) => frag.appendChild(barrageLineEl(String(t))));
    barrageBody.appendChild(frag);
    while (barrageBody.childElementCount > BARRAGE_MAX) barrageBody.removeChild(barrageBody.firstElementChild);
    if (stick) barrageBody.scrollTop = barrageBody.scrollHeight;
    barrageTotal += lines.length;
    if (barrageNum) barrageNum.textContent = barrageTotal > 999 ? '999+' : String(barrageTotal);
  }

  function resetBarrage() {
    if (barrageBody) barrageBody.textContent = '';
    barrageTotal = 0;
    barrageTaskId = null;
    barragePaused = false;
    if (barrageNum) barrageNum.textContent = '0';
    if (barragePause) {
      barragePause.classList.remove('on');
      barragePause.textContent = '暂停';
      barragePause.title = '暂停接收，已收到的保留';
    }
    if (barragePanel) barragePanel.hidden = true;
  }

  function bindBarragePanel() {
    if (!barragePanel) return;
    if (barragePause) {
      barragePause.addEventListener('click', () => {
        barragePaused = !barragePaused;
        barragePause.classList.toggle('on', barragePaused);
        barragePause.textContent = barragePaused ? '继续' : '暂停';
        barragePause.title = barragePaused ? '恢复接收新弹幕' : '暂停接收，已收到的保留';
      });
    }
    const clearBtn = $('#barrageClear');
    if (clearBtn) {
      clearBtn.addEventListener('click', () => {
        barrageBody.textContent = '';
        barrageTotal = 0;
        barrageNum.textContent = '0';
      });
    }
    const stopBtn = $('#barrageStop');
    if (stopBtn) {
      stopBtn.addEventListener('click', async () => {
        if (!api || !api.stop_barrage) return;
        try {
          const res = await api.stop_barrage();
          if (res && res.ok) toast('已断开直播间连接');
          else toast((res && res.error) || '当前没有正在连接的直播间');
        } catch (err) {
          toast('断开失败：' + (err && err.message ? err.message : err));
        }
      });
    }
    const closeBtn = $('#barrageClose');
    if (closeBtn) closeBtn.addEventListener('click', resetBarrage);
  }

  /* ================= 窗口外壳与状态 ================= */
  function bindWindowControls() {
    if (!desktop || !desktop.isElectron) return;
    const wctrl = $('#wctrl');
    if (wctrl) wctrl.hidden = false;
    const minBtn = $('#winMin');
    if (minBtn) minBtn.addEventListener('click', () => desktop.minimize && desktop.minimize());
    const maxBtn = $('#winMax');
    const applyMax = (on) => {
      if (!maxBtn) return;
      maxBtn.classList.toggle('on', !!on);
      maxBtn.title = on ? '还原' : '最大化';
      maxBtn.setAttribute('aria-label', on ? '还原' : '最大化');
    };
    if (maxBtn) {
      maxBtn.addEventListener('click', async () => {
        if (!desktop.toggleMaximize) return;
        try { applyMax(await desktop.toggleMaximize()); } catch (err) { /* 忽略 */ }
      });
    }
    if (desktop.onMaximizedChange) desktop.onMaximizedChange(applyMax);
    const closeBtn = $('#winClose');
    if (closeBtn) closeBtn.addEventListener('click', () => desktop.close && desktop.close());
  }

  function bindNav() {
    $$('.rnav').forEach((btn) => btn.addEventListener('click', () => goPage(btn.dataset.page)));
    const launch = $('#btnLaunchBrowser');
    if (launch) launch.addEventListener('click', () => openPlatformPicker('launch'));
    const cookies = $('#btnGetCookies');
    if (cookies) cookies.addEventListener('click', () => openPlatformPicker('cookies'));
    const dl = $('#btnDownload');
    if (dl) dl.addEventListener('click', () => {
      if (state.batchRunning) stopVideoDownload();
      else startVideoDownload();
    });
    const clearHis = $('#btnClearHistory');
    if (clearHis) clearHis.addEventListener('click', clearHistory);
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') closeMenus(); });
  }

  function init() {
    const verNode = $('#verText');
    if (verNode) verNode.textContent = APP_VERSION;
    const aboutVer = $('#aboutVer');
    if (aboutVer) aboutVer.textContent = 'v' + APP_VERSION;
    bindWindowControls();
    buildTypeMenu();
    selectType(TYPES[0]);
    bindTypeMenu();
    bindInputArea();
    bindViewSwitch($('#actViewSwitch'), $('#taskList'), 'viewAct');
    bindViewSwitch($('#hisViewSwitch'), $('#hisList'), 'viewHis');
    bindNav();
    bindSettingsTabs();
    bindSwitches();
    bindSpeedControl();
    bindSegControls();
    bindPathEdits();
    bindBrowserEdits();
    bindBrowserFlags();
    bindAiEdits();
    bindBasicActions();
    bindClearActions();
    bindAboutActions();
    bindAiPanel();
    bindBarragePanel();
    updateLinks();
    renderChips($('#actChips'), countByPlatform(state.tasks), state.filterAct, setActFilter);
    renderChips($('#hisChips'), countByPlatform(state.history), state.filterHis, setHisFilter);
    applyUiSettings();
    applyThumbSize();
    startQuotes();
    startPolling();
    renderDownloadButton();
    syncBatchState();
    goPage('act');
    refreshSettings();
  }

  init();
})();
