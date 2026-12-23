/* 演示模式后端：在浏览器 / Electron 里本地模拟旧版接口，接入真实 Python 后端后整体替换。
   接口命名尽量与旧 web_server.py / app.js 的 createWebApi 保持一致。 */
(function () {
  'use strict';

  const STORE_KEY = 'md.mock.v1';
  const VERSION = '1.4.1';

  const PLATFORMS = {
    DY: { code: 'DY', name: '抖音', cls: 'dy', pathKey: 'dy' },
    XHS: { code: 'XHS', name: '小红书', cls: 'xhs', pathKey: 'xhs' },
    BILIBILI: { code: 'BILIBILI', name: '哔哩哔哩', cls: 'bili', pathKey: 'bilibili' },
    XINPIANCHANG: { code: 'XINPIANCHANG', name: '新片场', cls: 'xpc', pathKey: 'xinpianchang' },
    KS: { code: 'KS', name: '快手', cls: 'ks', pathKey: 'ks' },
    AGW: { code: 'AGW', name: '爱给网', cls: 'agw', pathKey: 'agw' },
  };

  const DEFAULT_PATHS = {
    dy: 'D:\\下载\\抖音',
    xhs: 'D:\\下载\\小红书',
    bilibili: 'D:\\下载\\哔哩哔哩',
    xinpianchang: 'D:\\下载\\新片场',
    ks: 'D:\\下载\\快手',
    agw: 'D:\\下载\\爱给网',
  };

  const DEFAULT_BROWSER = {
    launch_path: 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
    user_folder: 'C:\\Users\\Public\\MultiDownloader\\browser-profile',
    port: 9222,
    head: true,
    close_browser: true,
    mute: true,
  };

  const DEFAULT_AI = {
    api_base: 'https://api.deepseek.com',
    model: 'deepseek-chat',
    api_key: 'sk-demo-0000000000006f9a',
  };

  const DEFAULT_SETTINGS = {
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

  const DEFAULT_LICENSE = { key: 'MD-DEMO-2026-9F2A', activated: true, used_times: 7 };

  const SEED_HISTORY = [
    {
      id: 1003,
      folder: 'D:\\下载\\哔哩哔哩\\2026-12-19',
      title: '雪后清晨的一镜到底 · 1920×1080.mp4',
      typeNo: '01', typeName: '采集视频',
      platform: 'BILIBILI', platformName: '哔哩哔哩', platformClass: 'bili',
      resolution: '1920×1080', size: 44879872, sizeText: '42.8 MB',
      time: '2026-12-19 20:15', author: '演示作者', state: '成功',
    },
    {
      id: 1002,
      folder: 'D:\\下载\\快手\\2026-12-19',
      title: '老家的年味 · 蒸花馍全过程（12 张）.zip',
      typeNo: '02', typeName: '采集图片',
      platform: 'KS', platformName: '快手', platformClass: 'ks',
      resolution: '1080×1920', size: 19084000, sizeText: '18.2 MB',
      time: '2026-12-19 19:03', author: '演示作者', state: '成功',
    },
    {
      id: 1001,
      folder: 'D:\\下载\\抖音\\2026-12-19',
      title: '城市夜景延时摄影 · 3840×2160.mp4',
      typeNo: '01', typeName: '采集视频',
      platform: 'DY', platformName: '抖音', platformClass: 'dy',
      resolution: '3840×2160', size: 90596966, sizeText: '86.4 MB',
      time: '2026-12-19 18:42', author: '演示作者', state: '成功',
    },
  ];

  const QUOTES = [
    '慢慢来，比较快。',
    '把喜欢的东西，好好收进文件夹。',
    '今天也存下一点心动。',
    '认真下载，好好生活。',
    '好东西值得等，也值得留下来。',
  ];

  const TITLES = {
    DY: ['城市夜景延时摄影', '街头美食探店记录', '周末骑行 vlog'],
    XHS: ['冬日穿搭合集', '周末早午餐记录', '手冲咖啡的日常'],
    BILIBILI: ['一镜到底 · 雪后清晨', '十分钟学会剪辑节奏', '书架整理全过程'],
    XINPIANCHANG: ['短片 · 城市之光', '广告片 · 夏日汽水'],
    KS: ['老家的年味记录', '田间劳作的一天', '手工木作全过程'],
    AGW: ['雨声环境音效', '轻快节奏配乐', '转场音效合集'],
  };

  const BARRAGE_POOL = [
    ['【聊天 msg】晚风：这首背景乐叫什么？', '【点赞】阿愿 为主播点赞了'],
    ['【礼物】橘子汽水 送出 小心心', '【聊天 msg】南嘉：主播晚上好！'],
    ['【统计】直播间当前 128 人在线', '【聊天 msg】小琦：这个镜头好稳'],
    ['【礼物】龙瓷 送出 小星星', '【点赞】酸鱼 为主播点赞了'],
    ['【聊天 msg】oi7：求同款滤镜', '【统计】本场点赞 1.2 万'],
  ];

  const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const pad2 = (n) => String(n).padStart(2, '0');

  function freshState() {
    return {
      paths: { ...DEFAULT_PATHS },
      browser: { ...DEFAULT_BROWSER },
      ai: { ...DEFAULT_AI },
      settings: { ...DEFAULT_SETTINGS },
      license: { ...DEFAULT_LICENSE },
      history: SEED_HISTORY.map((item) => ({ ...item })),
      nextHisId: 3000,
      nextTaskId: 1,
    };
  }

  function loadState() {
    const base = freshState();
    try {
      const raw = localStorage.getItem(STORE_KEY);
      if (!raw) return base;
      const saved = JSON.parse(raw);
      return {
        ...base,
        ...saved,
        paths: { ...base.paths, ...(saved.paths || {}) },
        browser: { ...base.browser, ...(saved.browser || {}) },
        ai: { ...base.ai, ...(saved.ai || {}) },
        settings: { ...base.settings, ...(saved.settings || {}) },
        license: { ...base.license, ...(saved.license || {}) },
        history: Array.isArray(saved.history) ? saved.history : base.history,
      };
    } catch (err) {
      return base;
    }
  }

  function detectPlatform(url) {
    const u = String(url || '').toLowerCase();
    if (/douyin|iesdouyin/.test(u)) return 'DY';
    if (/xiaohongshu|xhslink/.test(u)) return 'XHS';
    if (/bilibili|b23\.tv|bili2233/.test(u)) return 'BILIBILI';
    if (/xinpianchang/.test(u)) return 'XINPIANCHANG';
    if (/kuaishou|gifshow|chenzhongtech/.test(u)) return 'KS';
    if (/aigei/.test(u)) return 'AGW';
    return 'DY';
  }

  function parseLines(text) {
    const seen = new Set();
    const out = [];
    String(text || '').split(/\r?\n/).forEach((line) => {
      const value = line.trim();
      if (!value || seen.has(value)) return;
      seen.add(value);
      out.push(value);
    });
    return out;
  }

  function dateStr(d) {
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }

  function timeStr(d) {
    return dateStr(d) + ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes());
  }

  function clockStr(d) {
    return pad2(d.getHours()) + ':' + pad2(d.getMinutes());
  }

  function sizeMbFor(n) {
    return (18 + ((n * 37) % 70) + ((n * 13) % 10) / 10).toFixed(1);
  }

  function createMockApi() {
    const state = loadState();
    const events = [];
    const queue = [];
    let processing = null;
    let currentTask = null;
    let successCount = 0;
    let failedCount = 0;
    let batchActive = false;
    let barrageTimer = null;
    let barrageTaskId = null;
    let parseTimer = null;
    let currentTimer = null;

    function save() {
      try { localStorage.setItem(STORE_KEY, JSON.stringify(state)); } catch (err) { /* 忽略存储失败 */ }
    }

    function emit(ev) { events.push(ev); }

    function snapshot(task) {
      return {
        type: 'task',
        id: task.id,
        title: task.title,
        folder: task.folder,
        thumb: task.thumb,
        stage: task.stage,
        progress: task.progress,
        text: task.text,
        meta: task.meta,
        error: task.error,
        sizeText: task.sizeText || '',
      };
    }

    function publicTask(task) {
      return {
        id: task.id,
        platform: task.platform,
        platformName: task.platformName,
        platformClass: task.platformClass,
        type: task.typeNo,
        typeNo: task.typeNo,
        url: task.url,
        title: task.title,
        folder: task.folder,
        stage: task.stage,
        progress: task.progress,
        meta: task.meta,
        text: task.text,
      };
    }

    function titleFor(task) {
      if (task.typeNo === '07') return '直播间弹幕 · 实时采集中';
      const pool = TITLES[task.platform] || TITLES.DY;
      const base = pool[(task.seq - 1) % pool.length];
      const suffix = task.typeNo === '12' ? ' · 音频' : (task.typeNo === '02' ? '（图集）' : '');
      return base + suffix + ' #' + task.seq;
    }

    function pushHistory(task, extra) {
      const now = new Date();
      state.history.unshift({
        id: state.nextHisId++,
        folder: task.folder,
        title: extra.title,
        typeNo: task.typeNo,
        typeName: extra.typeName || '采集视频',
        platform: task.platform,
        platformName: task.platformName,
        platformClass: task.platformClass,
        resolution: extra.resolution || (task.typeNo === '02' ? '1080×1920' : '1920×1080'),
        size: extra.size || 0,
        sizeText: extra.sizeText || '',
        time: timeStr(now),
        author: '演示记录',
        state: '成功',
      });
      save();
    }

    function finishBatch() {
      if (!batchActive) return;
      batchActive = false;
      emit({ type: 'batch_done', success: successCount, failed: failedCount, cancelled: 0 });
      successCount = 0;
      failedCount = 0;
    }

    function taskDone() {
      parseTimer = null;
      currentTimer = null;
      processing = null;
      currentTask = null;
      save();
      setTimeout(() => { pump(); }, 420);
    }

    function finishSuccess(task) {
      task.stage = 'success';
      task.progress = 100;
      task.text = '已完成';
      task.sizeText = task.sizeMb + ' MB';
      task.meta = task.sizeMb + ' MB · ' + clockStr(new Date());
      emit(snapshot(task));
      successCount += 1;
      pushHistory(task, {
        title: task.title + '.mp4',
        sizeText: task.sizeText,
        size: Math.round(Number(task.sizeMb) * 1048576),
      });
      taskDone();
    }

    function finishFailed(task) {
      task.stage = 'failed';
      task.text = '源不可用，下载失败';
      task.error = '源不可用，下载失败（演示）';
      task.meta = '下载中断';
      emit(snapshot(task));
      failedCount += 1;
      taskDone();
    }

    function startBarrageTask(task) {
      task.title = '直播间弹幕 · 实时采集中';
      task.stage = 'downloading';
      task.progress = null;
      task.text = '正在采集弹幕…';
      task.meta = '等待弹幕…';
      emit(snapshot(task));
      barrageTaskId = task.id;
      let round = 0;
      if (barrageTimer) clearInterval(barrageTimer);
      barrageTimer = setInterval(() => {
        if (currentTask !== task) return;
        const lines = BARRAGE_POOL[round % BARRAGE_POOL.length];
        round += 1;
        emit({ type: 'barrage', id: task.id, lines: lines.slice() });
      }, 650);
    }

    function pump() {
      if (processing) return;
      const task = queue.shift();
      if (!task) {
        finishBatch();
        return;
      }
      processing = task;
      currentTask = task;

      if (task.typeNo === '07') {
        startBarrageTask(task);
        return;
      }

      task.stage = 'parsing';
      task.text = '正在解析…';
      task.meta = '正在读取视频信息';
      task.progress = null;
      emit(snapshot(task));

      parseTimer = setTimeout(() => {
        parseTimer = null;
        if (currentTask !== task) return;
        task.title = titleFor(task);
        task.stage = 'downloading';
        task.progress = 0;
        task.text = '下载中';
        task.meta = '已下载 0.0 / ' + task.sizeMb + ' MB';
        emit(snapshot(task));

        const willFail = /(fail|error|404|失效)/i.test(task.url);
        let progress = 0;
        const timer = setInterval(() => {
          if (currentTask !== task) {
            clearInterval(timer);
            return;
          }
          progress += 9 + Math.floor(Math.random() * 8);
          if (willFail && progress >= 45) {
            clearInterval(timer);
            task.progress = Math.min(progress, 99);
            finishFailed(task);
            return;
          }
          if (progress >= 100) {
            clearInterval(timer);
            finishSuccess(task);
            return;
          }
          task.progress = progress;
          task.meta = '已下载 ' + (Number(task.sizeMb) * progress / 100).toFixed(1) + ' / ' + task.sizeMb + ' MB';
          emit(snapshot(task));
        }, 330);
        currentTimer = timer;
      }, 1100);
    }

    /* ================= 对前端暴露的接口 ================= */
    const api = {
      async get_backend_status() {
        return { ok: true, status: 'demo', running: batchActive, message: '界面演示模式' };
      },

      async get_app_settings() {
        return { ok: true, settings: { ...state.settings } };
      },

      async set_setting(key, value) {
        if (!(key in DEFAULT_SETTINGS)) return { ok: false, error: '未知设置项：' + key };
        state.settings[key] = value;
        save();
        return { ok: true };
      },

      async get_behavior() {
        return {
          ok: true,
          open_folder: state.settings.completeAction === 'open_folder',
          auto_paste: !!state.settings.autoPaste,
          topmost: !!state.settings.topmost,
        };
      },

      async set_behavior(name, value) {
        if (name === 'open_folder') state.settings.completeAction = value ? 'open_folder' : 'silent';
        else if (name === 'auto_paste') state.settings.autoPaste = !!value;
        else if (name === 'topmost') state.settings.topmost = !!value;
        else return { ok: false, error: '未知行为开关：' + name };
        save();
        return { ok: true };
      },

      async get_config() {
        return {
          ok: true,
          paths: { ...state.paths },
          license: { ...state.license },
        };
      },

      async get_settings() {
        const names = { dy: '抖音', xhs: '小红书', bilibili: '哔哩哔哩', xinpianchang: '新片场', ks: '快手', agw: '爱给网' };
        const saveRows = Object.keys(names).map((key) => ({ key, name: names[key], path: state.paths[key] || '' }));
        return {
          ok: true,
          save: saveRows,
          browser: {
            launch_path: state.browser.launch_path,
            user_folder: state.browser.user_folder,
            port: state.browser.port,
            head: !!state.browser.head,
            close_browser: !!state.browser.close_browser,
            mute: !!state.browser.mute,
          },
        };
      },

      async set_save_path(key, value) {
        const text = String(value || '').trim();
        if (!key || !(key in DEFAULT_PATHS)) return { ok: false, error: '未知平台' };
        if (!text) return { ok: false, error: '路径不能为空' };
        if (!/^[A-Za-z]:\\/.test(text) && !/^\\\\/.test(text)) {
          return { ok: false, error: '请输入完整路径，例如 D:\\下载\\抖音' };
        }
        if (/[<>"|?*]/.test(text.replace(/^\\\\/, ''))) return { ok: false, error: '路径中包含非法字符' };
        state.paths[key] = text;
        save();
        return { ok: true };
      },

      async set_browser_option(name, value) {
        const text = String(value || '').trim();
        if (name === 'launch_path') {
          if (!text) return { ok: false, error: '启动路径不能为空' };
          if (!/^[A-Za-z]:\\/.test(text)) return { ok: false, error: '请输入浏览器 exe 的完整路径' };
          state.browser.launch_path = text;
        } else if (name === 'user_folder') {
          if (!text) return { ok: false, error: '用户文件夹不能为空' };
          if (!/^[A-Za-z]:\\/.test(text) && !/^\\\\/.test(text)) return { ok: false, error: '请输入完整路径' };
          state.browser.user_folder = text;
        } else if (name === 'port') {
          const port = Number(text);
          if (!/^\d+$/.test(text) || port < 1 || port > 65535) return { ok: false, error: '端口需为 1-65535 的整数' };
          state.browser.port = port;
        } else {
          return { ok: false, error: '未知浏览器选项：' + name };
        }
        save();
        return { ok: true };
      },

      async set_browser_flag(name, value) {
        if (!['head', 'close_browser', 'mute'].includes(name)) return { ok: false, error: '未知浏览器开关：' + name };
        state.browser[name] = !!value;
        save();
        return { ok: true };
      },

      async reset_settings() {
        state.paths = { ...DEFAULT_PATHS };
        state.browser = { ...DEFAULT_BROWSER };
        state.settings = { ...DEFAULT_SETTINGS };
        save();
        return { ok: true };
      },

      async scan_save_files() {
        const counts = { dy: 12, xhs: 5, bilibili: 8, xinpianchang: 3, ks: 0, agw: 0 };
        const names = { dy: '抖音', xhs: '小红书', bilibili: '哔哩哔哩', xinpianchang: '新片场', ks: '快手', agw: '爱给网' };
        const items = Object.keys(names).map((key) => ({ key, name: names[key], count: counts[key] }));
        const total = items.reduce((sum, item) => sum + item.count, 0);
        return { ok: true, total, items };
      },

      async clear_save_folders() {
        return { ok: true, message: '已清空 28 个文件，已移到回收站' };
      },

      async clear_user_folder() {
        return { ok: true, message: '已清空用户文件夹，已移到回收站' };
      },

      async get_cookies_status() {
        const ready = { DY: true, XHS: false, BILIBILI: true, XINPIANCHANG: false, KS: false, AGW: false };
        const items = Object.values(PLATFORMS).map((pf) => ({
          code: pf.code, name: pf.name, css: pf.cls, ready: !!ready[pf.code],
        }));
        return { ok: true, busy: false, items };
      },

      async launch_browser(code) {
        const pf = PLATFORMS[code];
        if (!pf) return { ok: false, error: '未知平台' };
        setTimeout(() => {
          emit({ type: 'browser', state: 'ok', name: pf.name, message: pf.name + ' 浏览器已打开' });
        }, 900);
        return { ok: true };
      },

      async fetch_cookies(code) {
        const pf = PLATFORMS[code];
        if (!pf) return { ok: false, error: '未知平台' };
        setTimeout(() => {
          emit({ type: 'browser', state: 'ok', name: pf.name, message: '已获取 ' + pf.name + ' cookies' });
        }, 900);
        return { ok: true };
      },

      async open_download_folder() {
        return { ok: false, error: '演示模式：接入后端后可打开下载目录' };
      },

      async open_error_log() {
        return { ok: false, error: '演示模式：接入后端后可打开错误日志' };
      },

      async get_error_log() {
        return { ok: true, count: 0, path: '' };
      },

      async set_modal_open() {
        return { ok: true };
      },

      async get_key() {
        return {
          ok: true,
          key: state.license.key,
          activated: !!state.license.activated,
          used_times: Number(state.license.used_times) || 0,
        };
      },

      async save_key(text) {
        const key = String(text || '').trim();
        if (key.length < 6) return { ok: false, error: '密钥长度不足' };
        state.license.key = key;
        state.license.activated = true;
        state.license.used_times = 0;
        save();
        return { ok: true, message: '密钥已保存' };
      },

      async get_history() {
        return { ok: true, db_available: true, items: state.history.map((item) => ({ ...item })) };
      },

      async get_history_media() { return { ok: true }; },

      async get_cover() { return { ok: false, error: '无封面' }; },

      async delete_history(id) {
        const before = state.history.length;
        state.history = state.history.filter((item) => String(item.id) !== String(id));
        save();
        if (state.history.length === before) return { ok: false, error: '记录不存在' };
        return { ok: true };
      },

      async clear_history() {
        const removed = state.history.length;
        state.history = [];
        save();
        return { ok: true, removed };
      },

      async open_folder() {
        return { ok: false, error: '演示模式：接入后端后可打开文件夹' };
      },

      async pick_folder() {
        return { ok: false, canceled: true };
      },

      async pick_file() {
        return { ok: false, canceled: true };
      },

      async poll_events() {
        return { ok: true, events: events.splice(0, events.length) };
      },

      async count_links(text) {
        const urls = (String(text || '').match(/https?:\/\/[^\s]+/g) || []);
        return { ok: true, count: new Set(urls).size };
      },

      async start_video_download(text, typeNo, number) {
        let urls = parseLines(text);
        if (!urls.length) return { ok: false, error: '未识别到链接' };
        if (Number(number) > 0) urls = urls.slice(0, Number(number));
        const now = new Date();
        const day = dateStr(now);
        const tasks = urls.map((url) => {
          const code = detectPlatform(url);
          const pf = PLATFORMS[code];
          const seq = state.nextTaskId++;
          return {
            id: 't-' + seq,
            seq,
            url,
            platform: code,
            platformName: pf.name,
            platformClass: pf.cls,
            typeNo: typeNo || '01',
            title: '',
            folder: state.paths[pf.pathKey] + '\\' + day,
            stage: 'queued',
            progress: null,
            text: '排队中',
            meta: '等待前面的任务完成',
            sizeMb: sizeMbFor(seq),
            thumb: '',
            error: '',
            sizeText: '',
          };
        });
        queue.push(...tasks);
        batchActive = true;
        pump();
        return { ok: true, tasks: tasks.map(publicTask) };
      },

      async stop_download() {
        if (!batchActive) return { ok: true, stopped: false };
        if (parseTimer) { clearTimeout(parseTimer); parseTimer = null; }
        if (currentTimer) { clearInterval(currentTimer); currentTimer = null; }
        if (barrageTimer) { clearInterval(barrageTimer); barrageTimer = null; }
        let cancelled = 0;
        const now = currentTask;
        if (now) {
          now.stage = 'cancelled';
          now.progress = 0;
          now.text = '已终止';
          now.meta = '已手动终止';
          emit(snapshot(now));
          cancelled += 1;
        }
        while (queue.length) {
          const rest = queue.shift();
          rest.stage = 'cancelled';
          rest.text = '已终止';
          rest.meta = '已手动终止';
          emit(snapshot(rest));
          cancelled += 1;
        }
        barrageTaskId = null;
        processing = null;
        currentTask = null;
        batchActive = false;
        emit({ type: 'batch_done', success: successCount, failed: failedCount, cancelled });
        successCount = 0;
        failedCount = 0;
        save();
        return { ok: true, stopped: true };
      },

      async stop_barrage() {
        if (!barrageTaskId || !currentTask || currentTask.id !== barrageTaskId) {
          return { ok: false, error: '当前没有正在连接的直播间' };
        }
        const task = currentTask;
        if (barrageTimer) { clearInterval(barrageTimer); barrageTimer = null; }
        barrageTaskId = null;
        task.stage = 'success';
        task.text = '已断开，弹幕已保存';
        task.meta = '已保存弹幕';
        task.sizeText = '';
        emit(snapshot(task));
        pushHistory(task, {
          title: '直播间弹幕记录（演示）.txt',
          typeName: '采集直播间弹幕',
          resolution: '弹幕记录',
          sizeText: '弹幕记录',
        });
        taskDone();
        return { ok: true };
      },

      async get_quote() {
        const quote = QUOTES[Math.floor(Math.random() * QUOTES.length)];
        return { ok: true, quote };
      },

      /* ---------- AI 助手 ---------- */
      async ai_options() {
        const key = state.ai.api_key || '';
        return {
          ok: true,
          api_base: state.ai.api_base || '',
          model: state.ai.model || '',
          configured: !!key,
          key_hint: key ? key.slice(-4) : '',
        };
      },

      async set_ai_option(name, value) {
        const text = String(value || '').trim();
        if (name === 'api_base') {
          if (!/^https?:\/\//i.test(text)) return { ok: false, error: '接口地址需以 http:// 或 https:// 开头' };
          state.ai.api_base = text;
        } else if (name === 'model') {
          if (!text) return { ok: false, error: '模型名称不能为空' };
          state.ai.model = text;
        } else if (name === 'api_key') {
          if (text.length < 8) return { ok: false, error: 'API Key 看起来不完整' };
          state.ai.api_key = text;
        } else {
          return { ok: false, error: '未知 AI 配置项：' + name };
        }
        save();
        return { ok: true };
      },

      async ai_status() {
        const configured = !!state.ai.api_key;
        return { ok: true, configured, model: state.ai.model || '' };
      },

      async ask_ai(text, history, context) {
        await delay(700);
        const question = String(text || '');
        const total = (context && context.total) || 0;
        const running = (context && context.running) || 0;
        const done = (context && context.done) || 0;
        const failed = (context && context.failed) || 0;
        let answer;
        if (/失败|错误|报错/.test(question)) {
          if (failed > 0) {
            const names = (context.tasks || []).filter((t) => /失败|错误/.test(t.status)).map((t) => '#' + t.n + ' ' + t.title);
            answer = '当前有 ' + failed + ' 个失败任务：\n' + names.join('\n') + '\n可以查看「设置 → 基础 → 错误日志」获取具体原因。';
          } else {
            answer = '当前没有失败的任务。已完成 ' + done + ' 个，进行中 ' + running + ' 个，排队 ' + Math.max(0, total - running - done - failed) + ' 个。';
          }
        } else if (/任务|进度|队列|下载中/.test(question)) {
          if (!total) answer = '任务队列现在是空的。粘贴分享链接后点「一键下载」就可以开始。';
          else {
            const lines = (context.tasks || []).map((t) => '#' + t.n + ' ' + t.platform + ' · ' + (t.title || '等待解析…') + ' · ' + (t.status || '排队中'));
            answer = '当前共 ' + total + ' 个任务：进行中 ' + running + ' 个，已完成 ' + done + ' 个，失败 ' + failed + ' 个。\n' + lines.join('\n');
          }
        } else if (/整理|移动|重命名|删除|改名/.test(question)) {
          answer = '演示模式：移动、重命名、删除文件需要接入后端后执行。接入后这里会先给出改动摘要，等你确认再动手。';
        } else {
          answer = '演示模式：已收到「' + question.slice(0, 60) + '」。接入真实模型后，我会结合当前 ' + total + ' 个任务的状态来回答。';
        }
        return { ok: true, answer };
      },

      async ai_confirm(approve) {
        return { ok: true, answer: approve ? '（演示）已确认执行。' : '已取消。' };
      },

      async check_update() {
        await delay(500);
        return { ok: true, has_update: false, local: VERSION, version: VERSION };
      },

      async open_update_url() {
        return { ok: true };
      },

      async quit_app() {
        return { ok: true };
      },
    };

    return api;
  }

  window.createMockApi = createMockApi;
  window.MOCK_VERSION = VERSION;
})();






