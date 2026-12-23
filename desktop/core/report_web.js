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
  // 【2026.12.16 新增】签名段：签的是数据段的规范化串，不是页面上的字（改版面不影响验签）
  var SIGN_ID = 'nv-report-sign';
  // 【2026.12.16 新增】信封段：搬运版全量数据在里面，正文段只是投影（便签原文/心情备注已清空）
  var ENV_ID = 'nv-report-env';
  // 【2026.12.16 增（方案 15.3）】设备清单段：与桌面 core\report_html.py 的 DEV_ID 同名
  var DEV_ID = 'nv-report-dev';
  var LIFE_KEY = 'Novarise_data';
  var ARC_KEY = 'novarise_archive_v1';
  var WD_CN = ['一', '二', '三', '四', '五', '六', '日'];
  var WEEKS = 6;                       // 心情热力 / 打卡链条统一看最近 6 周（42 天，够覆盖一个月又不会拉长）
  var APP_V = '2.8.28';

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

  /* 【2026.12.18 改】次数口径统一到 core/dayfacts.js：页面和报告读同一份逻辑，
     别再各留一份副本——原来这里和 app.js 各写一遍，改一边就分裂。
     兜底分支只应付「dayfacts 没加载」这种不该发生的顺序错误，宁可退化成旧算法也不让报告空白。 */
  function habitCountOn(life, c, day) {
    if (global.NvDayFacts) return global.NvDayFacts.countOn(life, c, day);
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
      // 【2026.12.18 增】按天标的情况要跟着走，否则换设备、导一次报告就全丢
      //（原来这里漏了它，功能做了但搬不走）。
      out.checkinNote = (life && life.checkinNote) || {};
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
    /* 【2026.12.18 增】「情况」一行：日子 + 情况词，小胶囊；正文只写实况，不写「补记/补做」 */
    '.notes-row{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-top:8px;font-size:10.5px}',
    '.notes-row .npill{background:#f4f7fb;border:1px solid #e9eff6;border-radius:999px;padding:1px 8px;color:#5b6b7c;font-variant-numeric:tabular-nums}',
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

    // 【2026.12.18 增】「情况」进正文：只写日子 + 实况，不写「补记 / 补做」这类纯操作词。
    // 用户要求：事后补的那条记录也要进报告，但报告里不能看出是补的。
    var NOTE_PLAIN_HIDE = { '补记': 1, '补做': 1 };
    var noteMap = life.checkinNote || {};
    var noteList = Object.keys(noteMap).filter(function (d) {
      var k = String((noteMap[d] || {}).kind || '').trim();
      return !!k && !NOTE_PLAIN_HIDE[k] && d <= today;
    }).sort().slice(-6).reverse();
    var noteHTML = noteList.length
      ? '<div class="notes-row"><span class="muted">情况</span>' + noteList.map(function (d) {
          return '<span class="npill">' + mdOf(d) + ' ' + esc(String((noteMap[d] || {}).kind).trim()) + '</span>';
        }).join('') + '</div>'
      : '';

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
      noteHTML +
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

  /* ---------------- 签名段（2026.12.16 第一步：规范化 + 签名 + 结构自检） ----------------
     只做三件事，做成什么样就停在哪：
       1. 数据段按 JCS 规范化，签这个串（NvCanonical + NvSign，见两个 core 文件）；
       2. 签名单独成一段，页面渲染区怎么改都不影响验签；
       3. 导出前自检：数据段恰好一个、能原样读回来、规范化串一致、签名自己验得过。
     不做：口令加密、信封、恢复码（用户说过分两步走，这些放第二步）。 */

  function signJSON(sig) {
    return JSON.stringify(sig).replace(/</g, '\\u003c');
  }

  function countOcc(hay, needle) { return String(hay).split(needle).length - 1; }

  function canonOf(payload) {
    if (!global.NvCanonical) throw new Error('这一端没有规范化层（core/canonical.js 没加载）');
    return global.NvCanonical.canonicalize(payload);
  }

  // 结构自检：不看签名，先看数据段本身像不像一份冉星报告
  function selfCheckPayload(payload) {
    var bad = [];
    if (!payload || typeof payload !== 'object' || Array.isArray(payload)) return ['数据段不是对象'];
    if (payload.schema !== RPT_SCHEMA) bad.push('schema 是 ' + String(payload.schema) + '，不是 ' + RPT_SCHEMA);
    var d = payload.data;
    if (d !== undefined && d !== null && (typeof d !== 'object' || Array.isArray(d))) bad.push('data 不是对象');
    d = d || {};
    ['todos', 'checkins'].forEach(function (k) {
      if (d[k] === undefined) return;
      if (!Array.isArray(d[k])) { bad.push(k + ' 不是数组'); return; }
      d[k].forEach(function (it, i) {
        if (!it || typeof it !== 'object' || Array.isArray(it)) { bad.push(k + '[' + i + '] 不是对象'); return; }
        if (it.date !== undefined && !/^\d{4}-\d{2}-\d{2}$/.test(String(it.date))) bad.push(k + '[' + i + '].date 不是 YYYY-MM-DD');
      });
    });
    if (d.notes !== undefined && (typeof d.notes !== 'object' || Array.isArray(d.notes))) bad.push('notes 不是按日期存的键值对');
    return bad;
  }

  // 导出前自检：读回来的数据段必须与写进去的一字不差，签名必须自己验得过
  function checkBuilt(html, rep, sig, env, dev) {
    var bad = [];
    if (countOcc(html, 'id="' + DATA_ID + '"') !== 1) bad.push('数据段不是恰好一个');
    if (sig && countOcc(html, 'id="' + SIGN_ID + '"') !== 1) bad.push('签名段不是恰好一个');
    if (!sig && countOcc(html, 'id="' + SIGN_ID + '"') !== 0) bad.push('没签却写了签名段');
    if (env && countOcc(html, 'id="' + ENV_ID + '"') !== 1) bad.push('信封段不是恰好一个');
    if (!env && countOcc(html, 'id="' + ENV_ID + '"') !== 0) bad.push('没信封却写了信封段');
    // 【2026.12.16 增（方案 15.3）】清单段必须恰好一个，且必须在签名范围内
    if (dev && countOcc(html, 'id="' + DEV_ID + '"') !== 1) bad.push('设备清单段不是恰好一个');
    if (!dev && countOcc(html, 'id="' + DEV_ID + '"') !== 0) bad.push('没清单却写了清单段');
    if (dev && String((sig || {}).scope || '').indexOf('dev') < 0) bad.push('设备清单不在签名范围内（只盖了数据段）');
    if (env && !((env.k || {}).b)) bad.push('信封里没有恢复码那段，换机就打不开了');

    var m = html.match(new RegExp('<script[^>]*id=["\']' + DATA_ID + '["\'][^>]*>([\\s\\S]*?)<\\/script>', 'i'));
    if (!m) { bad.push('数据段没找到'); return Promise.resolve(bad); }
    var back = null;
    try { back = JSON.parse(m[1]); } catch (e) { bad.push('数据段读不回来：' + e.message); return Promise.resolve(bad); }

    if (env && !sig) bad.push('有信封却没有签名，信封不在签名范围内');
    if (env && sig && String(sig.scope || '').indexOf('env') < 0) bad.push('信封不在签名范围内（签名只盖了数据段）');

    var fullCanon, signCanon, canonWrote, canonBack;
    try {
      // 签的对象可能含信封与清单；写进正文的数据段永远只是数据段本身（有信封时是投影）。
      // 2026.12.16 修：别拿「签名对象」的规范化串去比数据段，两者在带清单时本来就不等。
      signCanon = canonOf(signTarget(payloadOf(rep), env, dev));
      fullCanon = canonOf(payloadOf(rep));
      canonWrote = env ? canonOf(previewPayload(payloadOf(rep))) : fullCanon;
      canonBack = canonOf(back);
    } catch (e) { bad.push('规范化失败：' + e.message); return Promise.resolve(bad); }
    if (canonWrote !== canonBack) bad.push('写进去的数据段读回来对不上（规范化串不一致）');

    var sc = selfCheckPayload(back);
    if (sc.length) bad.push('结构 ' + sc.length + ' 处异常：' + sc.slice(0, 3).join('；'));

    if (!sig) return Promise.resolve(bad);
    if (!global.NvSign) { bad.push('没有签名层，验不了自己写的签名'); return Promise.resolve(bad); }
    return global.NvSign.verifyText(signCanon, sig.sig, sig.pub).then(function (ok) {
      if (!ok) bad.push('自己写的签名自己验不过');
      return bad;
    }, function (e) {
      bad.push('验签抛错：' + e.message);
      return bad;
    });
  }

  /* 报告里的签名状态：ok / nosig / bad，外加一句给人看的话
   * 2026.12.16 改（C2-3）：签名可能盖的是「数据段 + 信封」，所以要把信封段传进来；
   * 签名说含信封而没有信封，就等于被人拆过，直接判 bad。 */
  function sigState(parsed, env, dev) {
    if (!parsed.sig) {
      return Promise.resolve({
        state: 'nosig',
        text: '来源未验证：这份没有签名段（旧版导出，或导出时本机拿不到能长期存的密钥）'
      });
    }
    if (parsed.sig.broken) return Promise.resolve({ state: 'bad', text: '签名段读不出来，文件八成被改过' });
    if (!global.NvSign || !parsed.payload) {
      return Promise.resolve({ state: 'nosig', text: '这一端没法验签，来源未验证' });
    }
    var scope = String(parsed.sig.scope || '');
    var scoped = scope.indexOf('env') >= 0;
    var devScoped = scope.indexOf('dev') >= 0;
    if (scoped && !env) {
      return Promise.resolve({
        state: 'bad',
        text: '信封段不见了，但这台的签名写的是「数据段 + 信封' +
          (devScoped ? ' + 设备清单' : '') + '」——这份被拆过，不能认'
      });
    }
    if (devScoped && !dev) {
      return Promise.resolve({
        state: 'bad',
        text: '设备清单不见了，但这台的签名写的是「含设备清单」——这份被拆过，不能认'
      });
    }
    var canon;
    try { canon = canonOf(signTarget(parsed.payload, scoped ? env : null, devScoped ? dev : null)); }
    catch (e) { return Promise.resolve({ state: 'bad', text: '数据段结构异常，连规范化都做不了：' + e.message }); }
    return global.NvSign.verifyText(canon, parsed.sig.sig, parsed.sig.pub).then(function (ok) {
      if (ok) {
        var when = String(parsed.sig.signedAt || '').slice(0, 16).replace('T', ' ');
        return {
          state: 'ok',
          text: '签名校验通过' +
            (when ? ' · ' + when : '') + ' · ' + String(parsed.sig.alg || '') +
            (devScoped ? ' · 设备清单在签名范围内' : '') +
            (parsed.sig.ephemeral
              ? '\n（签名机用的是临时密钥：这台机器每次都换一把，内容没被改能证明，"是谁签的"靠它认不了）'
              : '')
        };
      }
      return {
        state: 'bad',
        text: '签名校验不通过：数据段和签名对不上 —— 内容被改过，或者签名机不是这台机器认得的'
      };
    }, function (e) {
      return { state: 'bad', text: '验签抛错：' + e.message };
    });
  }

  // 搬运版正文那一块说明（正文里没有任何数据，能说的只有怎么导回去）
  function stubNoteHTML() {
    return '<div class="kpis"><div class="kpi" style="flex:1 1 100%;padding:13px 16px">' +
      '<b style="font-size:14px;font-weight:600;color:#16354d">这份是搬运版：正文不含任何数据</b>' +
      '<span style="display:block;margin-top:6px;font-size:12.5px;line-height:1.75;color:#5b6b7f">' +
      '要拿回内容，在冉星设置面板点「导入」选这个文件：<br>' +
      '① 同一台机器（有本机钥匙）→ 直接还原，不问你；<br>' +
      '② 换设备 / 换账户 → 输入恢复码或明钥，输对即把该设备记为已授权，之后正常导入；<br>' +
      '③ 被本机标成「永不信任」（拉黑）的设备 → 输入什么都不收，名单在那台机器上，不随文件走。<br>' +
      '给人看的是外发版；搬运版只给冉星导入。' +
      '</span></div></div>';
  }

  function buildHTML(rep, sig, env, dev) {
    // 有信封（搬运版）：正文只留封面，任何数据字段都不进明文，全量在 env 里。
    var isStub = !!env || !!rep.stub;
    if (isStub) rep = previewRep(rep);
    var name = (rep.life && rep.life.nickname) || '未设置';
    // 客户端名：桌面端导出时 source='desktop'，同一套版式只换这个名字（其它逐字一致）
    var brand = rep.meta && rep.meta.source === 'desktop' ? '冉星桌面' : '冉星网页';
    var modeText = rep.mode === 'out'
      ? '外发版 · 含 ' + rep.cats.length + ' 类'
      : (isStub ? '搬运版 · 加密，只给冉星导入'
        : '搬运版 · 全部内容' + (rep.purpose === 'device' ? ' · 传输到另一台设备' : ' · 仅存放备份'));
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
      (sig
        ? '<span class="chip">签名' +
          (sig.ephemeral ? ' · 临时' : '') + '</span>'
        : '<span class="chip">未签名</span>') +
      (rep.mode === 'out' && rep.omitted.length ? '<span class="chip">省略 ' + rep.omitted.length + ' 类</span>' : '') +
      '</div>';

    h += (isStub ? stubNoteHTML() : kpiHTML(rep));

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
    var bodyNote = isStub
      ? '这是加密搬运版：正文只有封面，全量封在信封段里，明文的正文段一个数据字段都没有。' +
        '用本机钥匙或恢复码在冉星里导入才解得开；外发版才是给人看的。'
      : '版式照档案的视图矩阵重排：待办 / 每日一句 / 打卡 / 心情只留视图不罗列原文，游戏 rating 单独成页（右上角进），设置不进报告。' +
        '所有数字都是导出时现算的；游戏板块只保留各游戏最新一份。' + esc(omittedTxt);
    h += '<div class="ft">' +
      brand + ' <code>v' + esc(rep.meta.appVersion) + '</code> · 数据 <code>v' + esc(rep.meta.dataVersion || '—') +
      '</code> · 导出 <code>' + esc(rep.meta.exportedAt) + '</code><br>' +
      bodyNote +
      '不含查分凭证、Token、后端地址与 AI 对话。' +
      '</div>';
    h += '</div>';

    h += overlayHTML(rep);
    h += '<script type="application/json" id="' + DATA_ID + '">' + json + '</script>';
    if (env) {
      h += '<script type="application/json" id="' + ENV_ID + '">' +
        JSON.stringify(env).replace(/</g, '\\u003c') + '</script>';
    }
    // 【2026.12.16 增（方案 15.3）】设备清单单独一段，与数据段同级，随报告一起签
    if (dev) {
      h += '<script type="application/json" id="' + DEV_ID + '">' +
        JSON.stringify(dev).replace(/</g, '\\u003c') + '</script>';
    }
    if (sig) {
      h += '<script type="application/json" id="' + SIGN_ID + '">' +
        signJSON(sig) + '</script>';
    }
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
    // 有信封段 = 加密搬运版：正文只是投影，绝不能当全量导进来（会把便签原文、心情备注清空）
    if (new RegExp('id=["\']' + ENV_ID + '["\']').test(raw)) {
      // 2026.12.16 改：导入入口现在会先问恢复码再解信封，正常不会走到这里；
      // 这句留给「直接把报告当网页看」或绕过导入入口的情况，说清怎么正确处理。
      throw new Error('这份是加密搬运版：正文只有封面，全量封在信封里，这里打不开。' +
        '请在设置面板点「导入」选中它（会问本机钥匙或恢复码），别当普通网页打开');
    }
    var payload = null;
    // 签名段先单独抓出来：数据段坏没坏不影响先看签名在不在
    var sig = null;
    var sm = raw.match(new RegExp('<script[^>]*id=["\']' + SIGN_ID + '["\'][^>]*>([\\s\\S]*?)<\\/script>', 'i'));
    if (sm) {
      try { sig = JSON.parse(sm[1]); } catch (e) { sig = { broken: true }; }
    }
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
      return { kind: 'legacy-life', data: payload, archive: null, sig: null, payload: payload, meta: { mode: 'move', cats: [], omitted: [] } };
    }
    // 旧版 冉星档案-*.json
    if (payload.schema === 'novarise.archive') {
      return { kind: 'legacy-archive', data: null, archive: payload, sig: null, payload: payload, meta: { mode: 'move', cats: ['games'], omitted: [] } };
    }
    if (payload.schema !== RPT_SCHEMA) throw new Error('认不出这个文件：schema 不是 ' + RPT_SCHEMA);
    return {
      kind: 'report',
      data: payload.data || null,
      archive: payload.archive || null,
      sig: sig,
      payload: payload,          // 验签要的是整份数据段的规范化串，不是拆出来的 data
      meta: {
        mode: payload.mode || 'move',
        cats: payload.cats || [],
        omitted: payload.omitted || [],
        appVersion: payload.appVersion || '',
        exportedAt: payload.exportedAt || ''
      }
    };
  }

  /* ---------------- 信封（2026.12.16 新增，C1-3 恢复码） ----------------
     搬运版把全量数据封在 #nv-report-env：正文只是投影，便签原文与心情备注在信封里。
     A 段是本机钥匙（桌面端才有），B 段是恢复码。网页端没有本机钥匙，只能靠码。
     与桌面端同一套参数：AES-GCM(A256) + AES-KW + HKDF-SHA256(info=novarise-envelope-v1)。 */

  function readEnvBlock(text) {
    var m = String(text || '').match(new RegExp('<script[^>]*id=["\']' + ENV_ID + '["\'][^>]*>([\\s\\S]*?)<\\/script>', 'i'));
    if (!m) return null;
    try { return JSON.parse(m[1]); }
    catch (e) { throw new Error('信封段读不出来，文件可能被改过'); }
  }

  function b64ToBytes(s) {
    var t = String(s || '').replace(/-/g, '+').replace(/_/g, '/');
    while (t.length % 4) t += '=';
    if (typeof Buffer !== 'undefined') return new Uint8Array(Buffer.from(t, 'base64'));
    var bin = global.atob ? global.atob(t) : '';
    var out = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  function normCode(code) {
    return String(code || '').replace(/[^0-9A-Za-z]/g, '').toUpperCase();
  }

  /* ---------------- 网页端自己的恢复码（C1-3：各端自管） ----------------
     桌面端把码存 recover.json（DPAPI 加密）；网页端存 localStorage，只在这个浏览器里有效。
     码本身要留着：每导出一次就要拿它封信封 B 段。界面上只显示指纹。 */

  var CODE_KEY = 'Novarise_recover_code';
  var CODEFP_KEY = 'Novarise_recover_fp';
  var CODE_ABC = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789';

  function localGet(k) {
    try { return String(global.localStorage.getItem(k) || ''); } catch (e) { return ''; }
  }

  function localSet(k, v) {
    try { global.localStorage.setItem(k, String(v)); } catch (e) {}
  }

  /* ---------- 本机信封钥匙（2026-12-21 增，R222 步骤 1） ----------
   * 桌面端 A 段的钥匙是 DPAPI 存盘的 32 字节 KEK；网页端没有文件系统，
   * 于是把 AES-KW 密钥生成成「不可导出」（extractable:false）放进 IndexedDB：
   * JS 拿不到裸字节，只能拿它去 wrap/unwrap，被 XSS 抄走也只是一把不会外流的句柄。
   * 作用只有一个：同一浏览器再打开自己导出的搬运版，免输码。
   * 浏览器不给 IndexedDB（node 自检、隐私模式）时就返回 null，A 段留空，一切照旧。 */
  var KEK_DB = 'Novarise_keys';
  var KEK_STORE = 'kek';
  var KEK_ID = 'report-kek';

  function idbOpen() {
    return new Promise(function (resolve, reject) {
      var f = global.indexedDB;
      if (!f || typeof f.open !== 'function') { resolve(null); return; }
      var req;
      try { req = f.open(KEK_DB, 1); } catch (e) { resolve(null); return; }
      req.onupgradeneeded = function (e) {
        var db = (e && e.target && e.target.result) || req.result;
        try {
          if (!db.objectStoreNames.contains(KEK_STORE)) db.createObjectStore(KEK_STORE);
        } catch (err) {}
      };
      req.onsuccess = function () { resolve(req.result); };
      req.onerror = function () { resolve(null); };
      req.onblocked = function () { resolve(null); };
    });
  }

  function idbGet(db, key) {
    return new Promise(function (resolve) {
      try {
        var tx = db.transaction(KEK_STORE, 'readonly');
        var r = tx.objectStore(KEK_STORE).get(key);
        r.onsuccess = function () { resolve(r.result || null); };
        r.onerror = function () { resolve(null); };
      } catch (e) { resolve(null); }
    });
  }

  function idbPut(db, key, val) {
    return new Promise(function (resolve) {
      try {
        var tx = db.transaction(KEK_STORE, 'readwrite');
        tx.objectStore(KEK_STORE).put(val, key);
        tx.oncomplete = function () { resolve(true); };
        tx.onerror = function () { resolve(false); };
      } catch (e) { resolve(false); }
    });
  }

  // 有就用、没有就生成一把并留下；拿不到 IndexedDB 返回 null（不影响导出）
  function localKekGet() {
    var sub = global.crypto && global.crypto.subtle;
    if (!sub) return Promise.resolve(null);
    return idbOpen().then(function (db) {
      if (!db) return null;
      return idbGet(db, KEK_ID).then(function (hit) {
        if (hit) return hit;
        return sub.generateKey({ name: 'AES-KW', length: 256 }, false, ['wrapKey', 'unwrapKey'])
          .then(function (k) { return idbPut(db, KEK_ID, k).then(function () { return k; }); },
                function () { return null; });
      });
    });
  }

  /* 码历史（R222 步骤 2）：重设只换当前码，旧码留在历史里，自己开旧文件不用靠记忆。
     每条只存码本身与指纹、时间；上限 5 条，超出丢最老的。 */
  var CODE_HIST_KEY = 'Novarise_recover_hist';
  var CODE_HIST_MAX = 5;

  function codeHistLoad() {
    var raw = localGet(CODE_HIST_KEY), obj = null;
    try { obj = raw ? JSON.parse(raw) : null; } catch (e) { obj = null; }
    return (obj && obj.codes instanceof Array) ? obj.codes : [];
  }

  function codeHistPush(code, fp, note) {
    var list = codeHistLoad();
    var n = normCode(code);
    if (!n) return;
    list = list.filter(function (x) { return normCode(x.code) !== n; });
    list.unshift({ code: n, fp: fp || '', made: trustNow(), note: note || '' });
    if (list.length > CODE_HIST_MAX) list = list.slice(0, CODE_HIST_MAX);
    try { localSet(CODE_HIST_KEY, JSON.stringify({ codes: list, v: 1 })); } catch (e) {}
  }

  // 当前码 + 历史码，供导入时自动试（先去重）
  function codeCandidates() {
    var out = [], seen = {};
    var cur = normCode(localGet(CODE_KEY));
    if (cur) { out.push(cur); seen[cur] = 1; }
    codeHistLoad().forEach(function (x) {
      var n = normCode(x.code);
      if (n && !seen[n]) { out.push(n); seen[n] = 1; }
    });
    return out;
  }

  /* ---------- 本机信任列表（2026.12.16 增，C2-1 / C2-2 网页端） ----------
   * 与桌面 trustlist.json 一一对应的三态：known 认过 / stranger 陌生 / denied 永不信任。
   * 只存公钥指纹、名字、时间，没有任何私钥材料，所以明文放 localStorage；
   * 被改也无所谓——签名照样要过 ECDSA，验签仍是那道门。上限 16 台，按最近使用淘汰。 */
  var TRUST_KEY = 'Novarise_trust';
  var TRUST_MAX = 16;

  function trustNow() {
    var d = new Date();
    function p(n) { return (n < 10 ? '0' : '') + n; }
    return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate()) + 'T' +
      p(d.getHours()) + ':' + p(d.getMinutes()) + ':' + p(d.getSeconds());
  }

  function trustLoad() {
    var raw = localGet(TRUST_KEY);
    var obj = null;
    try { obj = raw ? JSON.parse(raw) : null; } catch (e) { obj = null; }
    if (!obj || typeof obj !== 'object' || typeof obj.devices !== 'object' || !obj.devices) {
      obj = { v: 1, devices: {} };
    }
    return obj;
  }

  function trustSave(obj) {
    // 超上限就淘汰最久没用的；本机自己那条不淘汰
    var keys = Object.keys(obj.devices);
    if (keys.length > TRUST_MAX) {
      var others = keys.filter(function (k) { return !obj.devices[k].self; });
      others.sort(function (a, b) {
        return String(obj.devices[a].used || '').localeCompare(String(obj.devices[b].used || ''));
      });
      others.slice(0, Math.max(0, keys.length - TRUST_MAX)).forEach(function (k) {
        delete obj.devices[k];
      });
    }
    localSet(TRUST_KEY, JSON.stringify(obj));
  }

  function trustState(fp) {
    var key = String(fp || '').toUpperCase();
    if (!key) return { state: 'stranger', rec: null };
    var rec = trustLoad().devices[key] || null;
    if (!rec) return { state: 'stranger', rec: null };
    if (rec.deny) return { state: 'denied', rec: rec };
    return { state: 'known', rec: rec };
  }

  function trustTouch(fp, name, isSelf, meta) {
    var key = String(fp || '').toUpperCase();
    if (!key) return;
    var obj = trustLoad();
    var rec = obj.devices[key] || {};
    rec.fp = key;
    rec.name = String(name || rec.name || '一台设备');
    rec.used = trustNow();
    rec.deny = false;
    if (!rec.added) rec.added = rec.used;
    if (isSelf) rec.self = true;
    // 【2026.12.16 增（方案 15.2 / 表 22）】平台上屏、引荐来源留一层，供清单与列表复用
    if (meta && meta.platform) rec.platform = String(meta.platform);
    if (meta && meta.by) rec.by = String(meta.by);
    if (meta && meta.keepName === false && meta.name) rec.name = String(meta.name);
    obj.devices[key] = rec;
    trustSave(obj);
  }

  /* ---------- 设备身份与报告里的清单（2026.12.16 增，方案 15.2 / 15.3 / 表 22） ----------
   * 每台设备第一次导出时给个名字，默认「形态-平台」（网页-Windows / 网页-Android…）；
   * 名字进签名范围，改一个字节就验不过。清单只列已信任设备、不含永不信任，
   * 导出端自己排第一并标 role=export，最多 16 台，按最近使用淘汰。 */
  function devIdOf(fp) { return String(fp || '').toUpperCase().slice(0, 8); }

  function webOsTag() {
    var ua = String((global.navigator && global.navigator.userAgent) || '');
    if (/Android/i.test(ua)) return 'Android';
    if (/iPhone|iPad|iPod/i.test(ua)) return 'iOS';
    if (/Mac OS X|Macintosh/i.test(ua)) return 'Mac';
    if (/Windows/i.test(ua)) return 'Windows';
    if (/Linux/i.test(ua)) return 'Linux';
    return '未知';
  }

  function webSelfName() { return '网页-' + webOsTag(); }

  // 与桌面 core\trust.py 的 listing() 同一口径
  function trustListRows() {
    var obj = trustLoad();
    var keys = Object.keys(obj.devices);
    var rows = keys.filter(function (k) { return !(obj.devices[k] || {}).deny; }).map(function (k) {
      var r = obj.devices[k] || {};
      return {
        id: devIdOf(r.fp || k),
        name: String(r.name || '未命名设备'),
        platform: String(r.platform || ''),
        first_seen: String(r.added || ''),
        endorsed_by: String(r.by || '本机'),
        last_seen: String(r.used || ''),
        role: r.self ? 'export' : 'known',
        _self: !!r.self
      };
    });
    rows.sort(function (a, b) {
      if (a._self !== b._self) return a._self ? -1 : 1;
      return String(b.last_seen || '').localeCompare(String(a.last_seen || ''));
    });
    return rows.slice(0, TRUST_MAX).map(function (r) { delete r._self; return r; });
  }

  // 本机这一段：第一次导出时才起名，之后一直用那个名字（改名走设置页）
  function webDeviceBlock(fp) {
    var key = String(fp || '').toUpperCase();
    if (!key) return null;
    var obj = trustLoad();
    var rec = obj.devices[key] || {};
    if (!rec.self) {
      rec.fp = key;
      rec.name = String(rec.name || webSelfName());
      rec.platform = String(rec.platform || '网页');
      rec.added = rec.added || trustNow();
      rec.by = rec.by || '本机';
      rec.self = true;
    }
    rec.used = trustNow();
    obj.devices[key] = rec;
    trustSave(obj);
    var me = {
      id: devIdOf(key),
      name: String(rec.name || webSelfName()),
      platform: String(rec.platform || '网页'),
      first_seen: String(rec.added || ''),
      endorsed_by: String(rec.by || '本机'),
      last_seen: String(rec.used || ''),
      role: 'export'
    };
    var others = trustListRows().filter(function (r) { return r.id !== me.id; });
    return { v: 1, max: TRUST_MAX, self: me, list: [me].concat(others) };
  }

  function readDevBlock(text) {
    var m = String(text || '').match(new RegExp('<script[^>]*id=["\']' + DEV_ID + '["\'][^>]*>([\\s\\S]*?)<\\/script>', 'i'));
    if (!m) return null;
    try {
      var obj = JSON.parse(m[1]);
      return (obj && obj.self && typeof obj.self === 'object') ? obj : null;
    } catch (e) { return null; }
  }

  // 只读签名段的指纹（2026.12.21 增，R216）：拉黑的设备要在问钥匙之前就挡掉，
  // 不然人家输一遍码才知道被拒。读不到返回空串。
  function readSigFp(text) {
    var m = String(text || '').match(new RegExp('<script[^>]*id=["\']' + SIGN_ID + '["\'][^>]*>([\\s\\S]*?)<\\/script>', 'i'));
    if (!m) return '';
    try {
      var obj = JSON.parse(m[1]);
      return String((obj && obj.fp) || '').toUpperCase();
    } catch (e) { return ''; }
  }

  function trustDeny(fp, name) {
    var key = String(fp || '').toUpperCase();
    if (!key) return;
    var obj = trustLoad();
    var rec = obj.devices[key] || { fp: key, added: trustNow() };
    rec.name = String(name || rec.name || '一台设备');
    rec.deny = true;
    rec.used = trustNow();
    obj.devices[key] = rec;
    trustSave(obj);
  }

  function trustRemove(fp) {
    var key = String(fp || '').toUpperCase();
    var obj = trustLoad();
    if (!obj.devices[key]) return;
    delete obj.devices[key];
    trustSave(obj);
  }

  function trustRename(fp, name) {
    var key = String(fp || '').toUpperCase();
    var obj = trustLoad();
    var rec = obj.devices[key];
    if (!rec) return;
    rec.name = String(name || rec.name || '');
    rec.used = trustNow();
    trustSave(obj);
  }

  function trustLabel(rec) {
    rec = rec || {};
    var name = String(rec.name || '').trim();
    return name || '未知设备';
  }

  /* ---------- 引荐入伙（2026.12.19 增，方案 V7 表 23 第三行 / 15.4） ----------
   * 与桌面 core\invite.py 同一套 token：请求码 NVJOIN1-… / 凭证 NVINV1-…，
   * 签的字段一模一样（t/v/pub/fp/name/platform/by/byFp/at/exp），跨端可互通。
   * 凭证 30 天有效；签发方若在本机名单里被标「永不信任」，一律不接。 */
  var INV_JOIN = 'NVJOIN1-';
  var INV_INV = 'NVINV1-';
  var INV_DAYS = 30;

  function invB64u(text) {
    var bytes = new TextEncoder().encode(String(text));
    var bin = '';
    for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return global.btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }

  function invUnb64u(str) {
    var s = String(str || '').replace(/-/g, '+').replace(/_/g, '/');
    var pad = (4 - s.length % 4) % 4;
    s += '='.repeat(pad);
    var bin = global.atob(s);
    var arr = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    return new TextDecoder().decode(arr);
  }

  function invJson(obj) {
    // 与桌面 _dump 同口径：键排序 + 紧凑 + 不转义中文（JCS 规范化后签，稳定即可）
    var keys = Object.keys(obj).sort();
    return '{' + keys.map(function (k) {
      return JSON.stringify(k) + ':' + JSON.stringify(obj[k]);
    }).join(',') + '}';
  }

  function invName() {
    try {
      var me = (trustListRows() || []).filter(function (r) { return r.role === 'export'; })[0];
      return me ? String(me.name || '') : '';
    } catch (e) { return ''; }
  }

  function invJoinRequest() {
    if (!global.NvSign) return Promise.reject(new Error('这一端没有签名层'));
    return global.NvSign.identity().then(function (id) {
      var body = {
        t: 'nv-join', v: 1, pub: id.pub, fp: String(id.fp || '').toUpperCase(),
        name: invName() || webSelfName(), platform: '网页', at: trustNow()
      };
      return INV_JOIN + invB64u(invJson(body));
    });
  }

  function invReadJoin(text) {
    var s = String(text || '').trim().replace(/[\r\n]/g, '');
    if (s.indexOf(INV_JOIN) !== 0) return { err: '这不是请求码（应以 NVJOIN1- 开头）' };
    var obj = null;
    try { obj = JSON.parse(invUnb64u(s.slice(INV_JOIN.length))); } catch (e) { obj = null; }
    if (!obj || obj.t !== 'nv-join' || obj.v !== 1 || !obj.pub || !obj.fp) {
      return { err: '请求码读不出来或格式不对' };
    }
    return { req: obj };
  }

  function invIssue(text) {
    if (!global.NvSign || !global.NvCanonical) return Promise.reject(new Error('这一端没有签名层'));
    var got = invReadJoin(text);
    if (got.err) return Promise.reject(new Error(got.err));
    var req = got.req;
    return global.NvSign.identity().then(function (id) {
      var myFp = String(id.fp || '').toUpperCase();
      var me = trustLoad().devices[myFp] || {};
      if (!me.self) trustTouch(myFp, webSelfName(), true, { platform: '网页' });
      me = trustLoad().devices[myFp] || {};
      var exp = new Date();
      exp.setDate(exp.getDate() + INV_DAYS);
      function p2(n) { return (n < 10 ? '0' : '') + n; }
      var expStr = exp.getFullYear() + '-' + p2(exp.getMonth() + 1) + '-' + p2(exp.getDate()) +
        'T' + p2(exp.getHours()) + ':' + p2(exp.getMinutes()) + ':' + p2(exp.getSeconds());
      var payload = {
        t: 'nv-invite', v: 1, pub: String(req.pub), fp: String(req.fp).toUpperCase(),
        name: String(req.name || ''), platform: String(req.platform || ''),
        by: String(me.name || webSelfName()), byFp: myFp,
        at: trustNow(), exp: expStr
      };
      return global.NvSign.signText(global.NvCanonical.canonicalize(payload)).then(function (s) {
        var env = { p: payload, s: { sig: s.sig, pub: s.pub, fp: String(s.fp || '').toUpperCase() } };
        return INV_INV + invB64u(invJson(env));
      });
    });
  }

  function invAccept(token) {
    if (!global.NvSign || !global.NvCanonical) {
      return Promise.reject(new Error('这一端没有签名层'));
    }
    var s = String(token || '').trim().replace(/[\r\n]/g, '');
    if (s.indexOf(INV_INV) !== 0) return Promise.reject(new Error('这不是引荐凭证（应以 NVINV1- 开头）'));
    var env = null;
    try { env = JSON.parse(invUnb64u(s.slice(INV_INV.length))); } catch (e) { env = null; }
    if (!env || !env.p || !env.s) return Promise.reject(new Error('凭证读不出来或结构不对'));
    var p = env.p, sg = env.s;
    if (p.t !== 'nv-invite' || p.v !== 1) return Promise.reject(new Error('凭证类型不对'));
    return global.NvSign.verifyText(global.NvCanonical.canonicalize(p), sg.sig, sg.pub).then(function (ok) {
      if (!ok) throw new Error('凭证签名验不过（内容被改过）');
      if (String(sg.fp || '').toUpperCase() !== String(p.byFp || '').toUpperCase()) {
        throw new Error('凭证里的签发方指纹对不上');
      }
      var st = trustState(p.byFp);
      if (st.state === 'denied') {
        throw new Error('签发方「' + trustLabel(st.rec || { name: p.by }) + '」在你这份名单里被标成永不信任，不接它的引荐');
      }
      return global.NvSign.identity().then(function (id) {
        var myFp = String(id.fp || '').toUpperCase();
        if (myFp !== String(p.fp || '').toUpperCase()) {
          throw new Error('这张凭证是给另一台设备的，不是你这一台');
        }
        var exp = String(p.exp || '');
        if (!exp || trustNow() > exp) throw new Error('凭证已过期（有效期到 ' + exp.replace('T', ' ') + '）');
        var byName = String(p.by || '一台设备');
        trustTouch(String(p.byFp).toUpperCase(), String((st.rec || {}).name || byName), false, { by: byName });
        var name = String(p.name || '').trim() || webSelfName();
        trustTouch(myFp, name, true, { platform: String(p.platform || '网页'), by: byName });
        var obj = trustLoad();
        var self = obj.devices[myFp] || {};
        self.by = byName;
        obj.devices[myFp] = self;
        trustSave(obj);
        return '入伙了：本机叫「' + name + '」，引荐人是「' + byName + '」（凭证有效期到 ' + exp.replace('T', ' ') + '）';
      });
    });
  }

  function randIdx(n) {
    // 拒绝采样：256 不是 n 的整数倍时，把落在外面的那几个数丢掉，免得字符分布偏
    var limit = Math.floor(256 / n) * n;
    var c = global.crypto;
    if (c && c.getRandomValues) {
      var b = new Uint8Array(1);
      do { c.getRandomValues(b); } while (b[0] >= limit);
      return b[0] % n;
    }
    return Math.floor(Math.random() * n);
  }

  function makeRecoverCode() {
    var s = '';
    for (var i = 0; i < 20; i++) s += CODE_ABC.charAt(randIdx(CODE_ABC.length));
    return s;
  }

  function formatCode(code) {
    var s = normCode(code), out = [];
    for (var i = 0; i < s.length; i += 5) out.push(s.slice(i, i + 5));
    return out.join('-');
  }

  function webCodeFp() { return localGet(CODEFP_KEY); }

  function setWebCode(code) {
    var norm = normCode(code);
    localSet(CODE_KEY, norm);
    return codeFingerprint(norm).then(function (fp) {
      localSet(CODEFP_KEY, fp);
      return norm;
    });
  }

  function ensureWebCode() {
    var c = localGet(CODE_KEY);
    if (c) return Promise.resolve(c);
    return setWebCode(makeRecoverCode());
  }

  function resetWebCode() { return setWebCode(makeRecoverCode()); }

  function bytesToB64(u8) {
    if (typeof Buffer !== 'undefined') {
      return Buffer.from(u8).toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
    }
    var s = '';
    for (var i = 0; i < u8.length; i++) s += String.fromCharCode(u8[i]);
    return global.btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }

  // 正文骨架（2026.12.21 改，R216）：搬运版的正文一个数据字段都不放，
  // 只留封面要用的几个字段；全量一律进信封，导入时装回去。
  // 与桌面端 preview_payload 同一口径（两端对不齐就是 bug）。
  function previewPayload(pay) {
    var p = pay || {};
    return {
      schema: p.schema,
      version: p.version,
      mode: p.mode,
      purpose: p.purpose,
      cats: [],
      omitted: [],
      appVersion: p.appVersion,
      dataVersion: p.dataVersion,
      exportedAt: p.exportedAt,
      source: p.source,
      data: {
        nickname: (p.data && p.data.nickname) || '',
        version: (p.data && p.data.version) || ''
      },
      archive: null
    };
  }

  function previewRep(rep) {
    return {
      mode: rep.mode,
      purpose: rep.purpose,
      cats: [],
      omitted: [],
      life: {
        nickname: (rep.life && rep.life.nickname) || '',
        version: (rep.life && rep.life.version) || ''
      },
      archive: null,
      meta: rep.meta || {}
    };
  }

  /* 用恢复码把全量数据段封成信封段（与桌面端同参数：AES-GCM A256 + AES-KW + HKDF-SHA256）。
     网页端没有本机钥匙，所以只有 B 段；A 段留空，桌面端打开时照样走「输恢复码」。 */
  function webMakeEnv(rep, code) {
    var sub = global.crypto && global.crypto.subtle;
    if (!sub) return Promise.reject(new Error('这个环境没有 WebCrypto，做不出信封'));
    var aad = new TextEncoder().encode('novarise.report.enc-v1');
    var iv = new Uint8Array(12);
    var salt = new Uint8Array(16);
    global.crypto.getRandomValues(iv);
    global.crypto.getRandomValues(salt);
    var pt = new TextEncoder().encode(JSON.stringify(payloadOf(rep)));
    var hk = null;
    return sub.importKey('raw', new TextEncoder().encode(normCode(code)), 'HKDF', false, ['deriveBits'])
      .then(function (k) { hk = k; return sub.deriveBits({
        name: 'HKDF', hash: 'SHA-256', salt: salt,
        info: new TextEncoder().encode('novarise-envelope-v1')
      }, hk, 256); })
      .then(function (bits) { return sub.importKey('raw', new Uint8Array(bits), 'AES-KW', false, ['wrapKey']); })
      .then(function (kek) {
        return sub.generateKey({ name: 'AES-GCM', length: 256 }, true, ['encrypt']).then(function (dk) {
          return sub.encrypt({ name: 'AES-GCM', iv: iv, additionalData: aad, tagLength: 128 }, dk, pt)
            .then(function (cipher) {
              return sub.wrapKey('raw', dk, kek, { name: 'AES-KW' }).then(function (wrapped) {
                return { cat: new Uint8Array(cipher), wrapped: new Uint8Array(wrapped) };
              });
            });
        });
      })
      .then(function (r) {
        var cat = r.cat;
        var ct = cat.slice(0, cat.length - 16);
        var tag = cat.slice(cat.length - 16);
        return codeFingerprint(code).then(function (fp) {
          return {
            v: 1,
            alg: 'A256GCM+A256KW',
            aad: 'novarise.report.enc-v1',
            iv: bytesToB64(iv),
            ct: bytesToB64(ct),
            tag: bytesToB64(tag),
            k: { a: null, b: { salt: bytesToB64(salt), wrap: bytesToB64(r.wrapped) } },
            codeFp: fp,
            madeAt: nowStr()
          };
        });
      });
  }

  // 指纹口径与桌面端一致：SHA-256(规范化码) 前 8 字节，大写十六进制
  function codeFingerprint(code) {
    var sub = global.crypto && global.crypto.subtle;
    if (!sub) return Promise.resolve('');
    return sub.digest('SHA-256', new TextEncoder().encode(normCode(code))).then(function (buf) {
      var b = new Uint8Array(buf).slice(0, 8), h = '';
      for (var i = 0; i < b.length; i++) h += (b[i] < 16 ? '0' : '') + b[i].toString(16);
      return h.toUpperCase();
    });
  }

  function decryptEnv(env, code) {
    var sub = global.crypto && global.crypto.subtle;
    if (!sub) return Promise.reject(new Error('这个浏览器环境没有 WebCrypto，解不开加密搬运版'));
    var b = (env && env.k) || {};
    b = b.b;
    if (!b) return Promise.reject(new Error('这份报告没有恢复码信封，只能在导出的那台电脑上打开'));
    if (!normCode(code)) return Promise.reject(new Error('恢复码是空的'));
    var cfp = String(env.codeFp || '').toUpperCase();
    return codeFingerprint(code).then(function (fp) {
      if (cfp && fp && fp !== cfp) {
        throw new Error('恢复码不对：和这份报告记的指纹对不上');
      }
      var salt = b64ToBytes(b.salt), wrap = b64ToBytes(b.wrap);
      var iv = b64ToBytes(env.iv), ct = b64ToBytes(env.ct), tag = b64ToBytes(env.tag);
      var cat = new Uint8Array(ct.length + tag.length);
      cat.set(ct, 0); cat.set(tag, ct.length);
      var aad = new TextEncoder().encode(String(env.aad || 'novarise.report.enc-v1'));
      return sub.importKey('raw', new TextEncoder().encode(normCode(code)), 'HKDF', false, ['deriveBits'])
        .then(function (hk) {
          return sub.deriveBits({
            name: 'HKDF', hash: 'SHA-256', salt: salt,
            info: new TextEncoder().encode('novarise-envelope-v1')
          }, hk, 256);
        })
        .then(function (bits) { return sub.importKey('raw', new Uint8Array(bits), 'AES-KW', false, ['unwrapKey']); })
        .then(function (kek) {
          return sub.unwrapKey('raw', wrap, kek, { name: 'AES-KW', length: 256 },
            { name: 'AES-GCM' }, false, ['decrypt']);
        })
        .then(function (dk) {
          return sub.decrypt({ name: 'AES-GCM', iv: iv, additionalData: aad, tagLength: 128 }, dk, cat);
        })
        .then(function (pt) { return JSON.parse(new TextDecoder().decode(pt)); });
    });
  }

  // 解开的全量数据段，组装成和 parse() 一样的结果，后面的导入流程原样复用
  function parsedFromPayload(pay, text) {
    var sig = null;
    var sm = String(text || '').match(new RegExp('<script[^>]*id=["\']' + SIGN_ID + '["\'][^>]*>([\\s\\S]*?)<\\/script>', 'i'));
    if (sm) { try { sig = JSON.parse(sm[1]); } catch (e) { sig = { broken: true }; } }
    return {
      kind: 'report',
      data: pay.data || null,
      archive: pay.archive || null,
      sig: sig,
      payload: pay,
      meta: {
        mode: pay.mode || 'move',
        cats: pay.cats || [],
        omitted: pay.omitted || [],
        appVersion: pay.appVersion || '',
        exportedAt: pay.exportedAt || ''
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

  /* 签名：只要有 WebCrypto 就签。
     密钥存进了 IndexedDB 就是长期身份；file:// 下存不了，只能在这次会话里有一把，
     这种签名照样能证明「签完之后内容没被改」，只是不能拿来认「这是谁签的」，
     所以 sig.ephemeral=true 如实写进签名段，导入端照实说。 */
  function signTarget(pay, env, dev) {
    // 【2026.12.16 增（C2-3 / 15.3）】签的是「数据段 + 信封 + 设备清单」：
    // 换掉或移走任何一段都会验不过。桌面端 core\report_html.py 的 sign_for 用同一个形状，
    // 两端必须一致（{pay, env, dev}，JCS 按 key 排序，不与写入顺序有关）。
    var parts = ['pay'];
    var target = { pay: pay };
    if (env) { target.env = env; parts.push('env'); }
    if (dev) { target.dev = dev; parts.push('dev'); }
    return parts.length > 1 ? target : pay;
  }

  function signRep(rep, env, dev) {
    if (!global.NvSign || !global.NvCanonical) return Promise.resolve(null);
    return global.NvSign.identity().then(function (id) {
      var payload = payloadOf(rep);
      return global.NvSign.signText(canonOf(signTarget(payload, env, dev))).then(function (s) {
        return {
          v: 1,
          alg: s.alg,
          canon: s.canon,
          sig: s.sig,
          pub: s.pub,
          fp: s.fp,
          signedAt: s.signedAt,
          signer: 'web',
          ephemeral: !!id.ephemeral,
          appVersion: rep.meta.appVersion,
          scope: 'pay' + (env ? '+env' : '') + (dev ? '+dev' : ''),
          dataFp: global.NvCanonical.fingerprint(payload)
        };
      });
    }).catch(function (e) {
      console.warn('[report] 签名没做成，按未签名导出', e);
      return null;
    });
  }

  function exportReport(opts) {
    // 【2026.12.16 修】先把便签输入框里没落库的字存下来，再收集。
    // 原来导出只读 localStorage，防抖没存进去的最后一段字不会进报告。
    try { if (global.NvLife && global.NvLife.flushNote) global.NvLife.flushNote(); } catch (e) {}
    var rep = collect(opts);
    // 【2026.12.16 增（C1-3）】搬运版顺手封一封：全量进信封，正文只留投影。
    // 网页端没有本机钥匙，所以只封 B 段（恢复码）；做不出信封时按明文导出，不拦人。
    var envP = Promise.resolve(null);
    if (rep.mode !== 'out') {
      envP = ensureWebCode()
        .then(function (code) { return webMakeEnv(rep, code); })
        .catch(function (e) {
          console.warn('[report] 信封没做成，这份按明文导出', e);
          return null;
        });
    }
    return envP.then(function (env) {
      // 【2026.12.16 增（方案 15.3）】本机首次导出时起名并进信任名单，清单随报告签名。
      // 拿不到身份（没有 WebCrypto）就不带清单，报告照样出。
      var devP = (global.NvSign && typeof global.NvSign.identity === 'function')
        ? global.NvSign.identity().then(function (id) { return webDeviceBlock(id && id.fp); })
          .catch(function (e) { console.warn('[report] 设备清单没做成', e); return null; })
        : Promise.resolve(null);
      return devP.then(function (dev) {
      return signRep(rep, env, dev).then(function (sig) {
        // 【2026.12.21 改（R216）】搬运版必须带签名：没有签名段就认不出是哪台设备，
        // 导入端只能拒收，等于导出一份自己都打不开的文件。所以搬运版签不成就不出文件。
        if (!sig && rep.mode !== 'out') {
          var es = new Error('搬运版没签成（本机签名密钥不可用）。这份发出去也导不回来，' +
            '先别导出，重启冉星后再试一次；实在不行先导外发版。');
          es.code = 'NVCHECK';
          throw es;
        }
        var html = buildHTML(rep, sig, env, dev);
        return checkBuilt(html, rep, sig, env, dev).then(function (bad) {
          // 自检没过就不给下载：一份自己都读不回来的报告，拿出去只是埋雷
          if (bad.length) {
            var e = new Error('导出前自检没过：' + bad.join('；'));
            e.code = 'NVCHECK';
            throw e;
          }
          download(fileName(rep), html);
          return { rep: rep, html: html, sig: sig, env: env, dev: dev };
        });
      });
      });
    });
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
    renderCodeBox();
    var segs = document.querySelectorAll('#rptSeg button');
    for (var i = 0; i < segs.length; i++) {
      segs[i].classList.toggle('on', segs[i].getAttribute('data-mode') === uiMode);
    }
  }

  /* 搬运版这一栏多一行「恢复码」：只在搬运版显示。
     网页端的码存在本浏览器，界面上只给指纹；要原文就点「查看」，重设要二次确认。 */
  function renderCodeBox() {
    var box = document.getElementById('rptCodeBox');
    if (!box) return;
    if (uiMode !== 'move') { box.style.display = 'none'; return; }
    box.style.display = '';
    var fp = webCodeFp();
    box.innerHTML = '<p class="rpt-note">换机器 / 换账户打开这份报告要用的恢复码：' +
      (fp ? '指纹 <b>' + esc(fp) + '</b>' : '点导出时自动生成一份') +
      ' · <a href="#" id="rptCodeShow">查看恢复码</a> · <a href="#" id="rptCodeReset">重设</a>' +
      ' · <a href="#" id="rptTrust">信任的设备</a></p>';
    var trustLink = document.getElementById('rptTrust');
    if (trustLink) trustLink.addEventListener('click', function (e) {
      e.preventDefault();
      openTrustSettings();
    });
    var show = document.getElementById('rptCodeShow');
    if (show) show.addEventListener('click', function (e) {
      e.preventDefault();
      ensureWebCode().then(function (c) {
        // 用 prompt 而不是 toast：这串东西要抄下来，得能选中复制
        global.prompt('恢复码（换机器或换账户开报告时输这串，大小写与连字符都不计较）：', formatCode(c));
      });
    });
    var reset = document.getElementById('rptCodeReset');
    if (reset) reset.addEventListener('click', function (e) {
      e.preventDefault();
      if (!global.confirm('重设会换一份新码。之后导出的报告用新码，\n但以前导出的报告还是只能用旧码打开。继续？')) return;
      resetWebCode().then(function (c) {
        global.prompt('已重设恢复码（旧报告还是用旧码）：', formatCode(c));
        renderCodeBox();
      });
    });
  }

  /* 信任名单列表（2026.12.16 增，设置面板里那一块）：
   * 名字 + 指纹前八位 + 状态 + 最近使用；右边三颗按钮：改名 / 移出 / 永不相信。
   * 网页端没有设置页 historically，这块是设置面板里的第一处「设备」信息。 */
  function renderTrustList() {
    var box = document.getElementById('trustList');
    var desc = document.getElementById('trustDesc');
    if (!box) return;
    var obj = trustLoad();
    var keys = Object.keys(obj.devices);
    if (!keys.length) {
      box.innerHTML = '';
      if (desc) desc.textContent = '还空着：第一次导入签名报告时会问一句要不要认';
      return;
    }
    keys.sort(function (a, b) {
      var A = obj.devices[a], B = obj.devices[b];
      if (!!A.self !== !!B.self) return A.self ? -1 : 1;
      return String(B.used || '').localeCompare(String(A.used || ''));
    });
    if (desc) desc.textContent = '认过 ' + keys.length + ' 台（最多 16 台）：它们导出的报告只报名字，没认过的会提示陌生';
    box.innerHTML = keys.map(function (k) {
      var r = obj.devices[k];
      var state = r.deny ? '永不信任' : (r.self ? '本机' : '已信任');
      var when = String(r.used || '').replace('T', ' ').slice(0, 16);
      // 【2026.12.16 增（方案 15.2）】平台上屏：桌面/网页两条一眼分得开
      var plat = String(r.platform || '').trim();
      return '<div class="trust-row" data-fp="' + esc(k) + '" ' +
        'style="display:flex;align-items:center;gap:6px;padding:9px 0;border-bottom:1px dashed var(--border);">' +
        '<div style="flex:1;min-width:0;font-size:13px;line-height:1.5;">' +
        '<span>' + esc(r.name || '未命名') + '</span>' +
        '<span style="color:var(--text-secondary);font-size:11px;">' +
        (plat ? '　' + esc(plat) : '') + '　' + state +
        (when ? '　' + esc(when) : '') + '</span></div>' +
        '<button class="btn btn-ghost btn-sm" data-trust-act="rename" type="button">改名</button>' +
        '<button class="btn btn-ghost btn-sm" data-trust-act="remove" type="button">移出</button>' +
        '<button class="btn btn-ghost btn-sm" data-trust-act="deny" type="button">' +
        (r.deny ? '恢复' : '永不相信') + '</button>' +
        '</div>';
    }).join('');

    if (box.getAttribute('data-bound')) return;
    box.setAttribute('data-bound', '1');
    box.addEventListener('click', function (e) {
      var b = e.target && e.target.closest ? e.target.closest('button[data-trust-act]') : null;
      if (!b) return;
      var row = b.closest('.trust-row');
      var fp = row ? row.getAttribute('data-fp') : '';
      if (!fp) return;
      doTrustAction(fp, b.getAttribute('data-trust-act'));
    });
  }

  function doTrustAction(fp, act) {
    var rec = trustLoad().devices[fp] || {};
    if (act === 'rename') {
      var nm = global.prompt('给它起个名字：', String(rec.name || ''));
      if (!nm || !String(nm).trim()) return;
      trustRename(fp, String(nm).trim());
    } else if (act === 'remove') {
      if (!global.confirm('移出之后，这台机器再导报告会重新提示陌生。继续？')) return;
      trustRemove(fp);
    } else if (act === 'deny') {
      if (rec.deny) { trustTouch(fp, rec.name, rec.self); }
      else {
        if (!global.confirm('标成永不信任后，这台机器导出的报告会被直接拒收（连确认框都不给）。继续？')) return;
        trustDeny(fp, rec.name);
      }
    }
    renderTrustList();
    toast('信任列表已更新');
  }

  /* 从导出弹窗那颗「信任的设备」跳到设置面板里的那一块 */
  function openTrustSettings() {
    closeModal();
    var sb = document.getElementById('settingsBtn');
    if (sb) sb.click();
    setTimeout(function () {
      var box = document.getElementById('trustList');
      if (!box) return;
      renderTrustList();
      try { box.scrollIntoView({ behavior: 'smooth', block: 'center' }); } catch (e) {}
    }, 80);
  }

  function trustManage() {
    var obj = trustLoad();
    var keys = Object.keys(obj.devices);
    if (!keys.length) {
      global.alert('信任列表还空着：第一次导入一份签过名的报告时，会问一句要不要认那台机器。');
      return;
    }
    keys.sort(function (a, b) {
      var A = obj.devices[a], B = obj.devices[b];
      if (!!A.self !== !!B.self) return A.self ? -1 : 1;
      return String(B.used || '').localeCompare(String(A.used || ''));
    });
    var lines = keys.map(function (k, i) {
      var r = obj.devices[k];
      return (i + 1) + '. ' + (r.name || '未命名') + '　' +
        (r.deny ? '永不信任' : (r.self ? '本机' : '已信任'));
    }).join('\n');
    var pick = global.prompt('本机信任的设备（' + keys.length + ' 台，最多存 16 台）：\n' + lines +
      '\n\n要动哪一台？输编号（留空或取消就退出）：', '');
    if (!pick) return;
    var idx = parseInt(pick, 10);
    if (!idx || idx < 1 || idx > keys.length) {
      global.alert('没有这台编号。');
      return;
    }
    var fp = keys[idx - 1];
    var rec = obj.devices[fp];
    var act = global.prompt('对「' + (rec.name || '未命名') + '」做什么？\n' +
      '输入：改名 / 移出 / 永不 / 恢复（留空取消）', '');
    if (!act) return;
    act = String(act).trim();
    if (act === '改名') {
      var nm = global.prompt('新名字：', String(rec.name || ''));
      if (nm && String(nm).trim()) trustRename(fp, String(nm).trim());
    } else if (act === '移出') {
      if (global.confirm('移出之后，这台机器再导报告会重新提示陌生。继续？')) trustRemove(fp);
    } else if (act === '永不') {
      if (global.confirm('标成永不信任后，这台机器导出的报告会被直接拒收（连确认框都不给）。继续？')) {
        trustDeny(fp, rec.name);
      }
    } else if (act === '恢复') {
      trustTouch(fp, rec.name, rec.self);
    } else {
      global.alert('只认「改名 / 移出 / 永不 / 恢复」四个词。');
      return;
    }
    renderCodeBox();
    toast('信任列表已更新');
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
      var text = String(ev.target.result);
      function afterParsed(parsed, keyed) {
      // 先验签 + 结构自检，再问用户要不要写。三种结果说三句话，不混成一句「校验失败」
      sigState(parsed, env, dev).then(function (st) {
        var sc = (parsed.kind === 'report' && parsed.payload) ? selfCheckPayload(parsed.payload) : [];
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
        var sigLine = '\n\n' + st.text;
        if (sc.length) sigLine += '\n结构自检 ' + sc.length + ' 处异常：' + sc.slice(0, 3).join('；');
        // 【2026.12.16 增（C1-4 对齐桌面）】没信封的明文版，把「正文看得见」这件事说在前面
        if (!env) {
          if (st.state === 'ok') {
            sigLine += '\n\n注意：这份没有信封，便签原文与心情备注在正文里是明文，' +
              '谁拿到文件都能直接看。签名只证明签完之后没被改，盖不住内容是明文。';
          } else if (st.state !== 'bad') {
            sigLine += '\n\n注意：这份既没有信封也没有签名，内容明文，被改过也看不出来。' +
              '只建议导入自己导出的文件；别人发来的先问清来源。';
          }
        }

        // 【2026.12.17 改】签名对不上不再给「两次确认后仍可导」的口子：直接拒（对齐桌面端）
        if (st.state === 'bad') {
          toast('拒收：' + st.text + '。改过的数据写进库里收不回来，所以这里直接停。');
          return;
        }
        // 【2026.12.17 增】报告一律要签名：没有签名段也算不能认（来源、完整性都无从判断）；
        // 只限「报告」，旧版 JSON 备份/档案是另一条路，照旧提示后可导
        if (parsed.kind === 'report' && st.state === 'nosig') {
          toast('拒收：这份报告没有签名段，来源和完整性都查不了。' +
            '要用这份数据，就在当时那台设备上用新版重新导出一次，再拿新的来导。');
          return;
        }

        // 信任三态（C2-1 网页端）：认过的只报名字，陌生的问一句，永不信任（拉黑）的直接拒
        var tfp = String((parsed.sig && parsed.sig.fp) || '').toUpperCase();
        if (st.state === 'ok' && tfp) {
          var tst = trustState(tfp);
          if (tst.state === 'denied') {
            toast('拒收：这台设备被你拉黑了（' + trustLabel(tst.rec) +
              '），钥匙对也不收。要改主意，去「信任的设备」里删掉这一条');
            return;
          }
          if (tst.state === 'known') {
            sigLine += '\n来源：' + trustLabel(tst.rec) + '（本机信任列表里认过）';
            trustTouch(tfp, tst.rec && tst.rec.name, tst.rec && tst.rec.self);
          } else if (keyed) {
            // 【2026.12.21 改（R216）】钥匙输对就算授权：不再问「要不要加进信任」，
            // 直接把该设备记成已授权，以后它导出的报告只报名字。
            var kSelf = (dev && dev.self) || {};
            var kName = String(kSelf.name || '').trim() ||
              (parsed.meta && parsed.meta.source === 'desktop' ? '桌面端 · ' : '网页端 · ') + trustNow().slice(5, 10);
            trustTouch(tfp, kName, false, { platform: String(kSelf.platform || '').trim(), by: '钥匙授权' });
            sigLine += '\n来源：' + kName + '（首次导入，钥匙验过，已记为已授权）';
          } else {
            // 【2026.12.16 增（方案 15.2）】名字在签名范围内、改不了，就用它自己报的那个
            var dSelf = (dev && dev.self) || {};
            var dName = String(dSelf.name || '').trim();
            var dPlat = String(dSelf.platform || '').trim();
            sigLine += dName
              ? '\n来源：陌生设备「' + dName + '」（报告里自己报的名字，还没认过）'
              : '\n来源：陌生设备，不在本机信任列表里';
            var yn = global.confirm('这台设备还没认过。\n\n' +
              '是你自己的另一台设备吗？点「确定」加进信任列表，以后它导出的报告只报名字。\n' +
              '点「取消」这次照样能导，只是下次还会提示陌生。');
            if (yn) {
              var nm = dName || ('网页端 · ' + trustNow().slice(5, 10));
              if (!dName) {
                var ask = global.prompt('给它起个名字（留空就叫「网页端 · 月-日」）：', '');
                nm = String(ask || '').trim() || nm;
              }
              trustTouch(tfp, nm, false, { platform: dPlat, by: '本机' });
              sigLine += '\n已加进信任列表：' + nm;
            }
          }
          if (dev && dev.list && dev.list.length) {
            sigLine += '\n这份报告带了设备清单（' + dev.list.length + ' 台，随签名一起，改一台就验不过）。';
          }
        }

        if (!global.confirm('将导入：' + (what.join('；') || '文件里的内容') +
          '。\n导入前会自动留一份快照，可回滚。继续？' + sigLine + warn)) return;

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
      toast('已导入：' + (msg.join('，') || '没有可写的内容') + (st.state === 'ok' ? ' · 签名通过' : ''));
      }, function (e) {
        console.warn('[report] 验证失败', e);
        toast('导入前校验出错：' + ((e && e.message) || '验签没跑起来'));
      });
      }

      // 加密搬运版：网页端没有本机钥匙，只能要一句恢复码；解开了才进后面的导入流程
      var env = null;
      // 【2026.12.16 增（方案 15.3）】清单段与信封同级，先读出来交给验签
      var dev = readDevBlock(text);
      try { env = readEnvBlock(text); }
      catch (err) { toast('导入失败：' + ((err && err.message) || '信封段读不出来')); return; }
      // 【2026.12.16 增（C1-4 对齐桌面）】信封版本不认识就别硬解，报了再停
      if (env && env.v && env.v !== 1) {
        toast('导入失败：这份的信封版本不认识（v=' + env.v + '），用更新版本的冉星打开');
        return;
      }
      if (env) {
        // 【2026.12.21 增（R216）】拉黑的设备连钥匙都不给问：签名指纹先比对一遍
        var preFp = readSigFp(text);
        if (preFp) {
          var preSt = trustState(preFp);
          if (preSt.state === 'denied') {
            toast('拒收：这台设备被你拉黑了（' + trustLabel(preSt.rec) + '），钥匙对也不收。' +
              '要改主意，去「信任的设备」里删掉这一条');
            return;
          }
        }
        // 先拿本浏览器自己的恢复码试（自己导出的自己导入，不打扰）；
        // 不行再要一句码（换机器、换浏览器的时候）。钥匙验过 = 该设备被授权。
        var mine = localGet(CODE_KEY);
        var first = mine ? decryptEnv(env, mine).then(function (p) { return p; },
          function () { return null; }) : Promise.resolve(null);
        first.then(function (pay) {
          if (pay) { afterParsed(parsedFromPayload(pay, text), true); return; }
          var code = global.prompt('这份是加密搬运版：正文只有封面，全量封在信封里。\n\n' +
            '输入钥匙才能打开：同一台机器是本机钥匙（自动），换设备就输导出端那台给的恢复码' +
            '（形如 ABCDE-FGHJK-MNPQR-STUVW，大小写与连字符都不计较）。\n输对即把这台设备记为已授权，以后正常导入不再问：', '');
          if (!code) { toast('没给钥匙，什么都没导入（这份文件的正文本来就打不开）'); return; }
          decryptEnv(env, code).then(function (p2) { afterParsed(parsedFromPayload(p2, text), true); },
            function (e) {
              // 钥匙不对和「本机未被信任」分开说，别让人以为是文件坏了
              toast('打开失败：' + ((e && e.message) || e) +
                '。钥匙不对就是打不开——本机还没被这份报告授权，把导出那台机器上的恢复码取来再输一次');
            });
        });
        return;
      }

      var parsed = null;
      try { parsed = parse(text); }
      catch (err) {
        toast('导入失败：' + ((err && err.message) || '文件读不出来'));
        return;
      }
      afterParsed(parsed);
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
    SIGN_ID: SIGN_ID,
    CATS: CATS,
    appVersion: (global.NvLife && global.NvLife.appVersion) || APP_V,
    collect: collect,
    buildHTML: buildHTML,
    payloadOf: payloadOf,
    parse: parse,
    // 【2026.12.16 增】信封：读段、认码、解密（导入加密搬运版时用，node 自检也用它）
    readEnvBlock: readEnvBlock,
    decryptEnv: decryptEnv,
    codeFingerprint: codeFingerprint,
    parsedFromPayload: parsedFromPayload,
    // 【2026.12.16 增】网页端自己的恢复码与信封（导出搬运版时用；node 自检也用它）
    ensureWebCode: ensureWebCode,
    resetWebCode: resetWebCode,
    webCodeFp: webCodeFp,
    formatCode: formatCode,
    webMakeEnv: webMakeEnv,
    previewPayload: previewPayload,
    // 【2026.12.16 增】信任列表三态（C2-1 网页端；桌面同名逻辑在 core/trust.py）
    trustState: trustState,
    trustTouch: trustTouch,
    trustDeny: trustDeny,
    trustRemove: trustRemove,
    trustRename: trustRename,
    trustLabel: trustLabel,
    trustDevices: function () { return trustLoad().devices; },
    // 【2026.12.16 增（方案 15.2 / 15.3）】设备身份与清单：清单段读写、本机清单、清单行
    DEV_ID: DEV_ID,
    readDevBlock: readDevBlock,
    webDeviceBlock: webDeviceBlock,
    trustListRows: trustListRows,
    devIdOf: devIdOf,
    webSelfName: webSelfName,
    renderTrustList: renderTrustList,
    // 【2026.12.19 增（表 23 引荐入伙）】请求码、签凭证、凭证入伙
    invJoinRequest: invJoinRequest,
    invIssue: invIssue,
    invAccept: invAccept,
    openTrustSettings: openTrustSettings,
    sigState: sigState,
    signRep: signRep,
    selfCheckPayload: selfCheckPayload,
    checkBuilt: checkBuilt,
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
      exportReport(opts).then(function (out) {
        closeModal();
        toast('已导出 ' + fileName(out.rep) + '（' + (uiMode === 'out' ? '外发版 ' + opts.cats.length + ' 类' : '搬运版·全部') +
          (out.sig ? ' · 已签名' : ' · 未签名') +
          (out.dev && out.dev.list ? ' · 设备清单 ' + out.dev.list.length + ' 台' : '') + '）');
      }).catch(function (err) {
        console.warn('[report] 导出失败', err);
        toast('导出失败：' + ((err && err.message) || '浏览器拦了下载'));
      });
    });

    var imp = document.getElementById('importReportFile');
    if (imp) imp.addEventListener('change', function (e) {
      var f = e.target.files && e.target.files[0];
      try { doImportFile(f); } finally { e.target.value = ''; }
    });

    // 【2026.12.07 增（拖入导入）】按钮之外，拖进窗口也能导
    bindDropImport();

    // 【2026.12.16 增（信任名单展示）】每次打开设置都把名单刷一遍，
    // 名单可能刚在导入流程里被认过一台，进来要看到新的。
    var sb = document.getElementById('settingsBtn');
    if (sb) sb.addEventListener('click', function () {
      setTimeout(renderTrustList, 0);
    });
    var tr = document.getElementById('trustRefreshBtn');
    if (tr) tr.addEventListener('click', renderTrustList);
    var tmBtn = document.getElementById('trustManageBtn');
    if (tmBtn) tmBtn.addEventListener('click', function () { trustManage(); });
    // 【2026.12.19 增（表 23 引荐入伙）】两颗按钮：签发凭证给新设备 / 用凭证入伙
    var ivBtn = document.getElementById('trustInviteBtn');
    if (ivBtn) ivBtn.addEventListener('click', function () {
      var req = global.prompt('把新设备上的请求码（NVJOIN1-…）粘进来：');
      if (!req) return;
      invIssue(req).then(function (tok) {
        global.prompt('把这串凭证给新设备（30 天内有效）：', tok);
        renderTrustList();
      }).catch(function (e) { global.alert('签不出凭证：' + (e && e.message ? e.message : e)); });
    });
    var jaBtn = document.getElementById('trustJoinBtn');
    if (jaBtn) jaBtn.addEventListener('click', function () {
      var tk = global.prompt('把引荐凭证（NVINV1-…）粘进来：');
      if (!tk) return;
      invAccept(tk).then(function (msg) {
        toast(msg);
        renderTrustList();
      }).catch(function (e) { global.alert('入不了伙：' + (e && e.message ? e.message : e)); });
    });

    var more = document.getElementById('aboutMoreBtn');
    if (more) more.addEventListener('click', function () {
      var p = document.getElementById('aboutIntro');
      if (p) p.style.display = (p.style.display === 'none' || !p.style.display) ? 'block' : 'none';
    });
  });

})(typeof window !== 'undefined' ? window : globalThis);
