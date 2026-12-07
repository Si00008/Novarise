/* 冉星导出报告 —— 一份 HTML，两版制（台账 R64 / R65 / R86 / R88 / R96）
 *
 * 为什么单独一个文件：原来的导出散在 app.js（导出数据 JSON）与 archive.js
 * （导出档案 HTML/JSON）两处，按钮五颗、格式三套。R64 收敛成「导出报告」一颗
 * 按钮 + 一份 .html，导入也从同一份文件取数，逻辑集中在这里，app.js 只留入口。
 *
 * 三条不许破的线：
 *   1. 任何版本都只出一份 .html；差别只在「收了哪几类」，版式完全一样。
 *   2. 凭证（Token / API Key / 后端地址 / 账号标识）与 AI 对话永不进报告。
 *   3. 报告里所有数字都是现算的，不抄页面上的旧值——这是「二次处理」的意思。
 *
 * 【2026.12.06 重做（R96）】版式照 archive.html 的视图矩阵走：
 *   - 正文顺序跟桌面导航：待办 → 心情 → 每日一句 → 习惯打卡 → 坚持历程 → 临时便签
 *   - 待办/心情/打卡不再罗列原文，只留「视图」（条 + 环 / 热力日历 / 链条）
 *   - 游戏 rating 不进正文，右上角进独立页，一个游戏一页，页页同一套六卡模板
 *   - 设置整块不进报告（页脚三行已经写明导出端与版本）
 *   - 临时便签是整幅板块：不进两列，跟着页面拉宽，能看出「哪天写了 / 改了 / 没写 / 多久没动」
 */
(function (global) {
  'use strict';

  var RPT_SCHEMA = 'novarise.report';
  var RPT_VERSION = '1.1';
  var DATA_ID = 'nv-report-data';
  var LIFE_KEY = 'Novarise_data';
  var ARC_KEY = 'novarise_archive_v1';
  var WD_CN = ['一', '二', '三', '四', '五', '六', '日'];
  var WEEKS = 6;                       // 心情热力 / 打卡链条统一看最近 6 周（42 天，够覆盖一个月又不会拉长）
  var APP_V = '2.8.9';

  /* 可勾选的类。默认全开 = 与搬运版同内容，只是路径不同。 */
  var CATS = [
    { id: 'todo', label: '待办', desc: '全部待办，含已完成（最多 300 条）' },
    { id: 'checkin', label: '习惯打卡', desc: '打卡项与最近 6 周打卡链条' },
    { id: 'mood', label: '心情与备注', desc: '最近 6 周，含每天备注原文' },
    { id: 'note', label: '临时便签', desc: '最近 30 天原文与改动状态' },
    { id: 'quote', label: '每日一句', desc: '当前这句与收藏夹' },
    { id: 'games', label: '游戏数据', desc: '所有游戏的最新一份，含 rating 与战绩' }
  ];

  /* 待办类型配色，与档案页同一套 */
  var TYPE_COLORS = {
    '项目': '#66CCFF', '其他': '#B7C3D6', '工作': '#FFB347',
    '学习': '#6BCB77', '生活': '#C9A7E8', '效率': '#F08A8A'
  };
  /* 心情：效价 → 底色；emoji → 效价 / 唤醒（老数据只有表情，没有 word） */
  var V_COLOR = { '好': '#a8d5ba', '中': '#cfd9e6', '差': '#f2a0a0' };
  var V_NUM = { '好': 1, '中': 0, '差': -1 };
  var EMO_V = {
    '🤩': '好', '🥳': '好', '😄': '好', '🙂': '好', '😌': '好',
    '😐': '中', '😴': '中', '✍️': '中',
    '😤': '差', '😡': '差', '😔': '差', '😪': '差', '😢': '差'
  };
  var EMO_A = {
    '🤩': '高', '🥳': '高', '😄': '中', '🙂': '低', '😌': '低',
    '😐': '中', '😴': '低', '✍️': '中',
    '😤': '高', '😡': '高', '😔': '中', '😪': '低', '😢': '低'
  };
  var EMO_W = {
    '🤩': '兴奋', '🥳': '狂喜', '😄': '开心', '🙂': '平静', '😌': '安宁',
    '😐': '平淡', '😴': '困倦', '✍️': '自定义',
    '😤': '烦躁', '😡': '愤怒', '😔': '失落', '😪': '疲惫', '😢': '难过'
  };

  /* ---------------- 小工具 ---------------- */

  function pad(n) { return n < 10 ? '0' + n : '' + n; }

  function todayStr() {
    var d = new Date();
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  }

  function nowStr() {
    var d = new Date();
    return todayStr() + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
  }

  function isoAdd(iso, n) {
    var p = String(iso).split('-');
    var d = new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
    d.setDate(d.getDate() + n);
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  }

  function weekStartOf(iso) {                 // 回到那一周的周一
    var p = String(iso).split('-');
    var d = new Date(Number(p[0]), Number(p[1]) - 1, Number(p[2]));
    var wd = (d.getDay() + 6) % 7;
    return isoAdd(iso, -wd);
  }

  function mdOf(iso) {
    var p = String(iso || '').split('-');
    return p.length >= 3 ? p[1] + '-' + p[2] : String(iso || '');
  }

  function daysBetween(a, b) {
    if (!a || !b) return 0;
    var pa = String(a).split('-'), pb = String(b).split('-');
    var da = new Date(Number(pa[0]), Number(pa[1]) - 1, Number(pa[2]));
    var db = new Date(Number(pb[0]), Number(pb[1]) - 1, Number(pb[2]));
    return Math.round((db - da) / 86400000);
  }

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  function clip(s, n) {
    var t = String(s == null ? '' : s).replace(/\s+/g, ' ').trim();
    return t.length > n ? t.slice(0, n) + '…' : t;
  }

  function hasCat(cats, id) { return cats.indexOf(id) >= 0; }

  function readStore(key) {
    try {
      var raw = global.localStorage && global.localStorage.getItem(key);
      return raw ? JSON.parse(raw) : null;
    } catch (e) { return null; }
  }

  function lifeData() {
    // 优先用 app.js 内存里的那份（可能比 localStorage 新）；取不到再读存储
    try {
      if (global.NvLife && typeof global.NvLife.getData === 'function') {
        var live = global.NvLife.getData();
        if (live) return live;
      }
    } catch (e) {}
    return readStore(LIFE_KEY);
  }

  function archiveData() {
    try {
      if (global.NvArchive && typeof global.NvArchive.load === 'function') return global.NvArchive.load();
    } catch (e) {}
    return readStore(ARC_KEY);
  }

  function habitCountOn(life, c, day) {
    if (!c) return 0;
    if (c.countDate === day) return Number(c.count) || 0;
    var log = life && life.checkinLog && life.checkinLog[day];
    if (log && typeof log[c.id] === 'number') return log[c.id];
    return 0;
  }

  function moodOf(life, day) {
    var m = life && life.mood && life.mood[day];
    if (!m || typeof m !== 'object') return null;
    if (!m.word && !m.emoji && !String(m.note || '').trim()) return null;
    return m;
  }

  /* 心情一条 → 效价 / 唤醒 / 展示词 */
  function moodMeta(entry) {
    var w = String((entry && entry.word) || '').trim();
    var e = String((entry && entry.emoji) || '').trim();
    var info = null;
    if (w && typeof global.moodInfoOfWord === 'function') {
      try { info = global.moodInfoOfWord(w); } catch (err) { info = null; }
    }
    return {
      v: info ? info.valence : (EMO_V[e] || '中'),
      a: info ? info.arousal : (EMO_A[e] || '中'),
      word: w || EMO_W[e] || '',
      emoji: e
    };
  }

  /* ---------------- 取数（按类裁） ---------------- */

  function collect(opts) {
    var o = opts || {};
    var mode = o.mode === 'out' ? 'out' : 'move';
    var cats = Array.isArray(o.cats) && o.cats.length ? o.cats.slice() : CATS.map(function (c) { return c.id; });
    var life = lifeData() || {};
    var arc = archiveData() || null;
    var meta = {
      appVersion: (global.NvLife && global.NvLife.appVersion) || (global.NvReport && global.NvReport.appVersion) || APP_V,
      dataVersion: (life.version || (global.NvLife && global.NvLife.dataVersion) || ''),
      exportedAt: nowStr(),
      source: 'web'
    };
    return {
      mode: mode,
      purpose: o.purpose === 'device' ? 'device' : 'backup',
      cats: cats,
      omitted: CATS.map(function (c) { return c.id; }).filter(function (id) { return cats.indexOf(id) < 0; }),
      life: life,
      archive: arc,
      meta: meta
    };
  }

  /* ---------------- 数据段（导入靠它回填） ---------------- */

  function pickLife(life, cats, mode) {
    var out = { nickname: (life && life.nickname) || '', version: (life && life.version) || '' };
    // 【2026.12.06 增（设置随报告同步）】搬运版带四项设置，导入端回写并立刻刷界面；
    // 外发版一律不带——头像/主题色/深色/模块开关是个人配置，报告要能给外人看。
    if (mode !== 'out' && life) {
      if (typeof life.avatar === 'string') out.avatar = life.avatar;
      if (typeof life.themeColor === 'string') out.themeColor = life.themeColor;
      if (typeof life.darkMode === 'boolean') out.darkMode = life.darkMode;
      if (life.modules && typeof life.modules === 'object') out.modules = life.modules;
    }
    if (hasCat(cats, 'todo')) out.todos = (life && life.todos) || [];
    if (hasCat(cats, 'checkin')) {
      out.checkins = (life && life.checkins) || [];
      out.checkinLog = (life && life.checkinLog) || {};
    }
    if (hasCat(cats, 'mood')) out.mood = (life && life.mood) || {};
    if (hasCat(cats, 'note')) { out.notes = (life && life.notes) || {}; }
    if (hasCat(cats, 'quote')) out.quote = (life && life.quote) || {};
    return out;
  }

  function pickArchive(arc, cats) {
    if (!hasCat(cats, 'games') || !arc || typeof arc !== 'object') return null;
    var panels = {};
    Object.keys(arc.panels || {}).forEach(function (g) {
      var n = arc.panels[g];
      if (n && n.panel) panels[g] = n;
    });
    return { schema: arc.schema || 'novarise.archive', version: arc.version || '1.0', owner: arc.owner || {}, panels: panels };
  }

  function payloadOf(rep) {
    return {
      schema: RPT_SCHEMA,
      version: RPT_VERSION,
      mode: rep.mode,
      purpose: rep.purpose,
      cats: rep.cats,
      omitted: rep.omitted,
      appVersion: rep.meta.appVersion,
      dataVersion: rep.meta.dataVersion,
      exportedAt: rep.meta.exportedAt,
      source: rep.meta.source,
      data: pickLife(rep.life, rep.cats, rep.mode),
      archive: pickArchive(rep.archive, rep.cats)
    };
  }

  /* ---------------- 样式 ---------------- */

  var CSS = [
    ':root{color-scheme:light}',
    '*{box-sizing:border-box}',
    'body{margin:0;padding:0 0 44px;background:#f4f6fa;color:#1f2733;',
    'font:13.5px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}',
    /* 2026-12-06 改：单列卡片封顶 1000（再宽就不拉卡片了），宽过 1060 直接排两列把横向用满 */
    /* 2026-12-06 再改：两列整体封顶抬到 1480，1440 这类屏不再左右空 80，更宽的屏到 1480 停手 */
    '.wrap{max-width:1000px;margin:0 auto;padding:0 clamp(12px,2.6vw,26px)}',
    /* 页头 */
    '.top{background:linear-gradient(160deg,#eaf6fe 0%,#f4f6fa 100%);border-bottom:1px solid #e2e9f2;',
    'padding:24px 0 16px;margin-bottom:14px}',
    '.hd{position:relative;display:flex;align-items:flex-start;gap:12px}',
    '.top h1{margin:0;font-size:25px;letter-spacing:1px;line-height:1.3}',
    '.top .sub{margin:5px 0 0;color:#5b6b7f;font-size:12.5px}',
    '.hact{margin-left:auto;display:flex;align-items:center;gap:8px;flex:0 0 auto}',
    '.gbtn{border:1px solid #cfe3f2;background:#fff;color:#2f6f95;font:inherit;font-size:12px;',
    'padding:5px 11px;border-radius:999px;cursor:pointer;white-space:nowrap}',
    '.gbtn:hover{border-color:#66CCFF;color:#1878b8}',
    '.gbtn em{font-style:normal;color:#9aa8b8;margin-left:3px}',
    '.chips{margin:11px 0 0;display:flex;flex-wrap:wrap;gap:6px}',
    '.chip{font-size:11.5px;padding:3px 10px;border-radius:999px;background:#fff;border:1px solid #dbe6f2;color:#3d5972}',
    '.chip.hl{background:#66CCFF;border-color:#66CCFF;color:#fff}',
    /* 概览数字 + 目录 */
    '.kpis{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 0}',
    '.kpi{flex:1 1 108px;background:#fff;border:1px solid #e7eef6;border-radius:10px;padding:8px 10px 7px}',
    '.kpi b{display:block;font-size:17px;line-height:1.35;font-variant-numeric:tabular-nums;color:#16354d;white-space:nowrap}',
    '.kpi span{font-size:11px;color:#8494a6}',
    '.toc{margin:11px 0 0;display:flex;flex-wrap:wrap;gap:6px;align-items:center}',
    '.toc a,.toc button{font:inherit;font-size:11.5px;color:#3d7ea6;text-decoration:none;background:#fff;',
    'border:1px solid #dbe8f3;border-radius:999px;padding:2px 9px;cursor:pointer}',
    '.toc a:hover,.toc button:hover{border-color:#66CCFF;color:#1878b8}',
    '.toc .sep{color:#c3ccda;font-size:11px}',
    /* 板块流：单列到 1000 就封顶，屏再宽就把两列摆进去 */
    /* 2026-12-06 改：columns 自动分列换成显式左右两列（.fcol），左右归属由板块定义写好，不靠浏览器按高度猜 */
    '.flow{display:block}',
    '.fcol{display:block}',
    '@media (min-width:1060px){',
    '.wrap{max-width:1480px}',
    '.flow{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:0 16px;align-items:start}',
    /* 两列后每张卡只有半屏宽，心情右侧四格排 2×2，别硬挤成一行 */
    '.mright .stats{grid-template-columns:repeat(2,minmax(0,1fr))}',
    '}',
    '.flow>section,.fcol>section{break-inside:avoid;-webkit-column-break-inside:avoid;page-break-inside:avoid}',
    /* 整幅板块：不参与两列，自己一条占满 wrap（左右留白跟其它卡一样），再宽就跟着拉 */
    '.tail{margin-top:12px}',
    '.tail>section{margin-bottom:0}',
    /* 板块 */
    'section.block{margin:0 0 12px;background:#fff;border:1px solid #e7ecf4;border-radius:12px;padding:13px 15px 12px}',
    'h2{font-size:15px;margin:0 0 10px;display:flex;align-items:center;gap:8px;line-height:1.4}',
    'h2 .no{font-size:11px;font-weight:700;color:#66CCFF;letter-spacing:1px;',
    'border:1px solid #cfe9fa;border-radius:6px;padding:0 5px;background:#f4fbff}',
    'h2 .src{font-size:11px;color:#9aa8b8;font-weight:400}',
    'h3{font-size:12px;margin:0 0 6px;color:#56677c;font-weight:600}',
    /* 通用数字格 */
    '.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:7px}',
    '.stats.c3{grid-template-columns:repeat(3,minmax(0,1fr))}',
    '.stat{background:#f8fbfe;border:1px solid #eaf1f8;border-radius:9px;padding:7px 9px 6px}',
    '.stat .k{font-size:10.5px;color:#8b9aab;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
    '.stat .v{font-size:15px;font-weight:600;color:#243444;line-height:1.35;font-variant-numeric:tabular-nums}',
    '.stat .v small{font-size:10.5px;font-weight:400;color:#8b9aab;margin-left:2px}',
    '.muted{color:#9aa8b8;font-size:12px;margin:6px 0 0}',
    '.say{font-size:12px;color:#3d5972;background:#f4fbff;border-left:3px solid #66CCFF;',
    'padding:6px 9px;border-radius:0 7px 7px 0;margin:9px 0 0}',
    '.say.muted{color:#93a1b3;border-left-color:#dbe6f2;background:#fafcfe}',
    '.legend{display:flex;gap:10px;flex-wrap:wrap;font-size:10.5px;color:#8b9aab;margin-top:7px}',
    '.legend i{display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:4px;vertical-align:0}',
    /* 待办：左条右环 */
    '.tflex{display:grid;grid-template-columns:minmax(0,1fr) 172px;gap:14px;align-items:start}',
    /* 2026-12-06 改：进度条不再固定 76px，卡片变宽时条跟着长 */
    '.tb{display:grid;grid-template-columns:34px minmax(0,1.7fr) 26px minmax(80px,0.72fr);gap:6px;align-items:center;height:23px}',
    '.tb .d{font-size:10px;color:#a3aebd;font-variant-numeric:tabular-nums}',
    '.tb .tx{font-size:12px;color:#39424f;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
    '.tb .tx i{display:inline-block;width:6px;height:6px;border-radius:2px;margin-right:5px;vertical-align:1px}',
    '.tb.done .tx{color:#a9b4c2;text-decoration:line-through}',
    '.tb .ag{font-size:10px;color:#a3aebd;text-align:right;font-variant-numeric:tabular-nums}',
    '.tr{height:7px;border-radius:4px;background:#f2f5f9;border:1px dashed #e6ecf3;overflow:hidden}',
    '.tr i{display:block;height:100%;border-radius:4px}',
    '.tb.done .tr{border-style:solid;border-color:transparent}',
    '.ring{text-align:center}',
    '.ring svg{display:block;width:132px;height:132px;margin:0 auto}',
    '.ring .rlg{display:flex;flex-wrap:wrap;gap:2px 12px;margin:7px 0 0;font-size:10.5px;color:#7b8b9d}',
    '.ring .rlg i{display:inline-block;width:7px;height:7px;border-radius:2px;margin-right:4px;vertical-align:0}',
    '.ring .rlg b{font-weight:500;color:#54677d;font-variant-numeric:tabular-nums;margin-left:3px}',
    /* 心情：热力日历 */
    '.mflex{display:flex;gap:18px;align-items:flex-start;flex-wrap:wrap}',
    /* 2026-12-06 改：日历不再写死 24px，格子跟着卡片长，封顶 380 */
    '.mcal{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:3px;flex:1 1 260px;max-width:380px}',
    '.mcal .hd2{font-size:9.5px;color:#a8b2c0;text-align:center;height:13px;line-height:13px}',
    '.mcal .c{width:auto;height:auto;aspect-ratio:1/1;border-radius:5px;display:flex;align-items:center;justify-content:center;',
    'font-size:12px;background:#f2f5f9;color:#9aa8b8;font-variant-numeric:tabular-nums}',
    '.mcal .c.off{background:transparent;color:transparent}',
    '.mright{flex:1 1 260px;min-width:0}',
    /* 习惯：条目 + 链条 */
    '.hrow{display:grid;grid-template-columns:minmax(0,1fr) 62px 66px 62px;gap:8px;align-items:center;',
    'height:24px;font-size:12px;border-bottom:1px solid #f4f7fb}',
    '.hrow:last-child{border-bottom:none}',
    '.hrow .hn{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#39424f}',
    '.hrow .hv{font-size:11px;color:#7b8b9d;text-align:right;font-variant-numeric:tabular-nums}',
    '.hrow .hs{text-align:right}',
    '.tg{font-size:10.5px;border-radius:999px;padding:1px 7px;background:#eef7fe;color:#3d7ea6}',
    '.tg.g{background:#eefaf0;color:#3f7d49}',
    '.chain{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:3px;margin-top:8px;max-width:280px}',
    '.hflex{display:grid;grid-template-columns:164px minmax(0,1fr);gap:16px;align-items:start;margin-top:2px}',
    '.hstat .stats{grid-template-columns:repeat(2,minmax(0,1fr))}',
    '.chain .hd2{font-size:9.5px;color:#a8b2c0;text-align:center;height:12px;line-height:12px}',
    '.chain .c{width:auto;height:auto;aspect-ratio:1/1;border-radius:4px;background:#f2f5f9;border:1px solid #e9eff6}',
    '.chain .c.l1{background:#e3f4ec;border-color:#d4ece1}',
    '.chain .c.l2{background:#b7e3cf;border-color:#a8dac4}',
    '.chain .c.l3{background:#7fc8a9;border-color:#74bfa0}',
    '.chain .c.off{background:transparent;border:none}',
    /* 每日一句 */
    '.qt{margin:0;font-size:14.5px;color:#16354d;line-height:1.7}',
    '.qt .src{font-size:10.5px;color:#9aa8b8;margin-left:6px}',
    /* 坚持历程：两周并排 */
    '.wk2{display:grid;grid-template-columns:1fr 1fr;gap:10px}',
    '.wk{border:1px solid #eaf1f8;border-radius:10px;padding:9px 11px 10px;background:#fbfdff}',
    '.wk .hd2{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:7px}',
    '.wk .hd2 b{font-size:12.5px}',
    '.wk .hd2 em{font-style:normal;font-size:10.5px;color:#9aa8b8}',
    '.wnums{display:flex;gap:12px;font-size:10.5px;color:#8b9aab;margin-bottom:7px;flex-wrap:wrap}',
    '.wnums b{font-size:12.5px;color:#2b3444;font-variant-numeric:tabular-nums;margin-right:2px}',
    '.cells{display:flex;gap:4px}',
    '.cells i{flex:1;height:7px;border-radius:3px;background:#eef3f8}',
    '.cells i.ok{background:#7fc8a9}',
    '.cells i.gap{background:#fdf1f1;border:1px dashed #f0c9c9}',
    '.cells i.today{outline:2px solid #cfe9fa;outline-offset:1px}',
    '.wdname{display:flex;gap:4px;margin-top:3px}',
    '.wdname span{flex:1;text-align:center;font-size:9.5px;color:#a3aebd}',
    '.wdname span.on{color:#2f6f95;font-weight:700}',
    '.bars{display:flex;align-items:flex-end;gap:4px;height:22px;margin-top:3px;border-bottom:1px solid #eaf1f8}',
    '.bars i{flex:1;border-radius:3px 3px 0 0;background:#eef3f8;height:3px}',
    '.wk .say{font-size:11px;margin-top:7px;padding:5px 8px}',
    /* 便签：30 格状态条（2026-12-06 改：按可用宽度自动排，宽屏一行 30 格，窄屏折行） */
    '.nstrip{display:grid;grid-template-columns:repeat(auto-fit,minmax(26px,1fr));gap:3px;margin:8px 0 9px}',
    '.nstrip i{height:14px;border-radius:3px;background:#f2f5f9;border:1px dashed #e6ecf3}',
    '.nstrip i.edit{background:#66CCFF;border:1px solid #66CCFF}',
    '.nstrip i.same{background:#bcdcf5;border:1px solid #a9d3f2}',
    '.nstrip i.none{background:#f5f8fc}',
    '.nprev{background:#fafcfe;border:1px solid #eef3fa;border-radius:9px;padding:8px 10px;margin-top:9px}',
    '.nphd{font-size:10.5px;color:#9aa8b8;margin-bottom:4px}',
    '.npbody{font-size:12px;color:#39424f;white-space:pre-wrap;line-height:1.72}',
    '.npm{font-size:10.5px;color:#a9b4c2;margin-top:3px}',
    /* 页脚 */
    '.ft{margin:20px 0 0;border-top:1px dashed #dbe3ee;padding-top:10px;color:#8b9aab;font-size:10.5px;line-height:1.85}',
    '.ft code{font:inherit;color:#5b6b7f}',
    /* 「!」浮层，沿用档案页那套 */
    '.help{position:relative}',
    '.q{width:24px;height:24px;border-radius:50%;border:1px solid #dbe3ef;background:#fff;',
    'color:#2f6f95;font-weight:700;font-size:13px;cursor:pointer;line-height:1;padding:0}',
    '.help::after{content:"";position:absolute;right:0;top:24px;width:24px;height:12px}',
    '.pop{position:absolute;right:0;top:30px;width:600px;max-width:calc(100vw - 40px);background:#fff;',
    'border:1px solid #e2e8f1;border-radius:12px;box-shadow:0 12px 30px rgba(30,50,90,.16);',
    'padding:12px 14px;opacity:0;visibility:hidden;transition:opacity .14s ease,visibility .14s;z-index:9;text-align:left}',
    '.help:hover .pop,.help:focus-within .pop,.help.show .pop{opacity:1;visibility:visible}',
    '.pop h4{margin:0 0 8px;font-size:13px;color:#2f6f95}',
    '.pop table{width:100%;border-collapse:collapse;font-size:11.5px}',
    '.pop th,.pop td{text-align:left;padding:5px 6px;border-bottom:1px solid #f1f3f8;vertical-align:top;width:auto}',
    '.pop th{color:#8892a4;font-weight:500}',
    '.pop td:first-child,.pop td:nth-child(2){white-space:nowrap}',
    '.pop a{color:#2f6f95;text-decoration:none;border-bottom:1px dashed #b9d6ea}',
    '.pop .note{color:#9aa3b4;font-size:11px;margin:8px 0 0;background:none;border:none;padding:0}',
    /* 游戏详情的独立页 */
    '.gvo{position:fixed;inset:0;z-index:90;background:#f4f6fa;display:none;flex-direction:column}',
    '.gvo.open{display:flex}',
    '.gvhd{display:flex;align-items:center;gap:10px;padding:11px 16px;background:#fff;border-bottom:1px solid #e6edf5}',
    '.gvhd b{font-size:14.5px;color:#16354d;margin-right:auto;display:flex;align-items:center;gap:8px}',
    '.gvhd b em{font-style:normal;font-size:11px;color:#9aa8b8;font-weight:400}',
    '.gvpos{font-size:11.5px;color:#8b9aab;font-variant-numeric:tabular-nums}',
    '.gvx{border:1px solid #e2e9f2;background:#fff;border-radius:50%;width:26px;height:26px;cursor:pointer;color:#5b6b7f;font-size:13px;line-height:1}',
    '.gvbody{flex:1;overflow:auto;padding:14px 16px;display:flex;justify-content:center}',
    '.gvp{display:none;width:100%;max-width:1160px;min-width:0}',
    '.gvp.on{display:block}',
    '.gvgrid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:repeat(2,158px);',
    'gap:9px;max-width:1160px;margin:0 auto}',
    '.gvc{background:#fff;border:1px solid #e7ecf4;border-radius:11px;padding:9px 12px;min-width:0;overflow:hidden;height:100%}',
    '.glab{font-size:10.5px;color:#9aa8b8;margin-bottom:6px;letter-spacing:.5px}',
    '.gav{font-size:24px;line-height:1}',
    '.gnm{font-size:15px;font-weight:600;color:#16354d;margin-top:5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
    '.gsub{font-size:11px;color:#7b8b9d;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
    '.glv{display:inline-block;margin-top:6px;font-size:10.5px;color:#2f6f95;background:#eef7fe;border-radius:999px;padding:1px 7px}',
    '.gnum{font-size:32px;font-weight:700;color:#16354d;font-variant-numeric:tabular-nums;line-height:1.15;word-break:break-all}',
    '.gnum.txt{font-size:19px;line-height:1.35;word-break:break-word}',
    '.gunit{font-size:11.5px;color:#7b8b9d;margin-top:3px}',
    '.sgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(70px,1fr));gap:5px 10px}',
    '.si span{font-size:10px;color:#9aa8b8;display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}',
    '.si b{font-size:13px;color:#2b3444;font-variant-numeric:tabular-nums}',
    '.mrow{display:flex;gap:8px;font-size:11px;padding:2.5px 0;border-bottom:1px solid #f5f8fc}',
    '.mrow:last-child{border-bottom:none}',
    '.mrow span{flex:1;min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;color:#3a4352}',
    '.mrow b{color:#5b7186;font-weight:500;white-space:nowrap;font-variant-numeric:tabular-nums}',
    '.gtags{display:flex;flex-wrap:wrap;gap:5px}',
    '.gtags .tg{font-size:10.5px;background:#eef7fe;color:#3d7ea6;border-radius:999px;padding:2px 8px}',
    '.metar{display:flex;gap:8px;font-size:11px;color:#9aa8b8;padding:2px 0}',
    '.metar b{color:#5b7186;font-weight:500;margin-left:auto;white-space:nowrap}',
    '.gempty{font-size:11px;color:#b6c0cd;margin:0}',
    '.gvft{display:flex;align-items:center;gap:10px;padding:9px 16px;background:#fff;border-top:1px solid #e6edf5}',
    '.gvbtn{border:1px solid #dbe6f2;background:#fff;border-radius:8px;padding:4px 12px;font:inherit;font-size:11.5px;color:#2f6f95;cursor:pointer}',
    '.gvbtn:disabled{opacity:.4;cursor:default}',
    '.gvdots{display:flex;gap:6px;margin:0 auto;flex-wrap:wrap;justify-content:center}',
    '.gdot{border:1px solid #dbe6f2;background:#fff;border-radius:999px;padding:2px 10px;font:inherit;font-size:11px;color:#7b8b9d;cursor:pointer}',
    '.gdot.on{background:#66CCFF;border-color:#66CCFF;color:#fff}',
    /* 窄到底了才收（620 是内容撑不住的自然断点，不是「手机宽度」） */
    '@media (max-width:620px){',
    '.top h1{font-size:21px}',
    '.hact .gbtn{font-size:11px;padding:4px 9px}',
    '.tflex{grid-template-columns:1fr}',
    '.ring svg{width:110px;height:110px}',
    '.wk2{grid-template-columns:1fr}',
    '.stats{grid-template-columns:repeat(2,minmax(0,1fr))}',
    '.apx{grid-template-columns:1fr 1fr}',
    '.mflex{display:block}',
    '.mcal{max-width:none}',
    '.mright{margin-top:10px}',
    '.chain{max-width:none}',
    '.hflex{grid-template-columns:1fr}',
    '.hstat{margin-top:10px}',
    '.nstrip{grid-template-columns:repeat(15,minmax(0,1fr))}',
    '.gvgrid{grid-template-columns:minmax(0,1fr);grid-template-rows:none;height:auto;gap:7px}',
    '.gvc{min-height:0;height:auto}',
    '.gvbody{padding:10px 12px}',
    '.gvhd b em{display:none}',
    '}'
  ].join('');

  /* ---------------- 小部件 ---------------- */

  function statCell(k, v, small) {
    return '<div class="stat"><div class="k">' + esc(k) + '</div><div class="v">' + esc(v) +
      (small ? '<small>' + esc(small) + '</small>' : '') + '</div></div>';
  }

  function statsHTML(pairs, cls) {
    return '<div class="stats' + (cls ? ' ' + cls : '') + '">' + pairs.map(function (p) {
      return statCell(p[0], p[1], p[2]);
    }).join('') + '</div>';
  }

  /* 类型占比环：与档案页同一个画法，静态出图 */
  function donutHTML(counts, total) {
    var items = Object.keys(counts).filter(function (k) { return counts[k] > 0; })
      .sort(function (a, b) { return counts[b] - counts[a]; });
    var sum = items.reduce(function (n, k) { return n + counts[k]; }, 0) || 1;
    var W = 132, cx = W / 2, cy = W / 2, r = W / 2 - 5, ir = r * 0.62;
    var g = '', start = -Math.PI / 2;
    items.forEach(function (k) {
      var frac = counts[k] / sum;
      var a0 = start, a1 = start + frac * Math.PI * 2;
      function pt(rad, ang) { return [(cx + rad * Math.cos(ang)).toFixed(1), (cy + rad * Math.sin(ang)).toFixed(1)]; }
      var o0 = pt(r, a0), o1 = pt(r, a1), i1 = pt(ir, a1), i0 = pt(ir, a0);
      var big = frac > 0.5 ? 1 : 0;
      g += '<path d="M' + o0[0] + ' ' + o0[1] + ' A' + r + ' ' + r + ' 0 ' + big + ' 1 ' + o1[0] + ' ' + o1[1] +
        ' L' + i1[0] + ' ' + i1[1] + ' A' + ir + ' ' + ir + ' 0 ' + big + ' 0 ' + i0[0] + ' ' + i0[1] + ' Z" fill="' +
        (TYPE_COLORS[k] || '#c9d3e0') + '"/>';
      if (frac > 0.14) {
        var mid = (a0 + a1) / 2, lp = pt((r + ir) / 2, mid);
        g += '<text x="' + lp[0] + '" y="' + lp[1] + '" font-size="9.5" fill="#fff" text-anchor="middle" dominant-baseline="middle">' +
          Math.round(frac * 100) + '%</text>';
      }
      start = a1;
    });
    g += '<text x="' + cx + '" y="' + (cy - 4) + '" font-size="9.5" fill="#9aa8b8" text-anchor="middle">全部</text>';
    g += '<text x="' + cx + '" y="' + (cy + 11) + '" font-size="13" fill="#243444" text-anchor="middle">' + (total || 0) + ' 条</text>';
    return '<svg viewBox="0 0 ' + W + ' ' + W + '">' + g + '</svg>';
  }

  function startOfWindow() {
    var s = weekStartOf(todayStr());
    for (var i = 0; i < WEEKS - 1; i++) s = isoAdd(s, -7);
    return s;
  }

  function weekHead() {
    var h = '';
    WD_CN.forEach(function (w) { h += '<span>' + w + '</span>'; });
    return h;
  }

  /* 「!」浮层：档案页在就借它的，不在就用自己的（报告要能单独打开） */
  var HELP_ROWS = [
    ['峰终定律', '心情', '整体印象由最强那一刻和结尾决定', '热力日历', '峰终定律'],
    ['效价-唤醒', '坚持历程', '情绪两维：好不好 × 有没有劲', '七格下那排竖条', '效价-唤醒'],
    ['进度原则', '待办', '看得见的小进展比总数更能推动人', '每条一根条，实心 = 已完成', '进度原则'],
    ['目标梯度效应', '游戏 rating', '越接近目标投入越猛', '主评分与段位差多少', '目标梯度效应'],
    ['损失厌恶', '习惯打卡', '断一天的痛大于连一天的快', '连续格子，断一天留空洞', '损失厌恶'],
    ['自我决定理论', '习惯标签', '自主 / 胜任 / 归属', '文字标签，不画图', '自我决定理论']
  ];

  function helpHTML() {
    var rows = HELP_ROWS.map(function (r) {
      return '<tr><td><a href="https://baike.baidu.com/search/word?word=' + encodeURIComponent(r[4]) +
        '" target="_blank" rel="noopener">' + esc(r[0]) + '</a></td><td>' + esc(r[1]) + '</td><td>' +
        esc(r[2]) + '</td><td>' + esc(r[3]) + '</td></tr>';
    }).join('');
    return '<div class="pop"><h4>模型 ↔ 图 的对应关系（点击模型名 → 百度百科）</h4>' +
      '<table><tr><th>模型</th><th>用在哪</th><th>它解决什么</th><th>对应的图</th></tr>' + rows + '</table>' +
      '<p class="note">报告里每个板块用的模型都写在标题右边；这个「!」只在报告里出现，导出后照样能点。</p></div>';
  }

  var HELP_SCRIPT = [
    '(function(){',
    'var help=document.querySelector(".help");if(!help)return;',
    'var tmr=null;',
    'help.addEventListener("mouseenter",function(){if(tmr)clearTimeout(tmr);tmr=setTimeout(function(){help.classList.add("show");},500);});',
    'help.addEventListener("mouseleave",function(){if(tmr){clearTimeout(tmr);tmr=null;}help.classList.remove("show");});',
    'var q=help.querySelector(".q");',
    'if(q)q.addEventListener("click",function(e){e.stopPropagation();if(tmr){clearTimeout(tmr);tmr=null;}help.classList.toggle("show");});',
    'document.addEventListener("click",function(e){if(!help.contains(e.target))help.classList.remove("show");});',
    '})();'
  ].join('\n');

  /* ---------------- 正文各板块 ---------------- */

  function blockTodos(rep) {
    var life = rep.life || {};
    var todos = (Array.isArray(life.todos) ? life.todos : []).slice();
    var today = todayStr();
    var done = todos.filter(function (t) { return t && t.done; }).length;
    var counts = {};
    todos.forEach(function (t) {
      var k = (t && t.type) || '其他';
      counts[k] = (counts[k] || 0) + 1;
    });
    var list = todos.slice()
      .sort(function (a, b) {
        var da = String((a && a.date) || ''), db = String((b && b.date) || '');
        if (da !== db) return da < db ? 1 : -1;
        return (a && a.done ? 1 : 0) - (b && b.done ? 1 : 0);
      })
      .slice(0, 10);

    var rows = list.map(function (t) {
      if (!t) return '';
      var col = TYPE_COLORS[t.type] || TYPE_COLORS['其他'];
      var age = Math.max(0, daysBetween(t.date, today));
      var w = Math.min(100, Math.max(18, age * 12));
      return '<div class="tb' + (t.done ? ' done' : '') + '">' +
        '<span class="d">' + esc(mdOf(t.date)) + '</span>' +
        '<span class="tx"><i style="background:' + col + '"></i>' + esc(clip(t.text, 26)) + '</span>' +
        '<span class="ag">' + age + '天</span>' +
        '<span class="tr"><i style="width:' + w + '%;background:' + col + ';opacity:' + (t.done ? 1 : 0.42) + '"></i></span>' +
        '</div>';
    }).join('');

    var lg = Object.keys(counts).sort(function (a, b) { return counts[b] - counts[a]; })
      .slice(0, 6).map(function (k) {
        return '<span><i style="background:' + (TYPE_COLORS[k] || '#c9d3e0') + '"></i>' + esc(k) +
          '<b>' + counts[k] + '</b></span>';
      }).join('');

    var openOnes = todos.filter(function (t) { return t && !t.done && t.date; })
      .sort(function (a, b) { return String(a.date) < String(b.date) ? -1 : 1; });
    var oldest = openOnes.length ? Math.max(0, daysBetween(openOnes[0].date, today)) : 0;
    var wkStart = weekStartOf(today);
    var wkAll = todos.filter(function (t) { return t && t.date && t.date >= wkStart; });
    var wkDone = wkAll.filter(function (t) { return t.done; }).length;

    var inner = '<div class="tflex"><div>' + (rows || '<p class="muted">还没有待办</p>') + '</div>' +
      '<div class="ring">' + donutHTML(counts, todos.length) + '<div class="rlg">' + lg + '</div></div></div>' +
      statsHTML([
        ['全部', String(todos.length), '条'],
        ['已完成', String(done), todos.length ? Math.round(done / todos.length * 100) + '%' : ''],
        ['本周新增', String(wkAll.length), '完成 ' + wkDone],
        ['最久没结', oldest ? String(oldest) : '—', oldest ? '天' : '']
      ]) +
      '<p class="muted">每条一根条：颜色是类型，实心 = 已完成，浅色 = 还没结；右边数字是这条待办放了几天（越久条越长）。只在报告里留最近 10 条，全量在数据段。</p>';
    return { title: '待办事项', src: '进度原则 · 最近 10 条', inner: inner };
  }

  function blockMood(rep) {
    var life = rep.life || {};
    var start = startOfWindow(), today = todayStr();
    var cells = '', recorded = 0, sum = 0, best = null, worst = null, lastNote = null;
    for (var i = 0; i < WEEKS * 7; i++) {
      var d = isoAdd(start, i);
      if (d > today) { cells += '<div class="c off">·</div>'; continue; }
      var m = moodOf(life, d);
      if (!m) {
        cells += '<div class="c" title="' + d + ' 没记">' + Number(d.slice(8)) + '</div>';
        continue;
      }
      var meta = moodMeta(m);
      recorded++;
      sum += (V_NUM[meta.v] || 0);
      var emo = meta.emoji || '·';
      if (!best || (V_NUM[meta.v] || 0) > (V_NUM[best.v] || 0)) best = { d: d, v: meta.v, e: emo };
      if (!worst || (V_NUM[meta.v] || 0) < (V_NUM[worst.v] || 0)) worst = { d: d, v: meta.v, e: emo };
      var note = String(m.note || '').trim();
      if (note) lastNote = { d: d, v: meta.v, e: emo, note: note };
      cells += '<div class="c" style="background:' + V_COLOR[meta.v] + '" title="' +
        esc(d + ' ' + (meta.emoji || '') + (meta.word ? ' ' + meta.word : '') + '：' + (note || '（没写备注）')) + '">' +
        esc(emo) + '</div>';
    }
    var passed = 0;
    for (var k = 0; k < WEEKS * 7; k++) { if (isoAdd(start, k) <= today) passed++; }
    var avg = recorded ? (sum / recorded) : 0;
    var inner = '<div class="mflex"><div><div class="mcal">' + weekHead() + cells + '</div>' +
      '<div class="legend"><span><i style="background:' + V_COLOR['好'] + '"></i>好</span>' +
      '<span><i style="background:' + V_COLOR['中'] + '"></i>中</span>' +
      '<span><i style="background:' + V_COLOR['差'] + '"></i>差</span>' +
      '<span>数字 = 那天没记</span></div></div>' +
      '<div class="mright">' + statsHTML([
        ['记录了', String(recorded), '/ ' + passed + ' 天'],
        ['平均效价', recorded ? (avg > 0 ? '+' : '') + avg.toFixed(1) : '—', '好 +1 中 0 差 −1'],
        ['最好', best ? mdOf(best.d) : '—', best ? best.e : ''],
        ['最差', worst ? mdOf(worst.d) : '—', worst ? worst.e : '']
      ]) +
      (lastNote
        ? '<p class="say">最近一条备注 · ' + esc(mdOf(lastNote.d)) + ' ' + esc(lastNote.e) + '：' + esc(clip(lastNote.note, 46)) + '</p>'
        : '<p class="say muted">这 ' + WEEKS + ' 周还没写备注。</p>') +
      '</div></div>' +
      '<p class="muted">最近 ' + WEEKS + ' 周（周一开头），一格一天；底色只看效价，深浅不在报告里表示强度。备注原文全在数据段。</p>';
    return { title: '心情记录', src: '峰终定律 · 最近 ' + WEEKS + ' 周', inner: inner };
  }

  function blockCheckins(rep) {
    var life = rep.life || {};
    var checkins = Array.isArray(life.checkins) ? life.checkins : [];
    if (!checkins.length) return { title: '习惯打卡', src: '', inner: '<p class="muted">还没有习惯。</p>' };
    var today = todayStr();
    var rows = checkins.map(function (c) {
      var now = habitCountOn(life, c, today);
      var target = Number(c.target) || 1;
      return '<div class="hrow"><span class="hn">' + esc((c.emoji || '') + ' ' + (c.name || '')) + '</span>' +
        '<span class="hv">' + now + ' / ' + target + '</span>' +
        '<span class="hv">连续 ' + (Number(c.streak) || 0) + ' 天</span>' +
        '<span class="hs">' + (now >= target ? '<span class="tg g">今天达标</span>' : '<span class="tg">未达标</span>') + '</span></div>';
    }).join('');

    // 6 周链条：一天里有一项到位就算这天有过打卡
    var start = startOfWindow(), cells = '', days = 0, okDays = 0, fullDays = 0, run = 0, best = 0, lastOk = '';
    for (var i = 0; i < WEEKS * 7; i++) {
      var d = isoAdd(start, i);
      if (d > today) { cells += '<div class="c off"></div>'; continue; }
      days++;
      var hit = checkins.filter(function (c) { return habitCountOn(life, c, d) >= (Number(c.target) || 1); }).length;
      if (hit > 0) { okDays++; run++; if (run > best) best = run; lastOk = d; } else { run = 0; }
      if (hit >= checkins.length) fullDays++;
      var lv = hit === 0 ? '' : (hit >= checkins.length ? 'l3' : (hit >= Math.max(1, Math.ceil(checkins.length / 2)) ? 'l2' : 'l1'));
      cells += '<div class="c ' + lv + '" title="' + esc(d + ' 达标 ' + hit + '/' + checkins.length) + '"></div>';
    }

    var inner = rows +
      '<div class="hflex"><div class="chain">' + weekHead() + cells + '</div>' +
      '<div class="hstat">' + statsHTML([
        ['有打卡的天', okDays + '/' + days, ''],
        ['全部达标', String(fullDays), '天'],
        ['最长连着', String(best), '天'],
        ['最近一次', lastOk ? mdOf(lastOk) : '—', '']
      ]) + '</div></div>' +
      '<div class="legend"><span><i style="background:#7fc8a9"></i>全达标</span><span><i style="background:#b7e3cf"></i>过半</span>' +
      '<span><i style="background:#e3f4ec"></i>有一项</span><span><i style="background:#f2f5f9;border:1px solid #e9eff6"></i>没达标</span></div>' +
      '<p class="muted">链条只看「这天有没有动」，每天几个习惯分别到没到位在数据段里（checkinLog）。</p>';
    return { title: '习惯打卡', src: '损失厌恶 · 最近 ' + WEEKS + ' 周', inner: inner };
  }

  function currentQuote(life) {
    var q = (life && life.quote) || {};
    var custom = String(q.customText || '').trim();
    if (custom) return { text: custom, custom: true };
    // 桌面端导出的数据段里带着解析好的原文（那边没有 app.js），先认它
    var carried = String(q.currentText || '').trim();
    if (carried) return { text: carried, custom: false };
    // 句库在 app.js 里是 const，挂不到 window 上；用它的 currentQuoteText() 取现成的那句
    if (typeof global.currentQuoteText === 'function') {
      try {
        var cur = String(global.currentQuoteText() || '').trim();
        if (cur) return { text: cur, custom: false };
      } catch (e) {}
    }
    var QUO = (global.QUOTES && global.QUOTES.length) ? global.QUOTES : [];
    return { text: QUO[Number(q.currentIdx) || 0] || '', custom: false };
  }

  function blockQuote(rep) {
    var life = rep.life || {};
    var q = currentQuote(life);
    var favs = ((life.quote && life.quote.favorites) || []).filter(function (f) { return f && f.text; });
    var inner = '<p class="qt">「' + esc(q.text || '还没有设置每日一句') + '」' +
      (q.custom ? '<span class="src">自定义</span>' : '') + '</p>';
    if (favs.length) {
      inner += '<p class="muted">收藏 ' + favs.length + ' 句：' +
        esc(favs.slice(0, 3).map(function (f) { return '「' + f.text + '」'; }).join(' ')) +
        (favs.length > 3 ? ' 等' : '') + '</p>';
    }
    return { title: '每日一句', src: '今日卡面同一句', inner: inner };
  }

  function weekBlock(life, weekStart, isThisWeek, title) {
    var today = todayStr();
    var rows = [];
    for (var i = 0; i < 7; i++) {
      var d = isoAdd(weekStart, i);
      var future = d > today;
      var ts = (Array.isArray(life.todos) ? life.todos : []).filter(function (t) { return t && t.date === d; });
      var hit = 0;
      if (!future) {
        hit = (Array.isArray(life.checkins) ? life.checkins : []).filter(function (c) {
          return habitCountOn(life, c, d) >= (Number(c.target) || 1);
        }).length;
      }
      rows.push({
        date: d, future: future, wd: i, hit: hit, ok: hit > 0,
        mood: future ? null : moodOf(life, d),
        todoT: ts.length, todoD: ts.filter(function (t) { return t.done; }).length
      });
    }
    var passed = rows.filter(function (r) { return !r.future; });
    var okDays = passed.filter(function (r) { return r.ok; }).length;
    var moodDays = passed.filter(function (r) { return !!r.mood; }).length;
    var todoT = rows.reduce(function (s, r) { return s + r.todoT; }, 0);
    var todoD = rows.reduce(function (s, r) { return s + r.todoD; }, 0);

    var h = '<div class="wk"><div class="hd2"><b>' + esc(title) + '</b><em>' +
      (isThisWeek ? mdOf(weekStart) + ' → 今天' : mdOf(weekStart) + ' → ' + mdOf(isoAdd(weekStart, 6))) + '</em></div>';
    h += '<div class="wnums">' +
      '<span><b>' + (passed.length ? okDays + '/' + passed.length : '—') + '</b>打卡达标</span>' +
      '<span><b>' + (todoT ? todoD + '/' + todoT : '—') + '</b>待办结掉</span>' +
      '<span><b>' + (passed.length ? moodDays + '/' + passed.length : '—') + '</b>心情记录</span>' +
      '</div>';
    h += '<div class="cells">' + rows.map(function (r) {
      if (r.future) return '<i></i>';
      return '<i class="' + (r.ok ? 'ok' : 'gap') + (r.date === today ? ' today' : '') + '"></i>';
    }).join('') + '</div><div class="wdname">' +
      WD_CN.map(function (w, i) {
        var on = isThisWeek && i === ((new Date(today + 'T00:00:00').getDay() + 6) % 7);
        return '<span class="' + (on ? 'on' : '') + '">' + w + '</span>';
      }).join('') + '</div>';
    h += '<div class="bars">' + rows.map(function (r) {
      if (r.future || !r.mood) return '<i></i>';
      var meta = moodMeta(r.mood);
      var hh = { '高': 88, '中': 66, '低': 44 }[meta.a] || 66;
      return '<i style="height:' + hh + '%;background:' + V_COLOR[meta.v] + '" title="' + esc(mdOf(r.date) + ' ' + (meta.emoji || '') + (meta.word ? ' ' + meta.word : '')) + '"></i>';
    }).join('') + '</div>';

    var say = '', muted = false;
    if (!passed.length) { say = '这一周还没开始'; muted = true; }
    else if (!okDays && moodDays === 0) { say = '这一周还没有记录'; muted = true; }
    else {
      var gaps = passed.filter(function (r) { return !r.ok; });
      if (!gaps.length) say = '这 ' + passed.length + ' 天每天都达标了';
      else {
        var g = gaps[0], rest = 0;
        passed.filter(function (r) { return r.date > g.date; }).forEach(function (r) { if (r.ok) rest++; });
        say = rest > 0 ? '打卡断在周' + WD_CN[g.wd] + '，后面 ' + rest + ' 天接上了' : '打卡断在周' + WD_CN[g.wd];
        if (moodDays === 0) say += '，这周还没记心情';
      }
    }
    h += '<p class="say' + (muted ? ' muted' : '') + '">' + esc(say) + '</p></div>';
    return h;
  }

  function blockJourney(rep) {
    var life = rep.life || {};
    if (!hasCat(rep.cats, 'todo') && !hasCat(rep.cats, 'checkin') && !hasCat(rep.cats, 'mood')) {
      return { title: '坚持历程', src: '', inner: '<p class="muted">这一版没有可用于回顾的数据。</p>' };
    }
    var thisWeek = weekStartOf(todayStr());
    var inner = '<div class="wk2">' + weekBlock(life, thisWeek, true, '本周') +
      weekBlock(life, isoAdd(thisWeek, -7), false, '上周') + '</div>' +
      '<p class="muted">七格只看有没有动；下面那排竖条是当天心情（高度看唤醒，颜色看效价）。结论是现算的，不写死。</p>';
    return { title: '坚持历程', src: '本周 / 上周', inner: inner };
  }

  /* 便签：哪天写了、哪天改了、哪天没写、这一版多久没动 */
  function blockNotes(rep) {
    var life = rep.life || {};
    var notes = (life.notes && typeof life.notes === 'object') ? life.notes : {};
    var today = todayStr();
    var start = isoAdd(today, -29);
    var hasAny = Object.keys(notes).some(function (k) { return String(notes[k] || '').trim(); });
    // 只有整份数据里一张便签都没有时，才回落到旧的单条 note（老备份兼容）
    var cur = hasAny ? String(notes[today] || '').trim() : String(life.note || '').trim();
    var days = [], lastText = null, edits = 0, lastEdit = '', wrote = 0;
    for (var d = start; d <= today; d = isoAdd(d, 1)) {
      var t = String(notes[d] || '').trim();
      var st = !t ? 'none' : (lastText !== null && t === lastText ? 'same' : 'edit');
      if (st === 'edit') { edits++; lastEdit = d; }
      if (t) { wrote++; lastText = t; }
      days.push({ d: d, st: st });
    }
    var strip = days.map(function (x) {
      return '<i class="' + x.st + '" title="' + esc(x.d + (x.st === 'edit' ? ' 写了/改过' : x.st === 'same' ? ' 没动' : ' 没写')) + '"></i>';
    }).join('');

    // 这一版是从哪天起没再动的：从今天往回数，文本一直相同就算同一天
    var since = '';
    if (cur) {
      for (var k = days.length - 1; k >= 0; k--) {
        var t2 = String(notes[days[k].d] || '').trim();
        if (t2 && t2 === cur) since = days[k].d; else break;
      }
    }
    var still = cur && since ? daysBetween(since, today) + 1 : 0;
    var lines = cur ? cur.split(/\n/).filter(function (s) { return s.trim(); }) : [];
    var preview = (!cur) ? '<p class="muted">今天这格还没写。</p>'
      : '<div class="nprev"><div class="nphd">今天这张 · ' + cur.length + ' 字 · ' + lines.length + ' 行</div>' +
      '<div class="npbody">' + esc(lines.slice(0, 4).join('\n')) + '</div>' +
      (lines.length > 4 ? '<div class="npm">…下面还有 ' + (lines.length - 4) + ' 行，全文在数据段里</div>' : '') + '</div>';

    var inner = '<div class="nstrip">' + strip + '</div>' +
      '<div class="legend"><span><i style="background:#66CCFF"></i>写了 / 改过</span>' +
      '<span><i style="background:#d6eaf8"></i>没再动</span>' +
      '<span><i style="background:#fafbfd;border:1px dashed #e6ecf3"></i>没写</span>' +
      '<span>左 → 右：' + esc(mdOf(start)) + ' → 今天</span></div>' +
      statsHTML([
        ['30 天里写了', String(wrote), '天'],
        ['改过', String(edits), '次'],
        ['这一版没动', cur ? (still ? String(still) : '1') : '今天没写', cur ? '天' : ''],
        ['最近一次改', lastEdit ? mdOf(lastEdit) : '—', lastEdit ? daysBetween(lastEdit, today) + ' 天前' : '']
      ]) +
      preview +
      '<p class="muted">「没再动」= 当天文字和前一版一字不差；哪天没写就是空格。报告只放今天这张的前 4 行，其余在数据段。</p>';
    // full：便签是整幅板块，不参与两列（名字也从「每日便签」改成「临时便签」）
    return { title: '临时便签', src: '最近 30 天 · 改动状态', inner: inner, full: true };
  }

  /* ---------------- 游戏详情：一游戏一页，页页同一套六卡 ---------------- */

  function gameList(rep) {
    var panels = (rep.archive && rep.archive.panels) || {};
    return Object.keys(panels).filter(function (g) {
      return panels[g] && panels[g].panel;
    }).sort().map(function (g) { return { id: g, node: panels[g] }; });
  }

  function tsText(ms) {
    try {
      var d = new Date(Number(ms));
      if (!isFinite(d.getTime())) return '';
      return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) + ' ' +
        pad(d.getHours()) + ':' + pad(d.getMinutes());
    } catch (e) { return ''; }
  }

  function srcText(s) {
    var v = String(s || '');
    if (v === 'live') return '实时查分';
    if (v === 'manual') return '手动录入';
    return v || '—';
  }

  function gamePage(g) {
    var p = g.node.panel || {}, pl = p.player || {};
    var rank = String(pl.rank || '').trim();
    var m = rank.match(/(\d[\d,]*(?:\.\d+)?)/);
    var big = m ? m[1] : (rank || '—');
    var unit = m ? rank.replace(m[1], '').trim() : '';

    var stats = (p.stats || []).slice(0, 4);
    var matches = (p.matches || []).slice(0, 5);
    var tags = (p.highlights || []).slice(0, 5);

    var c1 = '<div class="gvc"><div class="glab">玩家</div>' +
      '<div class="gav">' + esc(pl.avatar || '🎮') + '</div>' +
      '<div class="gnm">' + esc(pl.name || '—') + '</div>' +
      '<div class="gsub">' + esc(pl.sub || '') + '</div>' +
      (pl.level ? '<div class="glv">' + esc(pl.level) + '</div>' : '') + '</div>';

    var c2 = '<div class="gvc"><div class="glab">主评分</div>' +
      '<div class="gnum' + (m ? '' : ' txt') + '">' + esc(big) + '</div>' +
      '<div class="gunit">' + esc(unit || (m ? '' : '段位 / 等级')) + '</div></div>';

    var c3 = '<div class="gvc"><div class="glab">核心数据</div>' +
      (stats.length
        ? '<div class="sgrid">' + stats.map(function (s) {
          return '<div class="si"><span>' + esc(s.label || '') + '</span><b>' + esc(s.value || '—') + '</b></div>';
        }).join('') + '</div>'
        : '<p class="gempty">这一份没带核心数据</p>') + '</div>';

    var c4 = '<div class="gvc"><div class="glab">近期战绩</div>' +
      (matches.length
        ? matches.map(function (mm) {
          return '<div class="mrow"><span>' + esc(mm.main || '') + '</span><b>' + esc(mm.sub || '') + '</b></div>';
        }).join('')
        : '<p class="gempty">这一份没带战绩</p>') + '</div>';

    var c5 = '<div class="gvc"><div class="glab">亮点</div>' +
      (tags.length
        ? '<div class="gtags">' + tags.map(function (t) { return '<span class="tg">' + esc(t.text || '') + '</span>'; }).join('') + '</div>'
        : '<p class="gempty">这一份没带亮点</p>') + '</div>';

    var c6 = '<div class="gvc"><div class="glab">这一份怎么来的</div>' +
      '<div class="metar"><span>最近更新</span><b>' + esc(tsText(g.node.updatedAt) || '—') + '</b></div>' +
      '<div class="metar"><span>首次记录</span><b>' + esc(tsText(g.node.firstAt) || '—') + '</b></div>' +
      '<div class="metar"><span>来源</span><b>' + esc(srcText(g.node.source)) + '</b></div>' +
      (p.tip ? '<p class="gempty" style="margin-top:6px">' + esc(clip(p.tip, 30)) + '</p>' : '') + '</div>';

    return '<div class="gvgrid">' + c1 + c2 + c3 + c4 + c5 + c6 + '</div>';
  }

  function overlayHTML(rep) {
    if (!hasCat(rep.cats, 'games')) return '';
    var list = gameList(rep);
    if (!list.length) return '';
    var pages = list.map(function (g, i) {
      return '<div class="gvp' + (i === 0 ? ' on' : '') + '" data-i="' + i + '">' + gamePage(g) + '</div>';
    }).join('');
    var dots = list.map(function (g, i) {
      return '<button class="gdot' + (i === 0 ? ' on' : '') + '" type="button" data-i="' + i + '">' +
        esc(g.node.label || g.id) + '</button>';
    }).join('');
    return '<div class="gvo" id="gv">' +
      '<div class="gvhd"><b>游戏 rating 详情<em>一游戏一页 · 页页同一套六卡</em></b>' +
      '<span class="gvpos" id="gvPos">1 / ' + list.length + '</span>' +
      '<button class="gvx" id="gvX" type="button" aria-label="关闭">✕</button></div>' +
      '<div class="gvbody">' + pages + '</div>' +
      '<div class="gvft"><button class="gvbtn" id="gvPrev" type="button">‹ 上一个</button>' +
      '<div class="gvdots">' + dots + '</div>' +
      '<button class="gvbtn" id="gvNext" type="button">下一个 ›</button></div></div>';
  }

  var GAME_SCRIPT = [
    '(function(){',
    'var ov=document.getElementById("gv");if(!ov)return;',
    'var pages=[].slice.call(ov.querySelectorAll(".gvp"));',
    'var dots=[].slice.call(ov.querySelectorAll(".gdot"));',
    'var pos=document.getElementById("gvPos");var i=0;',
    'function go(n){if(!pages.length)return;i=Math.max(0,Math.min(pages.length-1,n));',
    'for(var k=0;k<pages.length;k++){pages[k].classList.toggle("on",k===i);}',
    'for(var d=0;d<dots.length;d++){dots[d].classList.toggle("on",d===i);}',
    'if(pos)pos.textContent=(i+1)+" / "+pages.length;',
    'var pv=document.getElementById("gvPrev"),nx=document.getElementById("gvNext");',
    'if(pv)pv.disabled=(i===0);if(nx)nx.disabled=(i===pages.length-1);}',
    'function open(){ov.classList.add("open");document.body.style.overflow="hidden";go(0);}',
    'function close(){ov.classList.remove("open");document.body.style.overflow="";}',
    'var o=document.getElementById("gvOpen");if(o)o.addEventListener("click",open);',
    'var o2=document.getElementById("gvOpenToc");if(o2)o2.addEventListener("click",open);',
    'var x=document.getElementById("gvX");if(x)x.addEventListener("click",close);',
    'var pv=document.getElementById("gvPrev");if(pv)pv.addEventListener("click",function(){go(i-1);});',
    'var nx=document.getElementById("gvNext");if(nx)nx.addEventListener("click",function(){go(i+1);});',
    'for(var d2=0;d2<dots.length;d2++){(function(dt){dt.addEventListener("click",function(){go(+dt.getAttribute("data-i"));});})(dots[d2]);}',
    'document.addEventListener("keydown",function(e){if(!ov.classList.contains("open"))return;',
    'if(e.key==="Escape")close();else if(e.key==="ArrowLeft")go(i-1);else if(e.key==="ArrowRight")go(i+1);});',
    'go(0);',
    '})();'
  ].join('\n');

  /* ---------------- 组装 ---------------- */

  function assemble(list) {
    var toc = [];
    var left = [], right = [], tail = [];
    list.forEach(function (b, i) {
      var no = (i + 1 < 10 ? '0' : '') + (i + 1);
      toc.push('<a href="#s' + (i + 1) + '">' + no + ' ' + esc(b.title) + '</a>');
      var sec = '<section class="block" id="s' + (i + 1) + '"><h2><span class="no">' + no + '</span>' + esc(b.title) +
        (b.src ? ' <span class="src">' + esc(b.src) + '</span>' : '') + '</h2>' + b.inner + '</section>';
      // full = 整幅板块（便签）：不进两列，自己一条占满整行
      // side = 宽屏时归左列还是右列（窄屏回落单列，按列表顺序从上往下，两边一致）
      if (b.full) tail.push(sec); else if (b.side === 'R') right.push(sec); else left.push(sec);
    });
    return { toc: toc, left: left.join(''), right: right.join(''), tail: tail.join('') };
  }

  function kpiHTML(rep) {
    var life = rep.life || {};
    var todos = Array.isArray(life.todos) ? life.todos : [];
    var done = todos.filter(function (t) { return t && t.done; }).length;
    var checkins = Array.isArray(life.checkins) ? life.checkins : [];
    var moods = (life.mood && typeof life.mood === 'object') ? life.mood : {};
    var moodDays = Object.keys(moods).filter(function (k) { return moodOf(life, k); }).length;
    var notes = (life.notes && typeof life.notes === 'object') ? life.notes : {};
    var noteDays = Object.keys(notes).filter(function (k) { return String(notes[k] || '').trim(); }).length;
    var games = hasCat(rep.cats, 'games') ? gameList(rep) : [];

    var start = startOfWindow(), okDays = 0, counted = 0;
    for (var d = start; d <= todayStr(); d = isoAdd(d, 1)) {
      counted++;
      var any = checkins.some(function (c) { return habitCountOn(life, c, d) >= (Number(c.target) || 1); });
      if (any) okDays++;
    }
    var items = [
      [hasCat(rep.cats, 'todo') ? String(todos.length) : '—', hasCat(rep.cats, 'todo') ? '待办 · 完成 ' + done : '待办 · 本版未含'],
      [hasCat(rep.cats, 'mood') ? moodDays + ' 天' : '—', '心情 · ' + WEEKS + ' 周内'],
      [hasCat(rep.cats, 'checkin') && checkins.length ? okDays + '/' + counted : '—', '打卡达标 · ' + WEEKS + ' 周'],
      [hasCat(rep.cats, 'note') ? noteDays + ' 天' : '—', '临时便签 · 有写'],
      [hasCat(rep.cats, 'games') ? String(games.length) + ' 个' : '—', '游戏 · 右上详情']
    ];
    return '<div class="kpis">' + items.map(function (it) {
      return '<div class="kpi"><b>' + esc(it[0]) + '</b><span>' + esc(it[1]) + '</span></div>';
    }).join('') + '</div>';
  }

  function buildHTML(rep) {
    var name = (rep.life && rep.life.nickname) || '未设置';
    // 客户端名：桌面端导出时 source='desktop'，同一套版式只换这个名字（其它逐字一致）
    var brand = rep.meta && rep.meta.source === 'desktop' ? '冉星桌面' : '冉星网页';
    var modeText = rep.mode === 'out'
      ? '外发版 · 含 ' + rep.cats.length + ' 类'
      : '搬运版 · 全部内容' + (rep.purpose === 'device' ? ' · 传输到另一台设备' : ' · 仅存放备份');
    var payload = payloadOf(rep);
    var json = JSON.stringify(payload).replace(/</g, '\\u003c');

    // 目录顺序：待办 → 每日一句 → 习惯打卡 → 心情记录 → 坚持历程 → 临时便签
    // （2026-12-06 改：每日一句与习惯打卡整体提到心情记录前面；便签是整幅板块）
    // 宽屏左右：左＝待办 / 每日一句 / 习惯打卡，右＝心情记录 / 坚持历程（用户要求把这组和心情记录对换）
    var blocks = [];
    function put(b, side) { b.side = side; blocks.push(b); }
    if (hasCat(rep.cats, 'todo')) put(blockTodos(rep), 'L');
    if (hasCat(rep.cats, 'quote')) put(blockQuote(rep), 'L');
    if (hasCat(rep.cats, 'checkin')) put(blockCheckins(rep), 'L');
    if (hasCat(rep.cats, 'mood')) put(blockMood(rep), 'R');
    put(blockJourney(rep), 'R');
    if (hasCat(rep.cats, 'note')) blocks.push(blockNotes(rep));
    var main = assemble(blocks);

    var games = hasCat(rep.cats, 'games') ? gameList(rep) : [];

    var h = '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">' +
      '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">' +
      '<title>冉星报告 · ' + esc(name) + ' · ' + esc(rep.meta.exportedAt.slice(0, 10)) + '</title>' +
      '<style>' + CSS + '</style></head><body>';

    h += '<div class="top"><div class="wrap"><div class="hd">' +
      '<div><h1>冉星报告</h1><p class="sub">' + esc(name) + ' · ' + esc(rep.meta.exportedAt) + '</p></div>' +
      '<div class="hact">' +
      (games.length ? '<button class="gbtn" id="gvOpen" type="button">🎮 游戏 rating 详情<em>' + games.length + '</em></button>' : '') +
      (global.NvArchive && typeof global.NvArchive.helpHTML === 'function'
        ? '<div class="help"><button class="q" aria-label="模型说明">!</button>' + global.NvArchive.helpHTML() + '</div>'
        : '<div class="help"><button class="q" aria-label="模型说明">!</button>' + helpHTML() + '</div>') +
      '</div></div>';

    h += '<div class="chips"><span class="chip hl">' + esc(modeText) + '</span>' +
      '<span class="chip">' + brand + ' v' + esc(rep.meta.appVersion) + '</span>' +
      '<span class="chip">数据 v' + esc(rep.meta.dataVersion || '—') + '</span>' +
      (rep.mode === 'out' && rep.omitted.length ? '<span class="chip">省略 ' + rep.omitted.length + ' 类</span>' : '') +
      '</div>';

    h += kpiHTML(rep);

    h += '<div class="toc">' + main.toc.join('') +
      (games.length ? '<span class="sep">/</span><button id="gvOpenToc" type="button">🎮 游戏详情（另页）</button>' : '') +
      '</div></div></div>';

    h += '<div class="wrap"><div class="flow">';
    h += '<div class="fcol">' + main.left + '</div>';
    h += '<div class="fcol">' + main.right + '</div>';
    h += '</div>';
    if (main.tail) h += '<div class="tail">' + main.tail + '</div>';

    var omittedTxt = rep.omitted.length
      ? '本版省略：' + rep.omitted.map(function (id) {
        var c = CATS.filter(function (x) { return x.id === id; })[0];
        return c ? c.label : id;
      }).join('、') + '。'
      : '本版为全量内容。';
    h += '<div class="ft">' +
      brand + ' <code>v' + esc(rep.meta.appVersion) + '</code> · 数据 <code>v' + esc(rep.meta.dataVersion || '—') +
      '</code> · 导出 <code>' + esc(rep.meta.exportedAt) + '</code><br>' +
      '版式照档案的视图矩阵重排：待办 / 每日一句 / 打卡 / 心情只留视图不罗列原文，游戏 rating 单独成页（右上角进），设置不进报告。' +
      '所有数字都是导出时现算的；游戏板块只保留各游戏最新一份。' + esc(omittedTxt) +
      '不含查分凭证、Token、后端地址与 AI 对话。' +
      '</div>';
    h += '</div>';

    h += overlayHTML(rep);
    h += '<script type="application/json" id="' + DATA_ID + '">' + json + '</script>';
    var hscript = (global.NvArchive && typeof global.NvArchive.HELP_SCRIPT === 'string')
      ? global.NvArchive.HELP_SCRIPT : HELP_SCRIPT;
    h += '<script>' + hscript + '</script>';
    if (games.length) h += '<script>' + GAME_SCRIPT + '</script>';
    h += '</body></html>';
    return h;
  }

  /* ---------------- 导入解析 ---------------- */

  function parse(text) {
    var raw = String(text || '');
    var payload = null;
    var m = raw.match(new RegExp('<script[^>]*id=["\']' + DATA_ID + '["\'][^>]*>([\\s\\S]*?)<\\/script>', 'i'));
    if (m) {
      try { payload = JSON.parse(m[1]); }
      catch (e) { throw new Error('报告里的数据段读不出来，文件可能被改过'); }
    } else {
      var t = raw.trim();
      if (t.charAt(0) === '{') {
        try { payload = JSON.parse(t); } catch (e) { payload = null; }
      }
    }
    if (!payload) {
      if (/<html|<!DOCTYPE/i.test(raw)) throw new Error('这份 HTML 只有展示内容、没有数据段，导不回来');
      throw new Error('认不出这个文件：既不是冉星报告，也不是旧版备份');
    }
    // 旧版 novarise-backup-*.json：整份就是生活数据
    if (!payload.schema && (payload.todos || payload.checkins || payload.mood)) {
      return { kind: 'legacy-life', data: payload, archive: null, meta: { mode: 'move', cats: [], omitted: [] } };
    }
    // 旧版 冉星档案-*.json
    if (payload.schema === 'novarise.archive') {
      return { kind: 'legacy-archive', data: null, archive: payload, meta: { mode: 'move', cats: ['games'], omitted: [] } };
    }
    if (payload.schema !== RPT_SCHEMA) throw new Error('认不出这个文件：schema 不是 ' + RPT_SCHEMA);
    return {
      kind: 'report',
      data: payload.data || null,
      archive: payload.archive || null,
      meta: {
        mode: payload.mode || 'move',
        cats: payload.cats || [],
        omitted: payload.omitted || [],
        appVersion: payload.appVersion || '',
        exportedAt: payload.exportedAt || ''
      }
    };
  }

  /* ---------------- 导出入口 ---------------- */

  function fileName(rep) {
    var d = todayStr();
    var tag = rep.mode === 'out' ? '外发版' : '搬运版';
    return '冉星报告-' + d + '-' + tag + '.html';
  }

  function download(filename, text) {
    var blob = new Blob([text], { type: 'text/html;charset=utf-8' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = filename;
    a.rel = 'noopener';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
  }

  function exportReport(opts) {
    var rep = collect(opts);
    var html = buildHTML(rep);
    download(fileName(rep), html);
    return { rep: rep, html: html };
  }

  /* ---------------- 设置面板：关于 / 导出弹窗 / 导入（R64 / R65 / R67 / R89） ---------------- */

  var uiMode = 'move';
  var uiPurpose = 'backup';
  var ARC_SNAP_PREFIX = 'Novarise_arcsnap_';
  var ARC_SNAP_KEEP = 3;

  function toast(msg) {
    if (typeof global.showToast === 'function') { global.showToast(msg); return; }
    try { console.log('[report]', msg); } catch (e) {}
  }

  function catLabel(id) {
    var hit = CATS.filter(function (c) { return c.id === id; })[0];
    return hit ? hit.label : id;
  }

  function catsOn() {
    var on = [];
    CATS.forEach(function (c) {
      var el = document.querySelector('#rptOutBox .toggle[data-cat="' + c.id + '"]');
      if (!el || el.classList.contains('on')) on.push(c.id);
    });
    return on;
  }

  function renderMode() {
    var note = document.getElementById('rptNote');
    var moveBox = document.getElementById('rptMoveBox');
    var outBox = document.getElementById('rptOutBox');
    if (note) {
      note.textContent = uiMode === 'move'
        ? '搬运版：一份文件装全部内容，换设备或留档用。防护（口令 / 设备白名单）还没做，这一版先只定用途。'
        : '外发版：只打一份给人看的。下面关掉的类整块不出现，数据段里也不带，导回来时会提示缺项。';
    }
    if (moveBox) moveBox.style.display = uiMode === 'move' ? '' : 'none';
    if (outBox) outBox.style.display = uiMode === 'out' ? '' : 'none';
    var segs = document.querySelectorAll('#rptSeg button');
    for (var i = 0; i < segs.length; i++) {
      segs[i].classList.toggle('on', segs[i].getAttribute('data-mode') === uiMode);
    }
  }

  function buildModal() {
    var moveBox = document.getElementById('rptMoveBox');
    if (moveBox && !moveBox.getAttribute('data-built')) {
      moveBox.innerHTML =
        '<p class="rpt-note">用来做什么：</p>' +
        '<div class="rpt-opt">' +
        '<label><input type="radio" name="rptPurpose" value="backup" checked>仅存放备份</label>' +
        '<label class="dis"><input type="radio" name="rptPurpose" value="device" disabled>传输到另一台设备（需配对，未开放）</label>' +
        '</div>' +
        '<p class="rpt-note">导出是一份 .html：浏览器能直接看，导入也认这一份。</p>';
      moveBox.setAttribute('data-built', '1');
      moveBox.addEventListener('change', function (e) {
        if (e.target && e.target.name === 'rptPurpose') uiPurpose = e.target.value;
      });
    }
    var outBox = document.getElementById('rptOutBox');
    if (outBox && !outBox.getAttribute('data-built')) {
      outBox.innerHTML = CATS.map(function (c) {
        return '<div class="rpt-cat"><div class="t"><b>' + esc(c.label) + '</b><span>' + esc(c.desc) + '</span></div>' +
          '<div class="toggle on" data-cat="' + c.id + '"></div></div>';
      }).join('');
      outBox.setAttribute('data-built', '1');
      outBox.addEventListener('click', function (e) {
        var t = e.target && e.target.closest ? e.target.closest('.toggle[data-cat]') : null;
        if (!t) return;
        t.classList.toggle('on');
        var row = t.parentNode;
        if (row && row.classList) row.classList.toggle('off', !t.classList.contains('on'));
      });
    }
    renderMode();
  }

  function openModal() {
    buildModal();
    var ov = document.getElementById('rptOverlay');
    if (ov) ov.classList.add('open');
  }

  function closeModal() {
    var ov = document.getElementById('rptOverlay');
    if (ov) ov.classList.remove('open');
  }

  function arcSnapshot() {
    try {
      var raw = global.localStorage && global.localStorage.getItem(ARC_KEY);
      if (!raw) return;
      var ls = global.localStorage;
      ls.setItem(ARC_SNAP_PREFIX + todayStr(), JSON.stringify({ ts: Date.now(), raw: raw }));
      var keys = [];
      for (var i = 0; i < ls.length; i++) {
        var k = ls.key(i);
        if (k && k.indexOf(ARC_SNAP_PREFIX) === 0) keys.push(k);
      }
      keys.sort();
      keys.slice(0, Math.max(0, keys.length - ARC_SNAP_KEEP)).forEach(function (k) {
        try { ls.removeItem(k); } catch (e) {}
      });
    } catch (e) {}
  }

  /* 【2026.12.07 增（拖入导入）】把报告拖进窗口即导入，像微信拖文件。
     只接管带 Files 的拖拽：页面里拖待办排序用的是 text/plain，不能被这层吃掉。
     拖拽事件用捕获阶段接，防止浏览器把 .html 直接当网页打开。 */
  function bindDropImport() {
    var mask = null, depth = 0;
    function hasFiles(e) {
      var dt = e.dataTransfer;
      if (!dt || !dt.types) return false;
      for (var i = 0; i < dt.types.length; i++) {
        if (dt.types[i] === 'Files') return true;
      }
      return false;
    }
    function ensureMask() {
      if (mask) return mask;
      mask = document.createElement('div');
      mask.className = 'drop-mask';
      // 拖进来时浏览器不给文件名（安全限制），这层只说清要干什么
      mask.innerHTML = '<div class="drop-box">' +
        '<div class="ico">📥</div>' +
        '<div class="t">松开，导入这份报告</div>' +
        '<div class="s">认冉星导出的报告（.html），也认旧版 JSON 与档案<br>导入前会自动留一份快照，可回滚</div>' +
        '</div>';
      document.body.appendChild(mask);
      return mask;
    }
    function show() {
      ensureMask().classList.add('on');
    }
    function hide() {
      depth = 0;
      if (mask) mask.classList.remove('on');
    }
    window.addEventListener('dragenter', function (e) {
      if (!hasFiles(e)) return;
      e.preventDefault();
      depth++;
      show();
    }, true);
    window.addEventListener('dragover', function (e) {
      if (!hasFiles(e)) return;
      e.preventDefault();
      if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
    }, true);
    window.addEventListener('dragleave', function (e) {
      if (!hasFiles(e)) return;
      depth--;
      if (depth <= 0) hide();
    }, true);
    window.addEventListener('drop', function (e) {
      if (!hasFiles(e)) return;
      e.preventDefault();
      e.stopPropagation();
      hide();
      var files = e.dataTransfer && e.dataTransfer.files;
      if (!files || !files.length) return;
      var f = files[0];
      var nm = (f.name || '').toLowerCase();
      if (!/\.(html?|json)$/.test(nm)) {
        toast('这份不是冉星的报告，要 .html 或 .json');
        return;
      }
      if (f.size > 5 * 1024 * 1024) {
        toast('文件偏大（' + Math.round(f.size / 1024) + ' KB），报告一般只有几十 KB');
        return;
      }
      if (files.length > 1) toast('一次导入一份，先用 ' + f.name);
      doImportFile(f);
    }, true);
  }

  function doImportFile(file) {
    if (!file) return;
    var r = new FileReader();
    r.onload = function (ev) {
      var parsed = null;
      try { parsed = parse(String(ev.target.result)); }
      catch (err) {
        toast('导入失败：' + ((err && err.message) || '文件读不出来'));
        return;
      }
      var cats = parsed.meta.cats || [];
      var omitted = parsed.meta.omitted || [];
      var what = [];
      if (parsed.data) what.push('生活数据（' + (cats.length ? cats.map(catLabel).join('、') : '全部') + '）');
      if (parsed.archive) what.push('游戏档案');
      var warn = '';
      if (parsed.meta.mode === 'out') {
        warn = '\n\n注意：这份是外发版，省略了 ' + omitted.length + ' 类（' +
          omitted.map(catLabel).join('、') + '）。导入后这些类的现有内容保持不动，不算完整恢复。';
      }
      if (!global.confirm('将导入：' + (what.join('；') || '文件里的内容') +
        '。\n导入前会自动留一份快照，可回滚。继续？' + warn)) return;

      try { if (global.NvLife && global.NvLife.snapshotNow) global.NvLife.snapshotNow(true); } catch (e) {}
      arcSnapshot();

      var lifeKeys = [];
      if (parsed.data && global.NvLife && global.NvLife.applyImported) {
        lifeKeys = Object.keys(parsed.data).filter(function (k) {
          return k !== 'version' && k !== 'nickname';
        });
        try { global.NvLife.applyImported(parsed.data, lifeKeys); } catch (e) { console.warn('[report] 生活数据导入失败', e); }
      }
      var updated = 0;
      if (parsed.archive && global.NvArchive && global.NvArchive.merge) {
        try { updated = global.NvArchive.merge(parsed.archive) || 0; }
        catch (e) { console.warn('[report] 档案导入失败', e); }
      }
      var msg = [];
      if (lifeKeys.length) msg.push('生活数据 ' + lifeKeys.length + ' 项');
      // 【2026.12.06 增（设置随报告同步）】搬运版会带设置四项，导入后标题栏、
      // 主题色与模块显隐会跟着变，得在提示里说清楚，不然用户以为只是换了数据。
      var setN = parsed.data ? ['avatar', 'themeColor', 'darkMode', 'modules'].filter(function (k) {
        return Object.prototype.hasOwnProperty.call(parsed.data, k);
      }).length : 0;
      if (setN) msg.push('设置 ' + setN + ' 项（主题/头像/模块）');
      if (parsed.archive) msg.push('游戏档案 ' + (updated ? updated + ' 个板块' : '无更新'));
      toast('已导入：' + (msg.join('，') || '没有可写的内容'));
    };
    r.onerror = function () { toast('导入失败：文件读不出来，换一个再试'); };
    r.readAsText(file);
  }

  function fillAbout() {
    var el = document.getElementById('aboutVersion');
    if (!el) return;
    var v = (global.NvLife && global.NvLife.appVersion) || global.NvReport.appVersion;
    var d = (global.NvLife && global.NvLife.dataVersion) || '';
    el.textContent = '冉星 Novarise v' + v + (d ? ' · 数据 v' + d : '');
  }

  global.NvReport = {
    SCHEMA: RPT_SCHEMA,
    VERSION: RPT_VERSION,
    DATA_ID: DATA_ID,
    CATS: CATS,
    appVersion: (global.NvLife && global.NvLife.appVersion) || APP_V,
    collect: collect,
    buildHTML: buildHTML,
    payloadOf: payloadOf,
    parse: parse,
    fileName: fileName,
    exportReport: exportReport,
    // 给 node 侧自检与样板用：直接把外部数据灌进来，不碰浏览器存储
    collectFrom: function (life, arc, opts) {
      var o = opts || {};
      var mode = o.mode === 'out' ? 'out' : 'move';
      var cats = Array.isArray(o.cats) && o.cats.length ? o.cats.slice() : CATS.map(function (c) { return c.id; });
      return {
        mode: mode,
        purpose: o.purpose === 'device' ? 'device' : 'backup',
        cats: cats,
        omitted: CATS.map(function (c) { return c.id; }).filter(function (id) { return cats.indexOf(id) < 0; }),
        life: life || {},
        archive: arc || null,
        meta: {
          appVersion: o.appVersion || APP_V,
          dataVersion: (life && life.version) || '2.4.12',
          exportedAt: o.exportedAt || nowStr(),
          source: o.source || 'web'
        }
      };
    }
  };

  /* ---------------- 事件绑定 ---------------- */

  document.addEventListener('DOMContentLoaded', function () {
    fillAbout();

    var ex = document.getElementById('exportReportBtn');
    if (ex) ex.addEventListener('click', openModal);

    var seg = document.getElementById('rptSeg');
    if (seg) seg.addEventListener('click', function (e) {
      var b = e.target && e.target.closest ? e.target.closest('button[data-mode]') : null;
      if (!b) return;
      uiMode = b.getAttribute('data-mode');
      renderMode();
    });

    var close = document.getElementById('rptClose');
    if (close) close.addEventListener('click', closeModal);
    var cancel = document.getElementById('rptCancel');
    if (cancel) cancel.addEventListener('click', closeModal);
    var ov = document.getElementById('rptOverlay');
    if (ov) ov.addEventListener('click', function (e) {
      if (e.target === ov) closeModal();
    });

    var doBtn = document.getElementById('rptDo');
    if (doBtn) doBtn.addEventListener('click', function () {
      var opts = { mode: uiMode, purpose: uiPurpose, cats: catsOn() };
      if (uiMode === 'out' && !opts.cats.length) { toast('外发版至少留一类，不然后面什么都没有'); return; }
      try {
        var out = exportReport(opts);
        closeModal();
        toast('已导出 ' + fileName(out.rep) + '（' + (uiMode === 'out' ? '外发版 ' + opts.cats.length + ' 类' : '搬运版·全部') + '）');
      } catch (err) {
        console.warn('[report] 导出失败', err);
        toast('导出失败：' + ((err && err.message) || '浏览器拦了下载'));
      }
    });

    var imp = document.getElementById('importReportFile');
    if (imp) imp.addEventListener('change', function (e) {
      var f = e.target.files && e.target.files[0];
      try { doImportFile(f); } finally { e.target.value = ''; }
    });

    // 【2026.12.07 增（拖入导入）】按钮之外，拖进窗口也能导
    bindDropImport();

    var more = document.getElementById('aboutMoreBtn');
    if (more) more.addEventListener('click', function () {
      var p = document.getElementById('aboutIntro');
      if (p) p.style.display = (p.style.display === 'none' || !p.style.display) ? 'block' : 'none';
    });
  });

})(typeof window !== 'undefined' ? window : globalThis);
