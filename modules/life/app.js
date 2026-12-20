/*============================================================
     【分区 3｜新增】Token 绑定模块
     职责：水鱼 Import-Token 的保存 / 解绑 / 状态渲染。
     存储 key：novarise_df_token
     说明：后端 FastAPI 完全无状态，Token 只在本机浏览器与请求头里存在。
     跨模块协作：绑定成功后调用 window.__nvRefreshMaimai()（若正停在舞萌面板则立即刷新），
                 解绑后调用 window.__nvClearMaimai()（清空已加载的舞萌数据并显示占位）。
     这两个钩子由下方「分区 4」定义，用户点击时早已就绪。
     ============================================================ */

(function () {
  'use strict';

  var DF_TOKEN_KEY = 'novarise_df_token';

  /* ---------- 读写 ---------- */
  function getDfToken() {
    try { return (localStorage.getItem(DF_TOKEN_KEY) || '').trim(); } catch (e) { return ''; }
  }
  function setDfToken(value) {
    try { localStorage.setItem(DF_TOKEN_KEY, value); return true; } catch (e) { return false; }
  }
  function clearDfToken() {
    try { localStorage.removeItem(DF_TOKEN_KEY); } catch (e) { /* 隐私模式可能抛错，忽略 */ }
  }

  /* ---------- 状态渲染：有 Token → 显示已绑态；无 → 显示输入框 ---------- */
  function renderDfTokenUI() {
    var unbound = document.getElementById('dfTokenUnbound');
    var bound = document.getElementById('dfTokenBound');
    var input = document.getElementById('dfTokenInput');
    var isBound = !!getDfToken();

    if (unbound) unbound.classList.toggle('df-token-hidden', isBound);
    if (bound) bound.classList.toggle('df-token-hidden', !isBound);
    // 已绑定后不在页面里留明文
    if (isBound && input) input.value = '';
  }

  /* ---------- 提示：优先复用页面原有 showToast ---------- */
  function dfToast(msg) {
    if (typeof showToast === 'function') { showToast(msg); return; }

    // 兜底：极简顶部悬浮 Toast（深色半透明、白字、3 秒消失、无外部依赖）
    var t = document.getElementById('dfFallbackToast');
    if (!t) {
      t = document.createElement('div');
      t.id = 'dfFallbackToast';
      t.style.cssText = 'position:fixed;top:24px;left:50%;transform:translateX(-50%);'
        + 'background:rgba(0,0,0,0.78);color:#fff;font-size:13px;padding:10px 20px;'
        + 'border-radius:20px;z-index:3000;white-space:nowrap;max-width:90vw;'
        + 'overflow:hidden;text-overflow:ellipsis;display:none;';
      document.body.appendChild(t);
    }
    t.textContent = msg;
    t.style.display = 'block';
    clearTimeout(t._timer);
    t._timer = setTimeout(function () { t.style.display = 'none'; }, 3000);
  }

  /* ---------- 保存绑定 ---------- */
  function bindToken() {
    var input = document.getElementById('dfTokenInput');
    var value = input && input.value ? input.value.trim() : '';

    if (!value) { dfToast('Token不能为空'); return; }
    if (!setDfToken(value)) { dfToast('本地存储不可用，请关闭隐私模式后重试'); return; }

    if (input) input.value = '';
    renderDfTokenUI();
    dfToast('绑定成功');

    // 自动触发一次舞萌成绩刷新（仅在当前正停留在舞萌面板时生效）
    if (typeof window.__nvRefreshMaimai === 'function') window.__nvRefreshMaimai();
  }

  /* ---------- 解绑 ---------- */
  function unbindToken() {
    clearDfToken();
    renderDfTokenUI();
    dfToast('已解绑');

    // 清空面板里已加载的舞萌数据，改显示占位提示
    if (typeof window.__nvClearMaimai === 'function') window.__nvClearMaimai();
  }

  /* ---------- 入口 ---------- */
  function initDfToken() {
    var bindBtn = document.getElementById('bindTokenBtn');
    var unbindBtn = document.getElementById('unbindTokenBtn');
    var input = document.getElementById('dfTokenInput');

    if (bindBtn) bindBtn.addEventListener('click', bindToken);
    if (unbindBtn) unbindBtn.addEventListener('click', unbindToken);
    if (input) input.addEventListener('keydown', function (e) {
      if (e.key === 'Enter') { e.preventDefault(); bindToken(); }
    });

    renderDfTokenUI();   // 页面初始化时按 localStorage 渲染绑定状态
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initDfToken);
  } else {
    initDfToken();       // 本脚本在 body 末尾，此时 DOM 已就绪
  }
})();

/*============================================================
     【分区 3｜新增】舞立方凭证绑定模块（dancecube）
     职责：Access-Token + UserID 的保存 / 解绑 / 状态渲染。
     存储 key：novarise_dc_token / novarise_dc_userid
     范式与水鱼模块完全一致：后端无状态，凭证只在本机浏览器与请求头里存在。
     跨模块协作：绑定成功后调用 window.__nvRefreshDancecube()（若正停在舞立方面板则立即刷新），
                 解绑后调用 window.__nvClearDancecube()（清空已加载数据并显示占位）。
     这两个钩子由下方「分区 4」定义，用户点击时早已就绪。
     ============================================================ */

(function () {
  'use strict';

  var DC_TOKEN_KEY = 'novarise_dc_token';
  var DC_USERID_KEY = 'novarise_dc_userid';

  /* ---------- 读写 ---------- */
  function readDcToken() {
    try {
      return {
        token: (localStorage.getItem(DC_TOKEN_KEY) || '').trim(),
        userId: (localStorage.getItem(DC_USERID_KEY) || '').trim()
      };
    } catch (e) {
      return { token: '', userId: '' };
    }
  }
  function saveDcToken(token, userId) {
    try {
      localStorage.setItem(DC_TOKEN_KEY, token);
      localStorage.setItem(DC_USERID_KEY, userId);
      return true;
    } catch (e) { return false; }
  }
  function clearDcToken() {
    try {
      localStorage.removeItem(DC_TOKEN_KEY);
      localStorage.removeItem(DC_USERID_KEY);
    } catch (e) { /* 隐私模式可能抛错，忽略 */ }
  }

  /* ---------- 状态渲染：两项都有 → 已绑态；否则 → 输入框 ---------- */
  function renderDcTokenUI() {
    var cred = readDcToken();
    var isBound = !!cred.token && !!cred.userId;
    var unbound = document.getElementById('dcTokenUnbound');
    var bound = document.getElementById('dcTokenBound');
    var tokenEl = document.getElementById('dcTokenInput');
    var userIdEl = document.getElementById('dcUserIdInput');

    if (unbound) unbound.classList.toggle('df-token-hidden', isBound);
    if (bound) bound.classList.toggle('df-token-hidden', !isBound);
    // 已绑定后不在页面里留明文
    if (isBound) {
      if (tokenEl) tokenEl.value = '';
      if (userIdEl) userIdEl.value = '';
    }
  }

  /* ---------- 提示：复用页面原有 showToast ---------- */
  function dcToast(msg) {
    if (typeof showToast === 'function') { showToast(msg); return; }

    var t = document.getElementById('dcFallbackToast');
    if (!t) {
      t = document.createElement('div');
      t.id = 'dcFallbackToast';
      t.style.cssText = 'position:fixed;top:24px;left:50%;transform:translateX(-50%);'
        + 'background:rgba(0,0,0,0.78);color:#fff;font-size:13px;padding:10px 20px;'
        + 'border-radius:20px;z-index:3000;white-space:nowrap;max-width:90vw;'
        + 'overflow:hidden;text-overflow:ellipsis;display:none;';
      document.body.appendChild(t);
    }
    t.textContent = msg;
    t.style.display = 'block';
    clearTimeout(t._timer);
    t._timer = setTimeout(function () { t.style.display = 'none'; }, 3000);
  }

  /* ---------- 保存绑定 ---------- */
  function bindDcToken() {
    var tokenEl = document.getElementById('dcTokenInput');
    var userIdEl = document.getElementById('dcUserIdInput');
    var token = tokenEl && tokenEl.value ? tokenEl.value.trim() : '';
    var userId = userIdEl && userIdEl.value ? userIdEl.value.trim() : '';

    if (!token) { dcToast('Access-Token 不能为空'); return; }
    if (!userId) { dcToast('UserID 不能为空'); return; }
    if (!saveDcToken(token, userId)) { dcToast('本地存储不可用，请关闭隐私模式后重试'); return; }

    if (tokenEl) tokenEl.value = '';
    if (userIdEl) userIdEl.value = '';
    renderDcTokenUI();
    dcToast('绑定成功');

    // 自动刷新舞立方面板（仅在当前正停留在舞立方面板时生效）
    if (typeof window.__nvRefreshDancecube === 'function') window.__nvRefreshDancecube();
  }

  /* ---------- 解绑 ---------- */
  function unbindDcToken() {
    clearDcToken();
    renderDcTokenUI();
    dcToast('已解绑');

    // 清空面板里已加载的舞立方数据，改显示占位提示
    if (typeof window.__nvClearDancecube === 'function') window.__nvClearDancecube();
  }

  /* ---------- 入口 ---------- */
  function initDcToken() {
    var bindBtn = document.getElementById('bindDcBtn');
    var unbindBtn = document.getElementById('unbindDcBtn');
    var tokenEl = document.getElementById('dcTokenInput');
    var userIdEl = document.getElementById('dcUserIdInput');

    if (bindBtn) bindBtn.addEventListener('click', bindDcToken);
    if (unbindBtn) unbindBtn.addEventListener('click', unbindDcToken);

    [tokenEl, userIdEl].forEach(function (el) {
      if (!el) return;
      el.addEventListener('keydown', function (e) {
        if (e.key === 'Enter') { e.preventDefault(); bindDcToken(); }
      });
    });

    renderDcTokenUI();   // 页面初始化时按 localStorage 渲染绑定状态
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initDcToken);
  } else {
    initDcToken();       // 本脚本在 body 末尾，此时 DOM 已就绪
  }
})();

// ============================================================
// 【分区导航｜JS】本次只做结构与新增，未重排任何原有代码（避免 IIFE 执行时机
// 与 const 声明时序被破坏）。各分区实际位置如下：
//   分区 1 全局工具函数   → 搜 "// ---------- 工具 ----------"
//   分区 2 全局状态与常量 → 搜 STORAGE_KEY / DATA_VERSION / API_BASE
//   分区 3 Token 绑定模块 → 上方独立的脚本块（新增）
//   分区 4 游戏面板业务   → 搜 "// 亮点标签的三种配色"
//   分区 5 原有业务模块   → 待办 / 习惯 / 心情 / 打卡 / 便签 / 旅程 / AI
//   分区 6 页面初始化入口 → 搜 "【分区 6】"
// ============================================================
/* ============================================
   冉星 Novarise v4 - 主逻辑
   localStorage 键名: Novarise_data
   本次升级：
   1) 头像支持 emoji / 本地图片(Base64) / 网络URL
   2) 坚持历程改为"时间机器"：选日期可查看并编辑当天详情
   3) 【修改点】习惯与每日打卡合并为一个卡片，新增"新建习惯"弹窗
   4) 【修改点】卡片折叠时标题右侧显示概览数据（待办/习惯/心情）
   5) 【修改点】心情日历显示待办/打卡/心情事件小圆点，点击日期弹出当日详情弹窗
   ============================================ */
// ========== 【分区 2】全局状态与常量 ==========
const STORAGE_KEY = 'Novarise_data';
// 【本轮】数据版本号：旧数据读进来后由 migrateData 统一补齐字段并升到最新版本
// 【11.24】升为 2.4.11：本批新增 分类列表 / 按日便签 / 收藏分类 / 打卡日志 四个字段，
// 升级后旧存档会整体回写一次（migratedFrom 与新版本不等即触发），之后不再重复写存储
const DATA_VERSION = '2.4.12';
// 【2026.12.06 新增（R67）】网页端自己的版本号，只写这一处：
// 设置面板「关于」与报告页脚（R88）都从这里取，不许在模板里再手写一遍。
// 目录 2.8-多端上架 不变，本轮改动在 2.8 内 +1；将来复制出 2.9 目录时同步改成 2.9.0。
const APP_VERSION = '2.8.28';
const TODO_TYPES = ['工作', '生活', '学习', '效率', '项目', '其他'];

/* ============================================
   【11.24 新增】分类体系常量
   - 待办：事务导向，原 4 类（工作/生活/学习/其他）保留，新增「效率」「项目」，共 6 类
   - 习惯：养成导向，与待办异化，默认 6 类
   - 两者都允许用户自定义增删改，上限 8 个（含默认），「其他」作兜底分类
   ============================================ */
const DEFAULT_TODO_CATS = TODO_TYPES;   // 与 TODO_TYPES 同源，保留旧常量名给历史代码用
const DEFAULT_HABIT_CATS = ['健康', '学习', '工作', '生活', '成长', '兴趣'];
const HABIT_OTHER = '其他';           // 习惯分类被删除时的迁移目标（不在默认 6 类内，按需自动补）
const CAT_MAX = 8;                    // 分类数量上限（含默认）
const QUOTE_CATS = ['通用', '原创', '网络流行', '影视台词', '名人名言', '书籍语录'];
const ALL_CAT = '全部';                // 筛选栏「全部」项

/* ============================================
   【2026.12.02 新增】心情词表（台账 R10）
   依据罗素环形模型：效价（好 / 中 / 差）× 唤醒（高 / 中 / 低），
   九组各三个词，程度由轻到重。桌面版 core/mood_words.py 是同一份表，
   两端必须逐字一致，否则导出的备份在另一边会认不出词。
   数据形状：mood['YYYY-MM-DD'] = { word, valence, arousal, intensity, emoji, note }
   emoji 字段保留不删 —— 日历圆点、旧备份都还在读它。
   ============================================ */
const MOOD_LEVELS = [
  { key: 'good-high',  valence: '好', arousal: '高', words: ['来劲', '兴奋', '狂喜'], emoji: '🥳' },
  { key: 'good-mid',   valence: '好', arousal: '中', words: ['舒心', '开心', '雀跃'], emoji: '🙂' },
  { key: 'good-low',   valence: '好', arousal: '低', words: ['放松', '安宁', '惬意'], emoji: '😌' },
  { key: 'plain-high', valence: '中', arousal: '高', words: ['警觉', '忙碌', '紧绷'], emoji: '😐' },
  { key: 'plain-mid',  valence: '中', arousal: '中', words: ['平稳', '平常', '平淡'], emoji: '😐' },
  { key: 'plain-low',  valence: '中', arousal: '低', words: ['慵懒', '放空', '困倦'], emoji: '😴' },
  { key: 'bad-high',   valence: '差', arousal: '高', words: ['烦躁', '恼火', '愤怒'], emoji: '😡' },
  { key: 'bad-mid',    valence: '差', arousal: '中', words: ['失落', '沮丧', '难过'], emoji: '😔' },
  { key: 'bad-low',    valence: '差', arousal: '低', words: ['疲惫', '无力', '消沉'], emoji: '😢' },
];
const MOOD_AROUSAL_ORDER = ['高', '中', '低'];
const MOOD_VALENCE_ORDER = ['好', '中', '差'];
const MOOD_INTENSITY_LABEL = ['轻', '中', '重'];

/* 【2026.12.02 新增 R17】心情页只摆一排 7 个常用词，每个词自带 emoji。
   27 词九宫格保留在 MOOD_LEVELS 里给旧数据反查、报告说明用，不再上屏。
   桌面版 core/mood_words.py 的 PICK_WORDS 是同一条表，两端逐字一致。 */
const MOOD_PICKS = [
  { word: '兴奋', emoji: '🤩', valence: '好', arousal: '高', intensity: 3 },
  { word: '开心', emoji: '😄', valence: '好', arousal: '中', intensity: 2 },
  { word: '平静', emoji: '🙂', valence: '好', arousal: '低', intensity: 1 },
  { word: '平淡', emoji: '😐', valence: '中', arousal: '中', intensity: 1 },
  { word: '烦躁', emoji: '😤', valence: '差', arousal: '高', intensity: 2 },
  { word: '失落', emoji: '😔', valence: '差', arousal: '中', intensity: 2 },
  { word: '疲惫', emoji: '😪', valence: '差', arousal: '低', intensity: 2 },
];
const MOOD_CUSTOM_EMOJI = '✍️';
const MOOD_CUSTOM_MAX = 12;
// 旧数据只有表情时按这张表兜一个词，查不到就留空，不硬猜
const EMOJI_TO_WORD = {
  '😄': '开心', '🥳': '狂喜', '🙂': '舒心', '😌': '安宁',
  '😐': '平常', '😔': '失落', '😢': '难过', '😡': '愤怒', '😴': '困倦',
};
function moodInfoOfWord(word) {
  const p = MOOD_PICKS.find(x => x.word === word);
  if (p) return { ...p };
  for (const lv of MOOD_LEVELS) {
    const i = lv.words.indexOf(word);
    if (i >= 0) return { valence: lv.valence, arousal: lv.arousal, intensity: i + 1, emoji: lv.emoji, key: lv.key };
  }
  return null;
}
function moodEmojiOf(entry) {
  if (!entry || typeof entry !== 'object') return '';
  const e = String(entry.emoji || '').trim();
  if (e) return e;
  const w = String(entry.word || '').trim();
  if (!w) return '';
  const info = moodInfoOfWord(w);
  return info && info.emoji ? info.emoji : MOOD_CUSTOM_EMOJI;
}
function moodWordOf(entry) {
  if (!entry || typeof entry !== 'object') return '';
  const w = String(entry.word || '').trim();
  if (w) return w;
  return EMOJI_TO_WORD[String(entry.emoji || '').trim()] || '';
}

// 取当前可用的分类列表：优先用用户自定义后的存档，缺省回落默认
function todoCats() {
  return (data && Array.isArray(data.todoCats) && data.todoCats.length) ? data.todoCats : DEFAULT_TODO_CATS;
}
function habitCats() {
  return (data && Array.isArray(data.habitCats) && data.habitCats.length) ? data.habitCats : DEFAULT_HABIT_CATS;
}
// 分类清洗：去空、去重、截断到上限；forceOther=true 时保证兜底分类「其他」存在
function sanitizeCats(rawList, defaultList, forceOther) {
  let list = Array.isArray(rawList) ? rawList.filter(x => typeof x === 'string' && x.trim()) : [];
  list = list.map(x => x.trim()).filter((x, i, arr) => arr.indexOf(x) === i);
  if (list.length === 0) list = defaultList.slice();
  if (forceOther && !list.includes(HABIT_OTHER)) {
    if (list.length < CAT_MAX) list.push(HABIT_OTHER);
  }
  return list.slice(0, CAT_MAX);
}

// 判断 avatar 是 emoji 还是图片（Base64 data:image/... 或 http(s) URL）
function isImageAvatar(avatar) {
  if (!avatar) return false;
  return avatar.startsWith('data:image/') || avatar.startsWith('http://') || avatar.startsWith('https://');
}

// ---------- 默认数据 ----------
function defaultData() {
  return {
    version: DATA_VERSION,      // 【本轮】数据结构版本号，写入时随数据一起存进 localStorage
    nickname: '小伙伴',
    avatar: '😊',           // 可以是 emoji 字符串，也可以是 data:image/... 或 URL
    themeColor: '#6CB4EE', darkMode: false,
    modules: { todo:true, habit:true, mood:true, checkin:true, quote:true, note:true, journey:true },
    todoViewMode: 'date',
    todoSearch: '',
    todos: [],
    checkins: [
      { id:'c1', name:'喝水', emoji:'💧', target:8, count:0, countDate:'', streak:0, lastDate:'' },
      { id:'c2', name:'运动', emoji:'🏃', target:1, count:0, countDate:'', streak:0, lastDate:'' },
      { id:'c3', name:'阅读', emoji:'📚', target:1, count:0, countDate:'', streak:0, lastDate:'' },
      { id:'c4', name:'早睡', emoji:'😴', target:1, count:0, countDate:'', streak:0, lastDate:'' },
    ],
    checkinViewMode: 'list',
    // 【11.24 新增】习惯卡分类筛选 + 查看日期（空 = 今天，非今天只读）
    checkinFilterCat: ALL_CAT,
    checkinViewDate: '',
    // 【11.24 新增】打卡日志：{ 'YYYY-MM-DD': { 习惯id: 次数 } }，供历史日期回看
    checkinLog: {},
    // 【2026.12.18 增】按天情况：{ 'YYYY-MM-DD': { kind: '补记' } }，与桌面 checkinNote 同名同形
    checkinNote: {},
    // 【11.24 新增】分类列表（可增删改，上限 8）
    todoCats: DEFAULT_TODO_CATS.slice(),
    habitCats: DEFAULT_HABIT_CATS.slice(),
    mood: {},
    // 【11.24 新增】customText：当前自定义句子；favFilter：我的收藏分类筛选
    quote: { currentIdx: 0, favorites: [], customText: '', favFilter: ALL_CAT },
    note: '',
    // 【11.24 新增】按日期保存的便签；noteDate 为空表示跟随今天
    notes: {},
    noteDate: '',
  };
}

const QUOTES = [
  '今天也要好好吃饭，好好睡觉。','慢慢来，比较快。','你已经做得很好了。',
  '生活明朗，万物可爱。','保持热爱，奔赴山海。','今日事，今日毕。',
  '健康是1，其他都是0。','阅读是一座随身携带的避难所。','运动是治愈一切的良药。',
  '早睡早起，赛过人参补身体。','别着急，你想要的岁月都会给你。','今天的努力，是明天的实力。',
  '温柔半两，从容一生。','愿你眼里有光，心中有梦。','每一天都是新的开始。',
  '好好爱自己，是终身浪漫的开始。','做一个温暖的人，像星星一样。','把日子过成诗，把生活过成画。',
  '心若向阳，无畏悲伤。','你笑起来真好看，像春天的花一样。',
];
// 报告模块（core/report.js）要按 currentIdx 取同一句，const 挂不到 window，单独导出一次
window.QUOTES = QUOTES;

// ---------- 数据兼容迁移 ----------
function migrateData(raw) {
  const d = defaultData();
  if (!raw || typeof raw !== 'object') return d;
  const m = { ...d, ...raw };
  // 【本轮】记下旧版本号：老数据这里是没有 version 字段的，方便排查迁移来源
  const fromVersion = (typeof raw.version === 'string' && raw.version) ? raw.version : '0.0';

  // 【11.24 新增】分类列表迁移：必须排在 todos / checkins 的字段校验之前，
  // 否则用户自定义的分类会被当作非法值重置成「其他」，等于把人家建的分类删了。
  m.todoCats = sanitizeCats(raw.todoCats, DEFAULT_TODO_CATS, true);
  m.habitCats = sanitizeCats(raw.habitCats, DEFAULT_HABIT_CATS, false);

  // todos
  if (Array.isArray(m.todos)) {
    m.todos = m.todos.map(t => ({
      id: t.id !== undefined ? t.id : 't' + Date.now() + Math.random(),
      text: t.text || '',
      done: !!t.done,
      date: (t.date && /^\d{4}-\d{2}-\d{2}$/.test(t.date)) ? t.date : todayStr(),
      // 【11.24 改】校验基准由固定 4 类改为当前分类列表，自定义分类不会被重置
      type: (t.type && m.todoCats.includes(t.type)) ? t.type : '其他',
    }));
  } else m.todos = [];

  // checkins
  let checkins = [];
  if (Array.isArray(m.checkins)) {
    checkins = m.checkins.map(c => ({
      id: c.id || 'c' + Date.now() + Math.random(),
      name: c.name || '习惯', emoji: c.emoji || '⭐',
      target: typeof c.target === 'number' && c.target > 0 ? c.target : 1,
      count: typeof c.count === 'number' ? c.count : 0,
      countDate: c.countDate || '',
      streak: typeof c.streak === 'number' ? c.streak : 0,
      lastDate: c.lastDate || '',
      // 【修改点】保留新建习惯弹窗写入的分类与长期计划天数
      // 【11.24 改】分类校验：存量数据缺分类或仍挂在旧默认「其他」上的，统一归入「生活」
      category: (typeof c.category === 'string' && m.habitCats.includes(c.category)) ? c.category : '生活',
      planDays: typeof c.planDays === 'number' && c.planDays > 0 ? c.planDays : 0,
    }));
  }
  if (Array.isArray(m.habits)) {
    m.habits.forEach(h => {
      if (checkins.some(c => c.name === h.name)) return;
      checkins.push({
        id: h.id || 'c' + Date.now() + Math.random(),
        name: h.name || '习惯', emoji: h.emoji || '⭐',
        target: 1, count: 0, countDate: '',
        streak: typeof h.streak === 'number' ? h.streak : 0,
        lastDate: h.lastDate || '',
        category: '生活', planDays: 0,
      });
    });
  }
  if (m.water && Array.isArray(m.water.items)) {
    m.water.items.forEach(w => {
      if (checkins.some(c => c.name === w.name)) return;
      checkins.push({
        id: w.id || 'c' + Date.now() + Math.random(),
        name: w.name || '饮品', emoji: w.emoji || '🥤',
        target: typeof w.target === 'number' && w.target > 0 ? w.target : 8,
        count: typeof w.count === 'number' ? w.count : 0,
        countDate: m.water.date || '',
        streak: 0, lastDate: '',
        category: '生活', planDays: 0,
      });
    });
  }
  m.checkins = checkins;
  // 【本轮】防丢数据：老数据里 checkins 被写成 null / 空数组等异常值时，
  // 上面会得到一个空数组，卡片就成了空白。这里只在「三种来源字段全都没内容」时回落默认习惯。
  const hadCheckinSource =
    (Array.isArray(raw.checkins) && raw.checkins.length > 0) ||
    (Array.isArray(raw.habits) && raw.habits.length > 0) ||
    (raw.water && Array.isArray(raw.water.items) && raw.water.items.length > 0);
  if (checkins.length === 0 && !hadCheckinSource) {
    checkins = JSON.parse(JSON.stringify(d.checkins));   // 深拷贝默认习惯，避免和默认对象共享引用
  }
  m.checkins = checkins;
  m.checkinViewMode = m.checkinViewMode === 'stack' ? 'stack' : 'list';
  // 【11.24 新增】习惯卡筛选分类 / 查看日期兜底（日期非法时回落今天）
  m.checkinFilterCat = (typeof m.checkinFilterCat === 'string' && m.checkinFilterCat) ? m.checkinFilterCat : ALL_CAT;
  m.checkinViewDate = (typeof m.checkinViewDate === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(m.checkinViewDate)) ? m.checkinViewDate : '';
  // 【11.24 新增】打卡日志兜底（旧数据没有这个字段，给空对象即可）
  if (!m.checkinLog || typeof m.checkinLog !== 'object' || Array.isArray(m.checkinLog)) m.checkinLog = {};
  // 【2026.12.18 增】按天情况（补记/请假/…）同样兜底：导入的报告或老数据里可能是数组/字符串，
  // 不校正的话后面按日期取值会静默失效（标过的情况看着就没了）。
  if (!m.checkinNote || typeof m.checkinNote !== 'object' || Array.isArray(m.checkinNote)) m.checkinNote = {};
  delete m.habits; delete m.water;

  if (!m.mood || typeof m.mood !== 'object') m.mood = {};

  if (!m.quote || typeof m.quote !== 'object') m.quote = { currentIdx: 0, favorites: [], customText: '', favFilter: ALL_CAT };
  if (!Array.isArray(m.quote.favorites)) m.quote.favorites = [];
  if (typeof m.quote.currentIdx !== 'number') m.quote.currentIdx = 0;
  if (m.favoriteQuote && typeof m.favoriteQuote === 'string' && m.favoriteQuote) {
    if (!m.quote.favorites.some(f => f.text === m.favoriteQuote)) {
      m.quote.favorites.push({ text: m.favoriteQuote, date: todayStr() });
    }
    delete m.favoriteQuote;
  }
  if (typeof m.currentQuoteIdx === 'number' && !m.quote.currentIdx) {
    m.quote.currentIdx = m.currentQuoteIdx;
    delete m.currentQuoteIdx;
  }
  // 【11.24 新增】收藏项结构规范化：存量收藏没有分类字段，一律归「通用」，内容与日期原样保留
  m.quote.favorites = m.quote.favorites.map(f => ({
    text: (f && typeof f.text === 'string') ? f.text : '',
    date: (f && typeof f.date === 'string' && f.date) ? f.date : todayStr(),
    cat: (f && typeof f.cat === 'string' && QUOTE_CATS.includes(f.cat)) ? f.cat : '通用',
    src: (f && typeof f.src === 'string') ? f.src : '',
  })).filter(f => f.text);
  // 当前自定义句子 / 收藏筛选分类兜底
  if (typeof m.quote.customText !== 'string') m.quote.customText = '';
  if (typeof m.quote.favFilter !== 'string' || !m.quote.favFilter) m.quote.favFilter = ALL_CAT;

  // 【11.24 新增】便签改为按日期存储：旧版单一 note 迁到今天，内容与自动保存体验都不变
  if (!m.notes || typeof m.notes !== 'object' || Array.isArray(m.notes)) m.notes = {};
  if (typeof m.note !== 'string') m.note = '';
  if (m.note.trim() && typeof m.notes[todayStr()] !== 'string') m.notes[todayStr()] = m.note;
  m.noteDate = (typeof m.noteDate === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(m.noteDate)) ? m.noteDate : '';

  // avatar 兼容：旧数据一定是 emoji 字符串；如果是图片 URL/base64 也保留
  if (!m.avatar || typeof m.avatar !== 'string') m.avatar = '😊';

  m.modules = { ...d.modules, ...(raw.modules || {}) };

  // 【本轮】迁移收尾：无论旧数据缺多少字段，这里都会被 {...d, ...raw} 补齐，
  // 再统一盖成当前版本号，下次读取走的就是完整结构，不会因为缺字段丢数据
  m.version = DATA_VERSION;
  m.migratedFrom = fromVersion;      // 记录这次是从哪一版迁过来的
  return m;
}

// ---------- 数据读写 ----------
let data;
let calYear, calMonth, selectedMoodDate;
let journeyDate;  // 坚持历程当前查看的日期

function loadData() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (raw) {
      data = migrateData(JSON.parse(raw));
      // 【本轮】老数据迁移完立刻回写一次：把补齐的字段和 version:'2.4' 落盘，
      // 下次打开就是完整结构；已经是 2.4 的不重复写，避免每次启动都动存储
      if (data.migratedFrom !== DATA_VERSION) saveData();
      return;
    }
  } catch(e) { console.warn('读取失败', e); }
  data = defaultData();
}
function saveData() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(data));
    /* 【2026.12.18 增，台账 R194】写库版本号：所有写点都不用自己记，这里统一 +1。
       刷新时用它判「渲染期间数据又被改了」（见下面的 refreshViews / core/audit.js）。 */
    if (window.NvAudit) NvAudit.bump('save');
    return true;
  }
  catch(e) {
    console.warn('保存失败', e);
    if (typeof showToast === 'function') showToast('保存失败：存储空间已满，请先导出备份');
    return false;
  }
}

/* 【2026.12.18 增，台账 R194 / T151】数据变了只调这一个：四个视图 + 卡片概览，
   外加帧守卫（渲染前后比对 rev，渲染中又被写就再刷一次，最多两轮就停，绝不循环）。

   为什么不再手写一串 render：原来 12 个写点各抄一份「4~5 个 render」的串，
   以后加一个新视图得回头改 12 处，这正是屎山的起点；现在只改这里一行。
   为什么不直接用 refreshAll()：那个是「启动 / 换主题」的全量刷新，会连
   applyTheme、renderHeader（头像与问候语）、renderQuote、renderNote 一起重绘，
   写点用它既慢又会闪。两个函数分工固定：写点 → refreshViews，启动/换主题 → refreshAll。 */
function refreshViews(why) {
  var A = (typeof window !== 'undefined' && window.NvAudit) ? window.NvAudit : null;
  for (var tries = 0; ; tries++) {
    if (A) A.beginFrame(why || '写点');
    renderTodos(); renderCheckins(); renderMoodCalendar(); renderJourney(); updateCardOverviews();
    if (!A) return;
    var r = A.endFrame(['calendar', 'journey']);
    if (!r.stale || tries >= 1) return;
  }
}

/* ============================================
   【新增】每日数据快照：防误删、防写坏
   —— 每天首次打开时，把当时的完整 data 存一份到 localStorage；
      滚动保留最近 SNAP_KEEP 天；设置面板里可挑选某天恢复。
      独立键名 Novarise_snap_YYYY-MM-DD，不参与主数据、不加进 data 结构。
   ============================================ */
const SNAP_PREFIX = 'Novarise_snap_';
const SNAP_KEEP = 7;

function snapKeyOf(day) { return SNAP_PREFIX + day; }

function listSnapshots() {
  const out = [];
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const k = localStorage.key(i);
      if (!k || k.indexOf(SNAP_PREFIX) !== 0) continue;
      const day = k.slice(SNAP_PREFIX.length);
      if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) continue;   // 跳过恢复用的临时键
      let obj = null;
      try { obj = JSON.parse(localStorage.getItem(k) || 'null'); } catch (e) { obj = null; }
      out.push({ day: day, ts: (obj && obj.ts) || 0, ok: !!(obj && obj.data) });
    }
  } catch (e) { /* 隐私模式下读不到就当作没有 */ }
  out.sort(function (a, b) { return a.day < b.day ? 1 : -1; });
  return out;
}

function pruneSnapshots() {
  const list = listSnapshots();
  for (let i = SNAP_KEEP; i < list.length; i++) {
    try { localStorage.removeItem(snapKeyOf(list[i].day)); } catch (e) {}
  }
}

// force=true 时覆盖当天已有的快照（恢复数据前用它保底）
function writeSnapshot(force) {
  const day = todayStr();
  const key = snapKeyOf(day);
  try {
    if (!force && localStorage.getItem(key)) return true;   // 今天已经存过，不重复写
    const payload = JSON.stringify({ ts: Date.now(), version: DATA_VERSION, data: data });
    try {
      localStorage.setItem(key, payload);
    } catch (full) {
      // 空间不够：先淘汰最旧一份再试一次
      const list = listSnapshots();
      if (list.length) { try { localStorage.removeItem(snapKeyOf(list[list.length - 1].day)); } catch (e) {} }
      localStorage.setItem(key, payload);
    }
    pruneSnapshots();
    return true;
  } catch (e2) {
    if (typeof showToast === 'function') showToast('存储已满，今日快照未保存，请先导出备份');
    return false;
  }
}

function restoreSnapshot(day) {
  let obj = null;
  try { obj = JSON.parse(localStorage.getItem(snapKeyOf(day)) || 'null'); } catch (e) { obj = null; }
  if (!obj || !obj.data) { showToast('这份快照已失效'); return; }
  if (!confirm('用 ' + day + ' 的快照覆盖当前数据？当前数据会先存进今天的快照。')) return;
  writeSnapshot(true);                       // 先把现状保一份，别把退路也盖掉
  data = migrateData(obj.data);
  saveData();
  refreshAll();
  showToast('已恢复到 ' + day + ' 的快照');
}

function renderSnapOptions() {
  const sel = document.getElementById('snapSelect');
  const desc = document.getElementById('snapDesc');
  if (!sel) return;
  const list = listSnapshots();
  sel.innerHTML = '';
  if (!list.length) {
    const o = document.createElement('option');
    o.value = '';
    o.textContent = '暂无快照';
    sel.appendChild(o);
    if (desc) desc.textContent = '每天首次打开自动存一份，保留最近 7 天';
    return;
  }
  list.forEach(function (s, i) {
    const o = document.createElement('option');
    o.value = s.day;
    o.textContent = (i === 0 ? '最新 ' : '') + s.day.slice(5).replace('-', '.');
    sel.appendChild(o);
  });
  if (desc) desc.textContent = '已存 ' + list.length + ' 份，今天已自动保存';
}

// 跨天清零 count
function normalizeCheckins() {
  const today = todayStr();
  data.checkins.forEach(c => {
    if (c.countDate !== today) {
      c.count = 0;
      c.countDate = today;
    }
  });
}

// ---------- 头像渲染（统一处理 emoji / 图片） ----------
function renderAvatar(el) {
  if (!el) return;
  const a = data.avatar || '😊';
  if (isImageAvatar(a)) {
    el.innerHTML = `<img src="${escapeHtml(a)}" alt="头像" onerror="this.parentElement.textContent='😊'">`;
  } else {
    el.textContent = a;
  }
}

// ---------- 顶部 ----------
function renderHeader() {
  const h = new Date().getHours();
  let g = '你好';
  if (h<6) g='夜深了'; else if (h<11) g='早上好'; else if (h<14) g='中午好';
  else if (h<18) g='下午好'; else g='晚上好';
  document.getElementById('greetingText').textContent = g + '，' + data.nickname;
  renderAvatar(document.getElementById('avatar'));
  const d = new Date(), w = ['日','一','二','三','四','五','六'];
  document.getElementById('dateText').textContent =
    `${d.getFullYear()}年${d.getMonth()+1}月${d.getDate()}日 星期${w[d.getDay()]}`;
}

// ---------- 主题 ----------
function applyTheme() {
  document.documentElement.style.setProperty('--primary', data.themeColor);
  const rgb = hexToRgb(data.themeColor);
  document.documentElement.style.setProperty('--primary-rgb', `${rgb.r}, ${rgb.g}, ${rgb.b}`);
  if (data.darkMode) {
    document.documentElement.style.setProperty('--primary-light', `rgba(${rgb.r},${rgb.g},${rgb.b},0.22)`);
    document.documentElement.setAttribute('data-theme','dark');
    document.getElementById('themeToggle').textContent = '☀️';
  } else {
    document.documentElement.style.setProperty('--primary-light', `rgba(${rgb.r},${rgb.g},${rgb.b},0.13)`);
    document.documentElement.removeAttribute('data-theme');
    document.getElementById('themeToggle').textContent = '🌙';
  }
}

/* ============================================
   待办
   ============================================ */
// 【本轮新增】多选批量状态：active=是否处于批量管理态，selected=已勾选的待办 id（统一按字符串比较）
const todoBatch = { active: false, selected: new Set() };
/* 2026.12.07 加：分组展开状态。以前只存在 DOM 的 .expanded class 上，
   renderTodos() 每次 innerHTML 重写就全丢——勾一条待办，展开的组会自己收起，
   条目凭空消失，滚动位置也跟着乱。现在展开/收起同步记在内存里，
   重渲染按它出 class，勾选后仍是原来那副样子。 */
const todoGroupOpen = {};

// 【本轮改】全页只保留一个日期框 #todoDate：它既是新待办的日期，也是下方列表的筛选日期
// 空值 = 全部待办；有值 = 仅该日；有关键词时仍走全量文本匹配（关键词优先）
function todoFilterValue() {
  const el = document.getElementById('todoDate');
  return el && el.value ? el.value : '';
}
function getVisibleTodos() {
  const q = (data.todoSearch || '').trim().toLowerCase();
  const date = todoFilterValue();
  // 【2026.12.02 修复 R01-范围】以前是二选一：有搜索词就整段忽略日期，
  // 结果「选今天 + 搜工作」会把昨天的也列出来，显示的条数和管理范围对不上。
  // 改成交集：日期 ∩ 关键词，只有其中一个条件时就是它本身。
  let list = data.todos;
  if (date) list = list.filter(t => t.date === date);
  if (q) list = list.filter(t => t.text.toLowerCase().includes(q));
  return list.slice();
}
function renderTodos() {
  const c = document.getElementById('todoContainer');
  const prevScroll = c ? c.scrollTop : 0;
  const list = getVisibleTodos();
  const searching = !!(data.todoSearch || '').trim();
  const filterDate = todoFilterValue();
  if (list.length === 0) {
    // 【本轮改】空状态按筛选来源分开：搜索无结果 / 选中的某天为空 / 全部为空
    let emoji = '🎉', text = '今天还没有待办，享受轻松时光';
    if (searching) { emoji = '🔍'; text = '没有找到匹配的待办'; }
    else if (filterDate) { emoji = '📅'; text = '这天没有待办'; }
    c.innerHTML = `<div class="empty-state"><span class="emoji">${emoji}</span>${text}</div>`;
  } else if (searching) {
    c.innerHTML = list.map(t => `
      <div class="search-result-item" data-item-id="${t.id}">
        <div class="todo-select-box ${todoBatch.selected.has(String(t.id))?'checked':''}" data-select-id="${t.id}"></div>
        <div class="todo-checkbox ${t.done?'checked':''}" data-todo-id="${t.id}"></div>
        <span class="todo-text ${t.done?'done':''}">${escapeHtml(t.text)}</span>
        <span class="todo-date-tag">${t.date.slice(5)} · ${escapeHtml(t.type)}</span>
        <button class="todo-del" data-todo-del="${t.id}">✕</button>
      </div>`).join('');
  } else if (data.todoViewMode === 'date') {
    c.innerHTML = renderByDate(list);
  } else {
    c.innerHTML = renderByType(list);
  }
  // 【本轮改】统计改为跟随筛选结果，不再另按"今天及未来"算一套
  const total = list.length, done = list.filter(t => t.done).length;
  const pct = total === 0 ? 0 : Math.round(done/total*100);
  document.getElementById('todoProgress').style.width = pct + '%';
  document.getElementById('todoProgressText').textContent = `${done} / ${total}（${pct}%）`;
  // 【11.24 新增】分类下拉跟随当前分类列表重建，分类增删改后无需手动刷新
  renderTodoCatOptions();
  // 【本轮新增】批量分类下拉同步 + 列表高度约束 + 多选计数同步
  renderBatchCatOptions();
  // 【2026.12.02 修复 R01-范围】批量管理时把分组全部展开：
  // 收起状态下条目只是 max-height:0，看不见却能被全选带走，属于「管了没显示的」
  if (todoBatch.active && c) {
    c.querySelectorAll('.todo-group').forEach(g => {
      g.classList.add('expanded');
      todoGroupOpen[g.dataset.group] = true;   // 2026.12.07：退出批量后保持展开，别又收回去
      const ic = g.querySelector('[data-toggle-icon]');
      if (ic) ic.textContent = '▾';
    });
  }
  refreshBatchUI();
  // 2026.12.07 改：先还原滚动位置，再量高度。
  // measureTodoListHeight() 用 c.scrollTop 校正第 3 条的实距（第 1109 行），
  // 顺序反了会按 0 去量、把列表截短，恢复的位置又会被夹住，看着就是「自己滑走」。
  if (c) c.scrollTop = prevScroll;
  measureTodoListHeight();
  if (c) c.scrollTop = prevScroll;
}
function renderByDate(todos) {
  const byDate = {};
  todos.forEach(t => { if (!byDate[t.date]) byDate[t.date] = []; byDate[t.date].push(t); });
  return Object.keys(byDate).sort().map(date => {
    const list = byDate[date];
    const doneCount = list.filter(t => t.done).length;
    const isToday = date === todayStr();
    const label = isToday ? '今天' : formatDateCN(date);
    const byType = {};
    list.forEach(t => { if (!byType[t.type]) byType[t.type] = []; byType[t.type].push(t); });
    // 【11.24 改】分组顺序跟随当前分类列表；列表外的历史类型排在最后，避免数据不显示
    const cats = todoCats();
    const order = cats.concat(Object.keys(byType).filter(type => !cats.includes(type)));
    const subs = order.filter(type => byType[type]).map(type =>
      `<div class="todo-subgroup"><div class="todo-subgroup-title"># ${type}</div>${byType[type].map(todoItemHtml).join('')}</div>`
    ).join('');
    return `<div class="todo-group${todoGroupOpen[date] ? ' expanded' : ''}" data-group="${date}">
      <div class="todo-group-header" data-toggle="${date}">
        <span class="todo-group-title">📅 ${label}${isToday?'':' <span style="font-weight:400;color:var(--text-secondary);font-size:11px">'+date+'</span>'}</span>
        <span class="todo-group-meta"><span class="todo-group-badge">${doneCount}/${list.length}</span><span data-toggle-icon="${date}">${todoGroupOpen[date] ? '▾' : '▸'}</span></span>
      </div>
      <div class="todo-group-body">${subs}</div>
    </div>`;
  }).join('');
}
function renderByType(todos) {
  const byType = {};
  todos.forEach(t => { if (!byType[t.type]) byType[t.type] = []; byType[t.type].push(t); });
  const icons = { '工作':'💼','生活':'🏠','学习':'📖','效率':'⚡','项目':'🎯','其他':'📌' };
  // 【11.24 改】按当前分类列表遍历，新增的「效率」「项目」与自定义分类都会成组显示
  const cats = todoCats();
  const order = cats.concat(Object.keys(byType).filter(type => !cats.includes(type)));
  return order.filter(type => byType[type]).map(type => {
    const list = byType[type];
    const doneCount = list.filter(t => t.done).length;
    const byDate = {};
    list.forEach(t => { if (!byDate[t.date]) byDate[t.date] = []; byDate[t.date].push(t); });
    const subs = Object.keys(byDate).sort().map(date => {
      const isToday = date === todayStr();
      return `<div class="todo-subgroup"><div class="todo-subgroup-title">🗓 ${isToday?'今天':formatDateCN(date)}</div>${byDate[date].map(todoItemHtml).join('')}</div>`;
    }).join('');
    return `<div class="todo-group${todoGroupOpen['type_'+type] ? ' expanded' : ''}" data-group="type_${type}">
      <div class="todo-group-header" data-toggle="type_${type}">
        <span class="todo-group-title">${icons[type]||'📌'} ${type}</span>
        <span class="todo-group-meta"><span class="todo-group-badge">${doneCount}/${list.length}</span><span data-toggle-icon="type_${type}">${todoGroupOpen['type_'+type] ? '▾' : '▸'}</span></span>
      </div>
      <div class="todo-group-body">${subs}</div>
    </div>`;
  }).join('');
}
function todoItemHtml(t) {
  const sel = todoBatch.selected.has(String(t.id));
  // 【本轮改】加多选格与拖动手柄：多选格只在 select-mode 显示，手柄位置在删除按钮之前
  return `<div class="todo-item" data-item-id="${t.id}">
    <div class="todo-select-box ${sel?'checked':''}" data-select-id="${t.id}"></div>
    <div class="todo-checkbox ${t.done?'checked':''}" data-todo-id="${t.id}"></div>
    <span class="todo-text ${t.done?'done':''}">${escapeHtml(t.text)}</span>
    <span class="todo-drag-handle" data-drag-handle="${t.id}" title="按住拖动调整组内顺序">⋮⋮</span>
    <button class="todo-del" data-todo-del="${t.id}">✕</button>
  </div>`;
}
function addTodo() {
  const input = document.getElementById('todoInput');
  const text = input.value.trim();
  if (!text) return;
  const dateInput = document.getElementById('todoDate');
  const date = (dateInput && dateInput.value) ? dateInput.value : todayStr();
  data.todos.push({ id:'t'+Date.now(), text, done:false, date, type:document.getElementById('todoTypeSelect').value });
  input.value = ''; input.blur();
  // 【本轮改】日期框兼作列表筛选，新增后不再重置为今天，新条目直接落在当前选中的日期里
  // 【修改点】实时刷新：新增待办后同步刷新打卡卡片与日历圆点
  saveData(); refreshViews();
  showToast('已添加');
}
const debouncedAddFromBlur = debounce(() => {
  const input = document.getElementById('todoInput');
  if (input.value.trim()) addTodo();
}, 400);
function handleTodoClick(e) {
  // 【本轮新增】多选态优先：点任意条目 / 多选格即切换勾选，
  // 完成状态切换、单条删除、拖动均在多选态下屏蔽
  if (todoBatch.active) {
    const row = e.target.closest('[data-item-id]');
    if (row) { toggleBatchSelect(row.dataset.itemId); return; }
    return;
  }
  const ck = e.target.closest('[data-todo-id]');
  if (ck) {
    const t = data.todos.find(x => String(x.id) === String(ck.dataset.todoId));
    if (t) { t.done = !t.done; saveData(); refreshViews(); }
    return;
  }
  const del = e.target.closest('[data-todo-del]');
  if (del) {
    data.todos = data.todos.filter(x => String(x.id) !== String(del.dataset.todoDel));
    // 【修改点】实时刷新：待办删除后同步日历圆点
    saveData(); refreshViews();
  }
}
function handleGroupToggle(e) {
  const hdr = e.target.closest('[data-toggle]');
  if (!hdr) return;
  const g = hdr.parentElement;
  g.classList.toggle('expanded');
  const icon = g.querySelector('[data-toggle-icon]');
  if (icon) icon.textContent = g.classList.contains('expanded') ? '▾' : '▸';
  // 2026.12.07 加：状态存内存，勾选/增删触发的重渲染不再把组收回去
  todoGroupOpen[hdr.dataset.toggle] = g.classList.contains('expanded');
}
/* 2026.12.02 新增（R13）：自定义确认框。
   原生 confirm 改不了按钮顺序，也做不到「点窗口外侧 = 取消」，
   样式还和整站不一致，所以自建一个：取消在左、确认在右。 */
let confirmResolve = null;
function askConfirm(text, okText, title) {
  return new Promise(resolve => {
    const mask = document.getElementById('confirmMask');
    if (!mask) { resolve(window.confirm(text)); return; }   // DOM 缺了就退回原生，别把功能卡死
    document.getElementById('confirmTitle').textContent = title || '确认';
    document.getElementById('confirmText').textContent = text;
    document.getElementById('confirmOk').textContent = okText || '确认';
    confirmResolve = resolve;
    mask.style.display = 'flex';
  });
}
function closeConfirm(ok) {
  const mask = document.getElementById('confirmMask');
  if (mask) mask.style.display = 'none';
  const fn = confirmResolve;
  confirmResolve = null;
  if (fn) fn(!!ok);
}
async function clearDone() {
  const today = todayStr();
  const hit = data.todos.filter(t => t.date === today && t.done).length;
  if (!hit) { showToast('今天没有已完成的待办'); return; }
  const ok = await askConfirm(`确认清除今天已完成的 ${hit} 条待办吗？清除后不可恢复。`, '清除', '清空已完成');
  if (!ok) return;
  data.todos = data.todos.filter(t => !(t.date === today && t.done));
  // 【修改点】实时刷新
  saveData(); refreshViews();
  showToast('已清空今日已完成');
}
// 【本轮新增】清除按钮：只删“当前选定日期”的全部待办，其他日期不受影响；删前必须二次确认
function clearDateTodos() {
  const ds = todoFilterValue();
  if (!ds) { showToast('请先选定要清除的日期'); return; }
  const hit = data.todos.filter(t => t.date === ds);
  if (!hit.length) { showToast('这天没有待办'); return; }
  // 今天只写 MM.DD；其余日期带年份，避免去年/明年同月同日混淆
  const isToday = ds === todayStr();
  const label = isToday ? ds.slice(5).replace('-', '.') : ds.replace(/-/g, '.');
  if (!confirm(`是否确认清除 ${label} 的所有待办？`)) return;
  data.todos = data.todos.filter(t => t.date !== ds);
  saveData();
  refreshViews();
  showToast(`已清除 ${label} 的待办`);
}

/* ============================================
   【本轮新增】多选批量 · 组内手动排序 · 列表高度约束
   ============================================ */
function enterBatchMode() {
  todoBatch.active = true;
  todoBatch.selected.clear();
  const card = document.getElementById('card-todo');
  if (card) card.classList.add('select-mode');
  refreshBatchUI();
  renderTodos();
}
function exitBatchMode() {
  todoBatch.active = false;
  todoBatch.selected.clear();
  const card = document.getElementById('card-todo');
  if (card) card.classList.remove('select-mode');
  refreshBatchUI();
  renderTodos();
}
function toggleBatchSelect(id) {
  const k = String(id);
  if (todoBatch.selected.has(k)) todoBatch.selected.delete(k);
  else todoBatch.selected.add(k);
  const on = todoBatch.selected.has(k);
  // 只切换对应勾选格，不整表重渲染，避免列表跳动
  document.querySelectorAll(`[data-select-id="${k}"]`).forEach(el => el.classList.toggle('checked', on));
  refreshBatchUI();
}
function refreshBatchUI() {
  const n = todoBatch.selected.size;
  let total = 0;
  try { total = getVisibleTodos().length; } catch(e) { total = 0; }
  const cnt = document.getElementById('todoBatchCount');
  // 【2026.12.02 修复 R01-范围】把「当前列表共几条」写在批量栏上，
  // 让用户一眼看出这次操作管的是哪一批，不是全部待办
  if (cnt) cnt.textContent = `已选 ${n} / 列表 ${total} 条`;
  const all = document.getElementById('todoBatchSelectAll');
  if (all) {
    all.textContent = (total > 0 && n >= total) ? '取消全选' : '全选';
  }
}
function renderBatchCatOptions() {
  const sel = document.getElementById('todoBatchCat');
  if (!sel) return;
  const cats = todoCats();
  const sig = cats.join('|');
  if (sel.dataset.cats === sig) return;   // 分类没变就不重建，避免每次刷新丢掉当前选中
  sel.dataset.cats = sig;
  sel.innerHTML = '<option value="">改分类…</option>' +
    cats.map(c => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join('');
}
function batchDeleteTodos() {
  const ids = Array.from(todoBatch.selected);
  if (!ids.length) { showToast('先选几条待办'); return; }
  if (!confirm(`确定删除选中的 ${ids.length} 条待办吗？不可恢复。`)) return;
  data.todos = data.todos.filter(t => !ids.includes(String(t.id)));
  todoBatch.selected.clear();
  saveData(); refreshViews();
  showToast(`已删除 ${ids.length} 条`);
}
function batchSetTodoCat(cat) {
  const ids = Array.from(todoBatch.selected);
  if (!ids.length) { showToast('先选几条待办'); return; }
  data.todos.forEach(t => { if (ids.includes(String(t.id))) t.type = cat; });
  saveData(); refreshViews();
  showToast(`已改为「${cat}」`);
}
function bindTodoBatchEvents() {
  const btn = document.getElementById('todoSelectModeBtn');
  if (btn) btn.addEventListener('click', () => { todoBatch.active ? exitBatchMode() : enterBatchMode(); });
  const exitBtn = document.getElementById('todoBatchExit');
  if (exitBtn) exitBtn.addEventListener('click', exitBatchMode);
  const allBtn = document.getElementById('todoBatchSelectAll');
  if (allBtn) allBtn.addEventListener('click', () => {
    const list = getVisibleTodos();
    if (todoBatch.selected.size >= list.length) todoBatch.selected.clear();
    else list.forEach(t => todoBatch.selected.add(String(t.id)));
    renderTodos();
  });
  const delBtn = document.getElementById('todoBatchDelete');
  if (delBtn) delBtn.addEventListener('click', batchDeleteTodos);
  const catSel = document.getElementById('todoBatchCat');
  if (catSel) catSel.addEventListener('change', () => {
    if (!catSel.value) return;
    const v = catSel.value;
    catSel.value = '';
    batchSetTodoCat(v);
  });
  // 多选态点卡片空白区退出（输入行、下拉、便签、统计文字都不算空白区）
  const card = document.getElementById('card-todo');
  if (card) card.addEventListener('click', e => {
    if (!todoBatch.active) return;
    if (e.target.closest('[data-item-id]') || e.target.closest('#todoBatchBar') || e.target.closest('#todoSelectModeBtn')) return;
    // 【2026.12.02 修复 R01-范围】点分组标题只展开/收起分组，不退出批量模式，
    // 否则想在批量态里看一眼别的分组就整个退出了
    if (e.target.closest('[data-toggle]')) return;
    if (e.target.closest('#todoInput') || e.target.closest('#todoDate') || e.target.closest('#addTodoBtn') || e.target.closest('#todoTypeSelect')) return;
    if (e.target.closest('#noteArea') || e.target.closest('.note-saved')) return;
    exitBatchMode();
  });
  // 移动端：长按条目本体 400ms 进入多选（期间移动超过 10px 视为滑动，取消）
  const tc = document.getElementById('todoContainer');
  if (tc) {
    let tTimer = null, ty = 0;
    tc.addEventListener('touchstart', e => {
      if (todoBatch.active) return;
      const row = e.target.closest('.todo-item');
      if (!row) return;
      if (e.target.closest('[data-drag-handle]')) return;   // 手柄路径交给拖拽
      ty = e.touches[0].clientY;
      tTimer = setTimeout(() => {
        tTimer = null;
        todoBatch.active = true;
        todoBatch.selected.clear();
        todoBatch.selected.add(String(row.dataset.itemId));
        const cardEl = document.getElementById('card-todo');
        if (cardEl) cardEl.classList.add('select-mode');
        refreshBatchUI();
        renderTodos();
        if (navigator.vibrate) navigator.vibrate(12);
      }, 400);
    }, { passive: true });
    tc.addEventListener('touchmove', e => {
      if (!tTimer) return;
      if (Math.abs(e.touches[0].clientY - ty) > 10) { clearTimeout(tTimer); tTimer = null; }
    }, { passive: true });
    tc.addEventListener('touchend', () => { if (tTimer) { clearTimeout(tTimer); tTimer = null; } });
    tc.addEventListener('touchcancel', () => { if (tTimer) { clearTimeout(tTimer); tTimer = null; } });
  }
}
// 列表最大高度 = 刚好 3 条：单条实测高度 × 3 + 1px 边框余量
function measureTodoListHeight() {
  const c = document.getElementById('todoContainer');
  if (!c) return;
  // 【2026.12.02 修复 R01-范围】批量管理时不裁切列表：
  // 原来固定按 3 条高度截断，看不见的条目照样会被「全选」带走，范围和视觉对不上。
  if (todoBatch.active) { c.style.maxHeight = ''; return; }
  const items = c.querySelectorAll('.todo-item');
  if (!items.length) { c.style.maxHeight = ''; return; }
  const h = items[0].offsetHeight;
  if (!h) { c.style.maxHeight = ''; return; }
  // 目标是一屏完整露出 3 条条目。容器内还含分组标题、子分组间距，
  // 只按“行高 × 3”算会把第 3 条吃掉一截（实测 221px 只能见 2 条半），
  // 因此直接量第 3 条的底边到容器顶的实距。
  let mh = 0;
  const third = items[2];
  if (third) {
    const cr = c.getBoundingClientRect();
    const tr = third.getBoundingClientRect();
    if (tr.height > 0) mh = Math.round(tr.bottom - cr.top + c.scrollTop) + 1;
  }
  if (!mh) {
    const head = c.querySelector('.todo-group-header');
    mh = h * 3 + (head ? head.offsetHeight : 0) + 1;
  }
  c.style.maxHeight = mh + 'px';
}
// 组内手动排序：鼠标按住手柄即拖，触摸长按 300ms 后拖；落位改 data.todos 数组顺序
function bindTodoDragEvents() {
  const c = document.getElementById('todoContainer');
  if (!c) return;
  let drag = null;      // 已进入拖动：{ item, id, sub }
  let pending = null;   // 触摸长按未激活：{ item, id, ptrId, y, timer }
  let target = null;    // 目标落点：{ id, before }
  const clearMarks = () => {
    c.querySelectorAll('.drop-before,.drop-after').forEach(el => el.classList.remove('drop-before','drop-after'));
  };
  const begin = (item, id, ptrId) => {
    drag = { item, id: String(id), sub: item.closest('.todo-subgroup') };
    item.classList.add('dragging');
    try { c.setPointerCapture(ptrId); } catch(_) {}
  };

  c.addEventListener('pointerdown', e => {
    const handle = e.target.closest('[data-drag-handle]');
    if (!handle || todoBatch.active) return;
    const item = handle.closest('.todo-item');
    if (!item) return;
    if (e.pointerType === 'mouse') { e.preventDefault(); begin(item, handle.dataset.dragHandle, e.pointerId); return; }
    pending = { item, id: handle.dataset.dragHandle, ptrId: e.pointerId, y: e.clientY, timer: null };
    pending.timer = setTimeout(() => {
      if (!pending) return;
      const p = pending; pending = null;
      begin(p.item, p.id, p.ptrId);
    }, 300);
  });

  c.addEventListener('pointermove', e => {
    if (pending && Math.abs(e.clientY - pending.y) > 10) { clearTimeout(pending.timer); pending = null; }
    if (!drag) return;
    clearMarks();
    target = null;
    const el = document.elementFromPoint(e.clientX, e.clientY);
    if (!el) return;
    const over = el.closest('.todo-item');
    if (!over || over === drag.item) return;
    if (over.closest('.todo-subgroup') !== drag.sub) return;   // 只允许同一子分组内换位
    const r = over.getBoundingClientRect();
    const before = e.clientY < r.top + r.height / 2;
    target = { id: String(over.dataset.itemId), before };
    over.classList.add(before ? 'drop-before' : 'drop-after');
  });

  const finish = () => {
    if (pending) { clearTimeout(pending.timer); pending = null; }
    if (!drag) return;
    const src = drag; drag = null;
    src.item.classList.remove('dragging');
    clearMarks();
    const t = target; target = null;
    if (!t || t.id === src.id) return;
    const arr = data.todos;
    const from = arr.findIndex(x => String(x.id) === src.id);
    if (from < 0) return;
    const moved = arr.splice(from, 1)[0];
    const to = arr.findIndex(x => String(x.id) === t.id);
    if (to < 0) { arr.splice(from, 0, moved); return; }
    arr.splice(t.before ? to : to + 1, 0, moved);
    saveData(); renderTodos(); updateCardOverviews();
  };
  c.addEventListener('pointerup', finish);
  c.addEventListener('pointercancel', finish);
}

/* ============================================
   打卡（习惯已合并进每日打卡，统一渲染到 checkinContainer）
   ============================================ */
function checkStreakOnCount(item, oldCount, newCount) {
  const today = todayStr();
  const wasDone = oldCount >= item.target;
  const nowDone = newCount >= item.target;
  if (!wasDone && nowDone) {
    if (item.lastDate === today) return;
    item.streak = (item.lastDate === yesterdayStr()) ? item.streak + 1 : 1;
    item.lastDate = today;
  } else if (wasDone && !nowDone) {
    if (item.lastDate === today) {
      item.lastDate = '';
      if (item.streak <= 1) item.streak = 0;
    }
  }
}
// 【删除】renderHabits / tapHabit / addCheckin 已随"习惯打卡"卡片合并而移除
function deleteCheckin(id) {
  const item = data.checkins.find(x => String(x.id) === String(id));
  if (!item) return;
  if (confirm(`确定删除「${item.name}」吗？连续打卡记录将一并清除。`)) {
    data.checkins = data.checkins.filter(x => String(x.id) !== String(id));
    // 【修改点】实时刷新：删除后同步日历圆点
    saveData(); refreshViews();
    showToast('已删除');
  }
}
function clearAllCheckins() {
  if (!confirm('确定清空所有打卡项吗？此操作不可恢复。')) return;
  data.checkins = [];
  // 【修改点】实时刷新
  saveData(); refreshViews();
  showToast('已清空所有打卡项');
}
function renderCheckins() {
  // 【2026.12.18 说明】这里保留跨天清零是有意的：它保证 countDate 永远等于今天，
  // 「今天读 count」才有意义；清零不伤历史，历史一律读 checkinLog。
  // 之前真正的毛病是心情日历 / 详情弹窗按 countDate 过滤历史日期，那两处已改走 dayfacts。
  normalizeCheckins();
  const c = document.getElementById('checkinContainer');
  // 【11.24 新增】筛选栏 / 日期提示 / 分类下拉跟随存档同步
  renderCheckinCatFilter();
  renderCheckinDateTip();
  renderHabitCatOptions();
  if (data.checkins.length === 0) {
    // 【修改点】文案更新：习惯与打卡已合并，引导使用"新建习惯"按钮
    c.innerHTML = '<div class="empty-state"><span class="emoji">✅</span>还没有习惯，点击下方「＋ 新建习惯」添加</div>';
    return;
  }
  const list = getVisibleCheckins();
  if (list.length === 0) {
    c.innerHTML = '<div class="empty-state"><span class="emoji">🔍</span>该分类下还没有习惯</div>';
    return;
  }
  c.innerHTML = data.checkinViewMode === 'stack' ? renderCheckinStack(list) : renderCheckinList(list);
}
// 【11.24 新增】习惯卡当前查看的日期：空值 / 非法值一律按今天
function viewCheckinDate() {
  return (typeof data.checkinViewDate === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(data.checkinViewDate))
    ? data.checkinViewDate : todayStr();
}
// 【11.24 新增】按分类筛选 + 按查看日期取次数的习惯清单
// 【2026.12.18 改】次数口径统一走 core/dayfacts.js（NvDayFacts.countOn）：
//   今天 = count（但 countDate 必须是今天），历史 = checkinLog[日期][id]。
//   原来这里还有一条「回落到 countDate 快照」的分支，但 countDate 每次跨天都被
//   normalizeCheckins() 改写成今天，那条分支在结构上永远进不去（死代码），一并删掉。
function getVisibleCheckins() {
  const ds = viewCheckinDate();
  const cat = data.checkinFilterCat || ALL_CAT;
  let list = data.checkins;
  if (cat !== ALL_CAT) list = list.filter(c => (c.category || '生活') === cat);
  return list.map(c => {
    const count = NvDayFacts.countOn(data, c, ds);
    return { id: c.id, name: c.name, emoji: c.emoji, target: c.target, count, category: c.category, planDays: c.planDays };
  });
}
// 【11.24 新增】写一条打卡日志，供历史日期回看（只记录次数，不动原 count / countDate 逻辑）
function recordCheckinLog(id, ds, count) {
  if (!data.checkinLog || typeof data.checkinLog !== 'object' || Array.isArray(data.checkinLog)) data.checkinLog = {};
  if (!data.checkinLog[ds] || typeof data.checkinLog[ds] !== 'object') data.checkinLog[ds] = {};
  data.checkinLog[ds][id] = count;
}
function renderCheckinList(list) {
  // 【11.24 新增】查看非今天时降级为只读，避免把历史快照写进今天的 count
  const readonly = viewCheckinDate() !== todayStr();
  return list.map(item => {
    const pct = item.target ? Math.min(100, item.count/item.target*100) : 0;
    return `<div class="checkin-item">
      <div class="checkin-item-header">
        <span class="checkin-item-name">${item.emoji} ${escapeHtml(item.name)}<span class="cat-mini-tag">${escapeHtml(item.category || '生活')}</span></span>
        <span>
          <span class="checkin-item-count"${readonly?'':` data-target-edit="${item.id}" title="点击修改目标"`}>${item.count} / ${item.target}</span>
          ${readonly ? '' : `<button class="checkin-target-btn" data-target-edit="${item.id}" title="修改目标">改目标</button>`}
        </span>
      </div>
      <div class="water-bar"><div class="water-fill" style="width:${pct}%"></div></div>
      <div class="checkin-controls">
        ${readonly
          ? `<button class="btn btn-ghost" data-checkin-hminus="${item.id}" title="这一天减一次">−1</button>
             <button class="btn" data-checkin-hadd="${item.id}" title="这一天加一次">+1</button>
             <span class="checkin-history-tip">补记 ${mdOf(viewCheckinDate())}</span>`
          : `<button class="btn" data-checkin-add="${item.id}">+1</button>
             <button class="btn btn-ghost" data-checkin-minus="${item.id}">-1</button>
             <button class="checkin-remove" data-checkin-del="${item.id}" title="删除">✕</button>`}
      </div>
    </div>`;
  }).join('');
}
function renderCheckinStack(list) {
  const readonly = viewCheckinDate() !== todayStr();
  const totalCount = list.reduce((s,i)=>s+i.count,0);
  const totalTarget = list.reduce((s,i)=>s+i.target,0);
  const pct = totalTarget ? Math.min(100, totalCount/totalTarget*100) : 0;
  const tags = list.map(item => {
    const done = item.count >= item.target;
    return `<span class="checkin-tag ${done?'done':''}" data-tag-id="${item.id}">${item.emoji} ${escapeHtml(item.name)} ${item.count}/${item.target}</span>`;
  }).join('');
  return `<div class="water-summary">
      <div class="water-summary-count">${totalCount}</div>
      <div class="water-summary-target">${readonly ? '当日记录' : '今日目标'} ${totalTarget} 次</div>
    </div>
    <div class="water-bar"><div class="water-fill" style="width:${pct}%"></div></div>
    <div class="checkin-tags">${tags}</div>
    <div style="font-size:11px;color:var(--text-secondary);text-align:center;margin-top:6px">${readonly ? '点标签可以改这一天的次数（补记）' : '点击标签展开操作'}</div>`;
}
function checkinAdd(id) {
  const item = data.checkins.find(x => String(x.id) === String(id));
  if (!item) return;
  const old = item.count;
  item.count++; item.countDate = todayStr();
  checkStreakOnCount(item, old, item.count);
  // 【11.24 新增】同步写入当天打卡日志，供「跳转至当日」回看历史
  recordCheckinLog(item.id, todayStr(), item.count);
  // 【修改点】实时刷新：打卡变化同步更新日历圆点
  saveData(); refreshViews();
}
function checkinMinus(id) {
  const item = data.checkins.find(x => String(x.id) === String(id));
  if (!item || item.count <= 0) return;
  const old = item.count;
  item.count--; item.countDate = todayStr();
  checkStreakOnCount(item, old, item.count);
  // 【11.24 新增】同步写入当天打卡日志
  recordCheckinLog(item.id, todayStr(), item.count);
  // 【修改点】实时刷新
  saveData(); refreshViews();
}
/* 【2026.12.18 新增】加减一次，按「当前正在看的日期」分流：
   今天 → 走原来的 checkinAdd / checkinMinus（连击判定、countDate 都照旧）；
   历史 → 只写 checkinLog[那天]，不动 item.count / countDate，也不碰连击，
          免得改昨天把今天的进度写坏。 */
function checkinApply(id, delta) {
  const ds = viewCheckinDate();
  if (ds === todayStr()) { if (delta > 0) checkinAdd(id); else checkinMinus(id); return; }
  const item = data.checkins.find(x => String(x.id) === String(id));
  if (!item) return;
  const next = Math.max(0, habitCountOn(item, ds) + delta);
  recordCheckinLog(id, ds, next);
  saveData();
  refreshViews();
}

function editTarget(id) {
  const item = data.checkins.find(x => String(x.id) === String(id));
  if (!item) return;
  const input = prompt(`修改「${item.name}」的每日目标次数（当前 ${item.target}）：`, item.target);
  if (input === null) return;
  const n = parseInt(input, 10);
  if (isNaN(n) || n < 1 || n > 50) { showToast('请输入 1-50 的数字'); return; }
  item.target = n;
  // 【修改点】实时刷新
  saveData(); refreshViews();
  showToast('目标已修改');
}

/* ============================================
   新建习惯弹窗
   ============================================ */
// 【修改点】打开"新建习惯"弹窗并重置表单
function openHabitForm() {
  const mask = document.getElementById('habitFormMask');
  if (!mask) return;
  const name = document.getElementById('hfName');
  const target = document.getElementById('hfTarget');
  const planDays = document.getElementById('hfPlanDays');
  const category = document.getElementById('hfCategory');
  if (name) name.value = '';
  if (target) target.value = '';
  if (planDays) planDays.value = '';
  // 【11.24 改】默认分类改为「当前习惯分类列表的第一项」，避免「健康」被删后选到空值
  if (category) { const cats = habitCats(); category.value = cats.includes('健康') ? '健康' : cats[0]; }
  document.querySelectorAll('#habitIconPicker .habit-icon-option').forEach(el => el.classList.remove('active'));
  mask.style.display = 'flex';
  setTimeout(() => { if (name) name.focus(); }, 60);
}
// 【修改点】关闭"新建习惯"弹窗
function closeHabitForm() {
  const mask = document.getElementById('habitFormMask');
  if (mask) mask.style.display = 'none';
}
// 【修改点】提交新建习惯：读取表单数据 → push 到 data.checkins → 保存并实时刷新
function submitHabitForm() {
  const nameEl = document.getElementById('hfName');
  if (!nameEl) return;
  const name = nameEl.value.trim();
  if (!name) { showToast('请输入习惯名称'); nameEl.focus(); return; }

  const targetRaw = parseInt(document.getElementById('hfTarget').value, 10);
  const target = (!isNaN(targetRaw) && targetRaw >= 1) ? targetRaw : 1;

  const iconEl = document.querySelector('#habitIconPicker .habit-icon-option.active');
  const emoji = iconEl ? iconEl.dataset.e : '⭐';

  // 【11.24 改】分类以当前习惯分类列表为准，选到无效值时回落到第一项
  const hCats = habitCats();
  const chosenCat = document.getElementById('hfCategory').value;
  const category = hCats.includes(chosenCat) ? chosenCat : (hCats[0] || '生活');

  const planRaw = parseInt(document.getElementById('hfPlanDays').value, 10);
  const planDays = (!isNaN(planRaw) && planRaw >= 1) ? planRaw : 0;

  data.checkins.push({
    id: 'c' + Date.now(), name, emoji, target,
    count: 0, countDate: todayStr(), streak: 0, lastDate: '',
    category, planDays,
  });
  saveData(); refreshViews();
  closeHabitForm();
  showToast('已添加习惯「' + name + '」');
}

/* ============================================
   心情月历
   ============================================ */
/* 【2026.12.08 新增 R166】月历上的节日 / 节气标签
   数据在 modules/life/calendar_cn.js（window.CAL_CN），与桌面版 core/data/calendar_cn.json 同源，
   只收大节日：除夕 / 春节 / 元宵 / 清明 / 端午 / 七夕 / 中秋 / 重阳 / 元旦 / 情人节 / 劳动节 / 国庆节 / 万圣节 / 圣诞节，
   另加二十四节气。同一天既撞节日又撞节气（如中秋逢秋分）只显示节日，节气留在 tooltip 里。 */
function calTagOf(ds) {
  const y = ds.slice(0, 4), md = ds.slice(5);
  const bag = window.CAL_CN && window.CAL_CN.years && window.CAL_CN.years[y];
  if (!bag) return null;
  let term = '', fest = '';
  for (const it of bag) {
    if (it[0] !== md) continue;
    if (it[2] === 'f') fest = it[1];
    else term = it[1];
  }
  if (fest) return { name: fest, type: 'f' };
  if (term) return { name: term, type: 't' };
  return null;
}
function renderMoodCalendar() {
  if (window.NvAudit) NvAudit.touch('calendar');   // 【R194】本帧走过统一取数（audit 只核对，不改数）
  const today = new Date();
  if (calYear === undefined) {
    calYear = today.getFullYear(); calMonth = today.getMonth();
    selectedMoodDate = todayStr();
  }
  document.getElementById('calTitle').textContent = `${calYear}年${calMonth+1}月`;
  const grid = document.getElementById('calGrid');
  let html = ['日','一','二','三','四','五','六'].map(w => `<div class="cal-weekday">${w}</div>`).join('');
  const startWd = new Date(calYear, calMonth, 1).getDay();
  const dim = new Date(calYear, calMonth+1, 0).getDate();
  const dpm = new Date(calYear, calMonth, 0).getDate();
  for (let i = 0; i < 42; i++) {
    const dn = i - startWd + 1;
    let cy = calYear, cm = calMonth, cd = dn;
    if (dn < 1) { cm--; if (cm<0){cm=11;cy--;} cd = dpm + dn; }
    else if (dn > dim) { cm++; if (cm>11){cm=0;cy++;} cd = dn - dim; }
    const ds = `${cy}-${String(cm+1).padStart(2,'0')}-${String(cd).padStart(2,'0')}`;
    const mood = data.mood[ds];
    const isToday = ds === todayStr();
    const isSel = ds === selectedMoodDate;
    const other = (cy !== calYear || cm !== calMonth);

    // 【修改点】统计当天事件：待办 / 打卡 / 心情
    const todoCnt = data.todos.filter(t => t.date === ds).length;
    // 【2026.12.18 修】原来读的是 data.checkins.filter(c => c.countDate === ds && c.count > 0)：
    // countDate 每次跨天都被改写成今天，历史日期恒为 0，于是「16 号打了卡、日历上没点」。
    // 改走 dayfacts：那天点过几个习惯就显示几个。
    const checkinCnt = NvDayFacts.of(data, ds).checkedCount;
    // 【2026.12.08 新增 R166】节日 / 节气标签
    const tag = calTagOf(ds);
    const tips = [];
    if (tag) tips.push(tag.name);
    if (todoCnt) tips.push(`待办 ${todoCnt}`);
    if (checkinCnt) tips.push(`打卡 ${checkinCnt}`);
    if (mood) tips.push(`心情 ${moodWordOf(mood) || mood.emoji}`);
    const tipTitle = tips.length ? `${formatDateCN(ds)}：${tips.join(' · ')}` : '';
    // 【修改点】事件小圆点：多个时并排显示在日期数字下方
    const dots = [
      [todoCnt, 'dot-todo'],
      [checkinCnt, 'dot-checkin'],
      [mood, 'dot-mood'],
    ].filter(([cnt]) => cnt).map(([, cls]) =>
      `<span class="event-dot ${cls}" style="position:static;transform:none;"></span>`
    ).join('');
    const dotsWrap = dots
      ? `<span class="event-dots" style="display:flex;gap:2px;line-height:0;">${dots}</span>`
      : '';

    // 【2026.12.08 改 R167】格子改成三段固定槽：日号 / 心情 emoji / 底部标签或圆点，
    // 之前 emoji 与日号挤在一行、标签和圆点各占一行，有无记录时高低不齐
    const foot = tag
      ? `<span class="cal-tag ${tag.type==='f'?'is-fest':'is-term'}">${escapeHtml(tag.name)}</span>`
      : dotsWrap;
    html += `<div class="cal-day ${other?'other-month':''} ${isToday?'today':''} ${isSel?'selected':''} ${mood?'has-mood':''} ${tag?'has-tag':''}" data-date="${ds}"${tipTitle?` title="${escapeHtml(tipTitle)}"`:''}>
      <span class="cal-num">${cd}</span>
      <span class="cal-emo">${mood?mood.emoji:''}</span>
      <span class="cal-foot">${foot}</span>
    </div>`;
  }
  grid.innerHTML = html;
  renderMoodEditor();
  // 【修改点】renderMoodEditor 会重写心情标题，折叠概览数据需在此恢复
  updateCardOverviews();
}
function renderMoodEditor() {
  renderMoodWords();
  const m = data.mood[selectedMoodDate] || { emoji:'', note:'' };
  const cur = moodWordOf(m);
  document.querySelectorAll('#moodWords .mood-word').forEach(el =>
    el.classList.toggle('selected', el.dataset.word === cur)
  );
  document.getElementById('moodNote').value = m.note || '';
  const isToday = selectedMoodDate === todayStr();
  const label = isToday ? '今天' : formatDateCN(selectedMoodDate);
  // 【2026.12.02 改 R16】只重写标题文字，#moodTitle 外面的「!」不再被冲掉
  const title = document.getElementById('moodTitle');
  if (title) title.innerHTML =
    `<span class="icon">💭</span>心情记录 <span style="font-size:11px;color:var(--text-secondary);font-weight:400">（编辑：${label}）</span>`;
  // 【2026.12.16 增】这天到底记了什么，一直摆在输入框下面，不靠记忆
  const nowBox = document.getElementById('moodNow');
  if (nowBox) {
    if (cur) {
      const info = moodInfoOfWord(cur);
      const extra = (m.custom || !info || !info.arousal)
        ? '（自己写的）'
        : (' · ' + info.arousal + '唤醒');
      nowBox.innerHTML = `${m.emoji || MOOD_CUSTOM_EMOJI} ${label}记为「${escapeHtml(cur)}」${extra}`;
    } else {
      nowBox.textContent = '还没选';
    }
  }
}
// 【2026.12.02 改 R17】一排 7 个常用词（emoji + 词），不再画九宫格
function renderMoodWords() {
  const box = document.getElementById('moodWords');
  if (!box || box.dataset.built === '1') return;
  box.innerHTML = MOOD_PICKS.map(p =>
    `<button type="button" class="mood-word" data-word="${escapeHtml(p.word)}" title="${escapeHtml(p.word)}（${escapeHtml(p.valence)} · ${escapeHtml(p.arousal)}唤醒）"><span class="mw-emoji">${p.emoji}</span>${escapeHtml(p.word)}</button>`
  ).join('');
  box.dataset.built = '1';
}
function selectMoodDate(ds) { selectedMoodDate = ds; renderMoodCalendar(); }
// 【2026.12.02 改】选词代替选表情：一次写全 word / 效价 / 唤醒 / 程度 / 兼容表情
function selectMoodWord(word) {
  const info = moodInfoOfWord(word);
  if (!info) return;
  const entry = data.mood[selectedMoodDate] || { emoji: '', note: '' };
  entry.word = word;
  entry.valence = info.valence;
  entry.arousal = info.arousal;
  entry.intensity = info.intensity;
  entry.emoji = info.emoji;
  delete entry.custom;
  data.mood[selectedMoodDate] = entry;
  // 【修改点】实时刷新：心情变化同步更新日历圆点与打卡卡片
  saveData(); refreshViews();
}

// 【2026.12.02 新增 R17】对不上就自己写一句：没有固定情绪坐标，统一挂 ✍️
function selectMoodCustom() {
  const inp = document.getElementById('moodCustomInput');
  if (!inp) return;
  const word = inp.value.trim().slice(0, MOOD_CUSTOM_MAX);
  // 【2026.12.16 改】空着点「记下」也得给个回话，不能一点动静都没有
  if (!word) { showToast('先写一句再点记下'); inp.focus(); return; }
  const entry = data.mood[selectedMoodDate] || { note: '' };
  entry.word = word;
  entry.valence = '';
  entry.arousal = '';
  entry.intensity = 0;
  entry.emoji = MOOD_CUSTOM_EMOJI;
  entry.custom = true;
  data.mood[selectedMoodDate] = entry;
  inp.value = '';
  // 【2026.12.16 增】清空输入框之后，靠提示与状态行告诉用户记下了什么
  showToast('已记下：' + word);
  saveData(); refreshViews();
}
function saveMoodNote() {
  const note = document.getElementById('moodNote').value.trim();
  if (!data.mood[selectedMoodDate]) {
    if (!note) return;
    data.mood[selectedMoodDate] = { word: '', emoji: '🙂', note };
  } else {
    data.mood[selectedMoodDate].note = note;
  }
  // 【修改点】实时刷新
  saveData(); refreshViews();
}

// 【修改点】点击日历日期：弹出该天的详情弹窗（待办/打卡/心情）
function openMoodDetail(ds) {
  const modal = document.getElementById('moodDetailModal');
  if (!modal) return;
  mdCurrentDate = ds;   // 【11.24 新增】记住弹窗对应日期，供「跳转至当日」使用
  const isToday = ds === todayStr();
  document.getElementById('mdTitle').textContent = '心情详情 · ' + (isToday ? '今天' : formatDateCN(ds));

  const todos = data.todos.filter(t => t.date === ds);
  // 【2026.12.18 修】与日历同一处 bug：原来按 countDate 过滤，历史日期永远是空列表，
  // 弹窗写「打卡（0）无打卡记录」。改走 dayfacts，读 checkinLog。
  const dayCheckins = NvDayFacts.of(data, ds).checkins.filter(c => c.count > 0);
  const mood = data.mood[ds];
  const itemStyle = 'padding:4px 0;font-size:13px;';

  let html = '';
  // 待办
  html += `<div style="margin-bottom:14px"><div style="font-size:13px;font-weight:600;margin-bottom:4px">📋 待办（${todos.length}）</div>`;
  html += todos.length
    ? todos.map(t => `<div style="${itemStyle}">${t.done ? '✅' : '⬜'} ${escapeHtml(t.text)}</div>`).join('')
    : `<div style="font-size:12px;color:var(--text-secondary)">无待办记录</div>`;
  html += `</div>`;
  // 打卡
  html += `<div style="margin-bottom:14px"><div style="font-size:13px;font-weight:600;margin-bottom:4px">✅ 打卡（${dayCheckins.length}）</div>`;
  html += dayCheckins.length
    ? dayCheckins.map(c => `<div style="${itemStyle}">${c.emoji} ${escapeHtml(c.name)}：${c.count}/${c.target}${c.count >= c.target ? ' ✅' : ''}</div>`).join('')
    : `<div style="font-size:12px;color:var(--text-secondary)">无打卡记录</div>`;
  html += `</div>`;
  // 心情
  html += `<div><div style="font-size:13px;font-weight:600;margin-bottom:4px">💭 心情</div>`;
  html += mood
    ? `<div style="font-size:18px">${moodWordOf(mood) || mood.emoji || ''}${mood.note ? ' <span style="font-size:13px;color:var(--text-secondary)">' + escapeHtml(mood.note) + '</span>' : ''}</div>`
    : `<div style="font-size:12px;color:var(--text-secondary)">未记录心情</div>`;
  html += `</div>`;

  document.getElementById('mdContent').innerHTML = html;
  modal.style.display = 'flex';
}
// 【修改点】关闭心情详情弹窗
function closeMoodDetail() {
  const modal = document.getElementById('moodDetailModal');
  if (modal) modal.style.display = 'none';
}

/* ============================================
   【11.24 新增】模块一：心情详情弹窗 → 跳转至当日
   点一下按钮，待办 / 习惯 / 心情日历 / 快捷便签 四处同步切到弹窗对应的那一天
   ============================================ */
let mdCurrentDate = '';   // 当前弹窗对应的日期，由 openMoodDetail 写入

function jumpToDate(ds) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(ds || '')) return;
  closeMoodDetail();
  const isToday = ds === todayStr();

  // 1) 待办：先清掉搜索词（否则搜索视图会盖住日期），再把筛选日期与截止日期都切到目标日
  data.todoSearch = '';
  const se = document.getElementById('todoSearch'); if (se) se.value = '';
  // 【本轮改】日期框只剩一个 #todoDate，跳日直接写入它
  const todoDateEl = document.getElementById('todoDate'); if (todoDateEl) todoDateEl.value = ds;
  renderTodos();
  updateCardOverviews();

  // 2) 习惯与打卡：切到目标日（非今天自动降级为只读）
  data.checkinViewDate = isToday ? '' : ds;
  renderCheckins();

  // 3) 心情日历：翻到该月并高亮选中
  selectedMoodDate = ds;
  const dt = parseDate(ds);
  calYear = dt.getFullYear(); calMonth = dt.getMonth();
  renderMoodCalendar();

  // 4) 快捷便签：切到当天那一格内容
  data.noteDate = isToday ? '' : ds;
  renderNote();

  saveData();
  const card = document.getElementById('card-todo');
  if (card && card.scrollIntoView) card.scrollIntoView({ behavior: 'smooth', block: 'start' });
  showToast('已切换到 ' + (isToday ? '今天' : formatDateCN(ds)));
}

/* ============================================
   【11.24 新增】模块三：分类体系（待办事务导向 / 习惯养成导向）
   两套分类互相独立，共用同一个管理弹窗，上限 CAT_MAX 个
   ============================================ */
let cmTarget = 'todo';   // 管理弹窗当前操作对象：'todo' | 'habit'

// 待办分类下拉：按当前分类列表重建 option，保留用户已选中的值
function renderTodoCatOptions() {
  const sel = document.getElementById('todoTypeSelect');
  if (!sel) return;
  const prev = sel.value;
  const cats = todoCats();
  const sig = cats.join('|');
  if (sel.dataset.cats !== sig) {
    sel.innerHTML = cats.map(c => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join('');
    sel.dataset.cats = sig;
  }
  sel.value = cats.includes(prev) ? prev : (cats.includes('其他') ? '其他' : cats[0]);
}
// 新建习惯弹窗的分类下拉：同上，跟随习惯分类列表
function renderHabitCatOptions() {
  const sel = document.getElementById('hfCategory');
  if (!sel) return;
  const prev = sel.value;
  const cats = habitCats();
  const sig = cats.join('|');
  if (sel.dataset.cats !== sig) {
    sel.innerHTML = cats.map(c => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join('');
    sel.dataset.cats = sig;
  }
  sel.value = cats.includes(prev) ? prev : cats[0];
}
// 习惯卡顶部的分类筛选栏（「全部」+ 各分类 + 管理按钮）
function renderCheckinCatFilter() {
  const bar = document.getElementById('checkinCatFilter');
  if (!bar) return;
  const cats = habitCats();
  const cur = (data.checkinFilterCat === ALL_CAT || cats.includes(data.checkinFilterCat))
    ? data.checkinFilterCat : ALL_CAT;
  data.checkinFilterCat = cur;
  // 【2026.12.02 改】这里现在有两个入口（管理分类 / 管理习惯），重建时都要挂回去
  const btns = Array.from(bar.querySelectorAll('.cat-manage-btn'));
  bar.innerHTML = [ALL_CAT].concat(cats).map(c =>
    `<span class="cat-chip${c === cur ? ' active' : ''}" data-cat="${escapeHtml(c)}">${escapeHtml(c)}</span>`
  ).join('');
  btns.forEach(b => bar.appendChild(b));
}
// 习惯卡顶部「正在查看某日」提示：仅非今天时出现
function renderCheckinDateTip() {
  const tip = document.getElementById('checkinDateTip');
  const label = document.getElementById('checkinDateLabel');
  const ds = viewCheckinDate();
  const isToday = ds === todayStr();
  if (tip) tip.style.display = isToday ? 'none' : 'block';
  if (label) label.textContent = isToday ? '今天' : formatDateCN(ds);
}

/* ============================================
   【2026.12.02 新增】管理习惯（R14）
   分类管理只管分类；习惯本身的改名 / 换图标 / 调顺序 / 删除原来没有入口。
   数据结构沿用 data.checkins，字段一个不加，桌面端同一份数据直接认。
   ============================================ */
const HI_EMOJIS = ['⭐', '💧', '🏃', '📚', '😴', '🧘', '🥗', '🎯', '🎵', '💪', '🌱', '🛏️'];

function openHabitItemManage() {
  renderHabitItemList();
  const mask = document.getElementById('habitItemMask');
  if (mask) mask.style.display = 'flex';
}
function closeHabitItemManage() {
  const mask = document.getElementById('habitItemMask');
  if (mask) mask.style.display = 'none';
  refreshAfterHabitEdit();
}
function renderHabitItemList() {
  const box = document.getElementById('hiList');
  if (!box) return;
  const list = data.checkins || [];
  if (!list.length) {
    box.innerHTML = '<p style="color:#999;font-size:13px;margin:8px 0;">还没有习惯，先用「新建习惯」加一个。</p>';
    return;
  }
  box.innerHTML = list.map((c, i) => `
    <div class="hi-row" data-hi-row="${i}">
      <button type="button" class="hi-emoji" data-hi-emoji="${i}" title="点一下换下一个图标">${c.emoji || '⭐'}</button>
      <input type="text" class="hi-name" data-hi-name="${i}" value="${escapeHtml(c.name || '')}" maxlength="12">
      <span class="hi-target">${escapeHtml(String(c.target == null ? 1 : c.target))}</span>
      <button type="button" class="btn btn-ghost btn-sm" data-hi-up="${i}"${i === 0 ? ' disabled' : ''}>↑</button>
      <button type="button" class="btn btn-ghost btn-sm" data-hi-down="${i}"${i === list.length - 1 ? ' disabled' : ''}>↓</button>
      <button type="button" class="btn btn-ghost btn-sm" data-hi-del="${i}">删除</button>
    </div>`).join('');
}
function refreshAfterHabitEdit() {
  saveData();
  renderCheckins();
  renderJourney();
  renderMoodCalendar();
  updateCardOverviews();
}
function habitRename(i, raw) {
  const c = (data.checkins || [])[i];
  if (!c) return;
  const name = String(raw || '').trim();
  if (!name || name === c.name) { renderHabitItemList(); return; }
  c.name = name;
  refreshAfterHabitEdit();
  renderHabitItemList();
  showToast('已改名');
}
function habitCycleEmoji(i) {
  const c = (data.checkins || [])[i];
  if (!c) return;
  const cur = String(c.emoji || '');
  const at = HI_EMOJIS.indexOf(cur);
  c.emoji = HI_EMOJIS[(at + 1) % HI_EMOJIS.length];
  refreshAfterHabitEdit();
  renderHabitItemList();
}
function habitMove(i, delta) {
  const list = data.checkins || [];
  const j = i + delta;
  if (j < 0 || j >= list.length) return;
  const tmp = list[i]; list[i] = list[j]; list[j] = tmp;
  refreshAfterHabitEdit();
  renderHabitItemList();
}
async function habitDelete(i) {
  const list = data.checkins || [];
  const c = list[i];
  if (!c) return;
  const ok = await askConfirm(`删除习惯「${c.name || ''}」？它在这个习惯上的历史打卡记录也会一起清掉。`, '删除', '删除习惯');
  if (!ok) return;
  data.checkins = list.filter((_, k) => k !== i);
  // 打卡日志里同一个 id 也清掉，免得留下孤儿记录
  Object.keys(data.checkinLog || {}).forEach(day => {
    const node = data.checkinLog[day];
    if (node && typeof node === 'object') delete node[c.id];
  });
  refreshAfterHabitEdit();
  renderHabitItemList();
  showToast('已删除');
}

function catList(kind) { return kind === 'habit' ? habitCats() : todoCats(); }
function catSave(kind, list) { if (kind === 'habit') data.habitCats = list; else data.todoCats = list; }

function openCatManage(kind) {
  cmTarget = kind === 'habit' ? 'habit' : 'todo';
  const mask = document.getElementById('catManageMask');
  const title = document.getElementById('cmTitle');
  const input = document.getElementById('cmInput');
  if (title) title.textContent = cmTarget === 'habit' ? '管理习惯分类' : '管理待办分类';
  if (input) input.value = '';
  renderCatManageList();
  if (mask) mask.style.display = 'flex';
}
function closeCatManage() {
  const mask = document.getElementById('catManageMask');
  if (mask) mask.style.display = 'none';
}
function renderCatManageList() {
  const box = document.getElementById('cmList');
  if (!box) return;
  const list = catList(cmTarget);
  // 「其他」是删除分类时的迁移兜底（待办默认就有，习惯在删分类时按需补出），
  // 一旦被改名/删除，迁移目标就不存在了，所以只要列表里有「其他」就锁住它的改和删
  const protect = list.includes('其他') ? '其他' : '';
  box.innerHTML = list.map((c, i) => `
    <div class="cm-row">
      <span class="cm-name">${escapeHtml(c)}${c === protect ? '<span class="cm-lock">兜底</span>' : ''}</span>
      <span class="cm-ops">
        <button class="btn btn-ghost btn-sm" data-cm-rename="${i}"${c === protect ? ' disabled' : ''}>重命名</button>
        <button class="btn btn-ghost btn-sm" data-cm-del="${i}"${c === protect ? ' disabled' : ''}>删除</button>
      </span>
    </div>`).join('');
  const tip = document.getElementById('cmTip');
  if (tip) tip.textContent = `当前 ${list.length} / ${CAT_MAX} 个分类（含默认）；删除分类后，其下条目会自动迁移到「其他」。`;
}
// 分类改动后统一刷新：两个下拉 + 待办列表 + 习惯筛选与列表
function refreshCatUI() {
  renderTodoCatOptions();
  renderHabitCatOptions();
  renderCheckinCatFilter();
  renderTodos();
  renderCheckins();
  updateCardOverviews();
}
function addCategory(rawName) {
  const n = (rawName || '').trim();
  const list = catList(cmTarget);
  if (!n) { showToast('请输入分类名称'); return; }
  if (n.length > 6) { showToast('分类名称最多 6 个字'); return; }
  if (list.includes(n)) { showToast('该分类已存在'); return; }
  if (list.length >= CAT_MAX) { showToast(`分类已达上限 ${CAT_MAX} 个`); return; }
  catSave(cmTarget, list.concat(n));
  saveData(); renderCatManageList(); refreshCatUI();
  const input = document.getElementById('cmInput'); if (input) input.value = '';
  showToast('已新增分类「' + n + '」');
}
function renameCategory(i) {
  const list = catList(cmTarget);
  const oldName = list[i];
  if (oldName === undefined) return;
  if (oldName === '其他') { showToast('「其他」是兜底分类，不能重命名'); return; }
  const input = prompt(`把「${oldName}」改成：`, oldName);
  if (input === null) return;
  const n = input.trim();
  if (!n) { showToast('名称不能为空'); return; }
  if (n.length > 6) { showToast('分类名称最多 6 个字'); return; }
  if (n === oldName) return;
  if (list.includes(n)) { showToast('该分类已存在'); return; }
  const next = list.slice(); next[i] = n;
  catSave(cmTarget, next);
  // 同步改写该分类下所有条目的归属，避免出现「分类改名、条目还挂在旧名」的孤儿数据
  if (cmTarget === 'todo') data.todos.forEach(t => { if (t.type === oldName) t.type = n; });
  else {
    data.checkins.forEach(c => { if (c.category === oldName) c.category = n; });
    if (data.checkinFilterCat === oldName) data.checkinFilterCat = n;
  }
  saveData(); renderCatManageList(); refreshCatUI();
  showToast('已重命名为「' + n + '」');
}
function deleteCategory(i) {
  const list = catList(cmTarget);
  const name = list[i];
  if (name === undefined) return;
  if (cmTarget === 'todo' && name === '其他') { showToast('「其他」是兜底分类，不能删除'); return; }
  if (!confirm(`确定删除分类「${name}」吗？\n该分类下的条目会迁移到「其他」。`)) return;
  const next = list.slice(); next.splice(i, 1);
  // 习惯默认 6 类里没有「其他」，删除时按需补一个作为迁移目标（补完仍在 8 个上限内）
  const target = '其他';
  if (!next.includes(target)) {
    if (next.length >= CAT_MAX) { showToast('分类已达上限，无法创建兜底分类「其他」'); return; }
    next.push(target);
  }
  catSave(cmTarget, next);
  if (cmTarget === 'todo') data.todos.forEach(t => { if (t.type === name) t.type = target; });
  else {
    data.checkins.forEach(c => { if (c.category === name) c.category = target; });
    if (data.checkinFilterCat === name) data.checkinFilterCat = ALL_CAT;
  }
  saveData(); renderCatManageList(); refreshCatUI();
  showToast(`已删除「${name}」，相关条目已迁移到「${target}」`);
}

/* ============================================
   每日一句
   ============================================ */
// 【11.24 新增】当前展示的句子：有自定义句子就优先展示它，否则取内置语录
function currentQuoteText() {
  const custom = (data.quote.customText || '').trim();
  return custom || (QUOTES[data.quote.currentIdx] || '');
}
function renderQuote() {
  const textEl = document.getElementById('quoteText');
  if (textEl) textEl.textContent = currentQuoteText();

  // 输入框回填：用户正在输入（聚焦）时不要抢光标
  const input = document.getElementById('quoteCustomInput');
  if (input && document.activeElement !== input && input.value !== (data.quote.customText || '')) {
    input.value = data.quote.customText || '';
  }

  // 【11.24 新增】我的收藏分类筛选栏
  const bar = document.getElementById('favFilterBar');
  if (bar) {
    const cur = data.quote.favFilter || ALL_CAT;
    bar.innerHTML = [ALL_CAT].concat(QUOTE_CATS).map(c =>
      `<span class="cat-chip${c === cur ? ' active' : ''}" data-favcat="${escapeHtml(c)}">${escapeHtml(c)}</span>`
    ).join('');
  }

  const list = document.getElementById('favoritesList');
  const items = document.getElementById('favoritesItems');
  if (!list || !items) return;
  const favs = data.quote.favorites || [];
  if (favs.length === 0) { list.style.display = 'none'; return; }
  list.style.display = 'block';
  const filter = data.quote.favFilter || ALL_CAT;
  const shown = filter === ALL_CAT ? favs : favs.filter(f => (f.cat || '通用') === filter);
  if (shown.length === 0) {
    items.innerHTML = `<div style="padding:10px 0;font-size:12px;color:var(--text-secondary);">「${escapeHtml(filter)}」分类下还没有句子</div>`;
    return;
  }
  // 删除按钮带的是原数组下标，筛选状态下也不会删错条目
  items.innerHTML = shown.map(f => {
    const idx = favs.indexOf(f);
    return `<div class="favorite-item">
      <span class="favorite-text">"${escapeHtml(f.text)}"${f.src ? `<span class="favorite-src">—— ${escapeHtml(f.src)}</span>` : ''}</span>
      <span style="text-align:right;flex-shrink:0;">
        <span class="fav-cat-tag">${escapeHtml(f.cat || '通用')}</span>
        <div class="favorite-date">${escapeHtml(f.date)}</div>
        <button class="favorite-del" data-fav-del="${idx}">✕</button>
      </span>
    </div>`;
  }).join('');
}
function nextQuote() {
  // 【11.24 改】换一句时先退出自定义句子，回到内置语录轮换（原有轮换逻辑不变）
  data.quote.customText = '';
  data.quote.currentIdx = (data.quote.currentIdx + 1) % QUOTES.length;
  saveData(); renderQuote();
}
// 【11.24 改】收藏前先弹分类选择；已收藏过仍按原逻辑提示
function favoriteCurrentQuote() {
  const text = currentQuoteText();
  if (!text.trim()) { showToast('先写点什么，或者点「换一句」'); return; }
  if (data.quote.favorites.some(f => f.text === text)) { showToast('已经收藏过了'); return; }
  openQuoteFav(text);
}
function deleteFavorite(idx) {
  data.quote.favorites.splice(idx, 1);
  saveData(); renderQuote();
}

/* ============================================
   【11.24 新增】收藏分类选择弹窗 / 句子库搜索弹窗
   ============================================ */
let qfPending = '';        // 待收藏的句子原文
let qfCat = '通用';        // 弹窗里选中的分类

function openQuoteFav(text) {
  const mask = document.getElementById('quoteFavMask');
  if (!mask) return;
  qfPending = text;
  qfCat = '通用';
  const pv = document.getElementById('qfPreview'); if (pv) pv.textContent = '"' + text + '"';
  const src = document.getElementById('qfSource'); if (src) src.value = '';
  renderQfCats();
  mask.style.display = 'flex';
}
function closeQuoteFav() {
  const mask = document.getElementById('quoteFavMask');
  if (mask) mask.style.display = 'none';
}
function renderQfCats() {
  const box = document.getElementById('qfCats');
  if (!box) return;
  box.innerHTML = QUOTE_CATS.map(c =>
    `<span class="cat-chip${c === qfCat ? ' active' : ''}" data-qfcat="${escapeHtml(c)}">${escapeHtml(c)}</span>`
  ).join('');
}
function confirmQuoteFav() {
  const text = (qfPending || '').trim();
  if (!text) { closeQuoteFav(); return; }
  if (data.quote.favorites.some(f => f.text === text)) { showToast('已经收藏过了'); closeQuoteFav(); return; }
  const srcEl = document.getElementById('qfSource');
  data.quote.favorites.unshift({
    text, date: todayStr(), cat: qfCat || '通用', src: srcEl ? srcEl.value.trim() : '',
  });
  saveData(); closeQuoteFav(); renderQuote();
  showToast('已收藏到「' + (qfCat || '通用') + '」');
}

function openQuoteSearch() {
  const mask = document.getElementById('quoteSearchMask');
  if (!mask) return;
  const input = document.getElementById('qsInput'); if (input) input.value = '';
  renderQuoteSearchResults('');
  mask.style.display = 'flex';
  setTimeout(() => { if (input) input.focus(); }, 60);
}
function closeQuoteSearch() {
  const mask = document.getElementById('quoteSearchMask');
  if (mask) mask.style.display = 'none';
}
// 搜索范围 = 本地收藏的句子库，按内容 / 出处 / 分类模糊匹配
function renderQuoteSearchResults(q) {
  const box = document.getElementById('qsResults');
  if (!box) return;
  const kw = (q || '').trim().toLowerCase();
  const favs = data.quote.favorites || [];
  const hits = kw
    ? favs.filter(f => (f.text || '').toLowerCase().includes(kw)
        || (f.src || '').toLowerCase().includes(kw)
        || (f.cat || '通用').toLowerCase().includes(kw))
    : favs;
  if (hits.length === 0) {
    box.innerHTML = `<div style="padding:16px 0;text-align:center;font-size:12px;color:var(--text-secondary);">${kw ? '没搜到匹配的句子' : '句子库还是空的，先收藏几句吧'}</div>`;
    return;
  }
  box.innerHTML = hits.map(f => {
    const idx = favs.indexOf(f);
    return `<div class="qs-item" data-qs-pick="${idx}">
      <div class="qs-text">"${escapeHtml(f.text)}"</div>
      <div class="qs-meta">
        <span class="fav-cat-tag">${escapeHtml(f.cat || '通用')}</span>
        ${f.src ? `<span class="qs-src">${escapeHtml(f.src)}</span>` : ''}
        <span class="favorite-date">${escapeHtml(f.date)}</span>
      </div>
    </div>`;
  }).join('');
}
function pickSearchResult(idx) {
  const f = (data.quote.favorites || [])[idx];
  if (!f) return;
  // 设成当前每日一句：写进 customText，不动内置语录的轮换指针
  data.quote.customText = f.text;
  saveData(); closeQuoteSearch(); renderQuote();
  showToast('已设为今日一句');
}

/* ============================================
   便签
   【11.24 改】改为按日期存档：noteDate 为空时跟随今天，
   日常使用仍是「打开就是今天那张」，切换日期时才看历史那一格
   ============================================ */
function noteKey() {
  return (typeof data.noteDate === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(data.noteDate)) ? data.noteDate : todayStr();
}
function getNoteText(ds) {
  if (!data.notes || typeof data.notes !== 'object') data.notes = {};
  if (typeof data.notes[ds] === 'string') return data.notes[ds];
  // 兼容旧版只有单一 note 的数据：仅在「今天」这一格回落到 data.note
  if (ds === todayStr() && typeof data.note === 'string') return data.note;
  return '';
}
let noteDirty = false;   // 输入框里有还没落库的字（防抖 500ms 未到）

function renderNote() {
  const ds = noteKey();
  const area = document.getElementById('noteArea');
  // 【2026.12.16 修】正在输入时不覆盖输入框。
  // 原来任何一次 refreshAll（切模块、换主题、进出设置页）都会用库里的值重写 textarea，
  // 防抖还没到点的字就被冲掉，看着就像「便签自己没了」。
  if (area && !noteDirty) area.value = getNoteText(ds);
  const label = document.getElementById('noteDateLabel');
  if (label) label.textContent = '· ' + (ds === todayStr() ? '今天' : formatDateCN(ds));
  // 看的是历史某天时，给一个明确的「回今天」，避免误以为今天的便签丢了
  const back = document.getElementById('noteBackToday');
  if (back) back.style.display = ds === todayStr() ? 'none' : '';
  if (!noteDirty) {
    const saved = document.getElementById('noteSaved');
    if (saved) {
      const has = getNoteText(ds).trim();
      saved.textContent = has ? '已自动保存' : '这一格还没有便签';
    }
  }
}
function saveNote() {
  const ds = noteKey();
  const area = document.getElementById('noteArea');
  if (!area) return;
  const val = area.value;
  if (!data.notes || typeof data.notes !== 'object') data.notes = {};
  data.notes[ds] = val;
  // 今天这格同步写回旧字段 data.note，导出的备份里依旧能看到当天内容
  if (ds === todayStr()) data.note = val;
  noteDirty = false;
  saveData();
  document.getElementById('noteSaved').textContent =
    '✓ 已自动保存 ' + new Date().toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit'});
}
// 把输入框里没落库的字立刻存下来；导出报告前先调它，保证报告里的便签是最新的
function flushNote() {
  if (noteDirty) saveNote();
}
// 一键复制当前这一格便签全文（报告里的便签不好选，端里直接给个复制）
function copyNote() {
  const ds = noteKey();
  const text = getNoteText(ds);
  if (!text.trim()) { showToast('这一格没有便签可复制'); return; }
  const done = () => showToast('已复制' + (ds === todayStr() ? '今天的便签' : formatDateCN(ds) + '的便签'));
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(done).catch(() => fallbackCopy(text, done));
  } else {
    fallbackCopy(text, done);
  }
}
function fallbackCopy(text, done) {
  const t = document.createElement('textarea');
  t.value = text;
  t.style.position = 'fixed'; t.style.opacity = '0';
  document.body.appendChild(t); t.select();
  try { document.execCommand('copy'); done(); } catch (e) { showToast('复制失败，请手动选择文本'); }
  t.remove();
}
// 从历史某天回到今天的便签
function noteBackToday() {
  data.noteDate = '';
  renderNote();
  saveData();
  showToast('已回到今天');
}

/* ============================================
   坚持历程（周视图）
   一周从周一起算；journeyDate 存「要看的这一周里的任意一天」，默认今天。
   - 三个数：打卡达标天数 / 待办结掉 / 心情记录天数
   - 打卡七格：这一天只要有任一习惯到量就算达标，断的那天留空洞，未来的格子留浅底
   - 心情七条：颜色表效价（好/中/差），高度表唤醒（高/中/低）
   只读。历史某天的增删改仍走待办 / 习惯 / 心情三张主卡，
   心理学模型的名字不上卡面，统一由「!」浮层承载（台账 R83 待做）。
   ============================================ */
const WD_CN = ['一','二','三','四','五','六','日'];
// 效价 → 颜色；唤醒 → 条高百分比（心情条区 42px）
const JV_VALENCE_COLOR = { '好': '#A8D5BA', '中': '#9FBFD8', '差': '#F2A0A0' };
const JV_AROUSAL_HEIGHT = { '高': 88, '中': 66, '低': 44 };
let journeyStats = null;   // 卡片折叠时的概览数字复用，避免再算一遍

function isoOfDate(d) {
  const p = n => (n < 10 ? '0' + n : '' + n);
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate());
}
function isoAddDays(iso, n) {
  const d = new Date(iso + 'T00:00:00');
  d.setDate(d.getDate() + n);
  return isoOfDate(d);
}
function weekStartOf(iso) {           // 回到那一周的周一
  const d = new Date(iso + 'T00:00:00');
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
  return isoOfDate(d);
}
function mdOf(iso) { const p = iso.split('-'); return p[1] + '-' + p[2]; }
// 某个习惯在某天的次数：口径统一在 core/dayfacts.js（NvDayFacts），这里只做转调，
// 别再在调用方各写一份 filter（心情日历、详情弹窗曾因此读错字段）。
function habitCountOn(c, day) {
  return NvDayFacts.countOn(data, c, day);
}

/* 【2026.12.18 新增】给某一天写一句「情况」，只做标注、不改达标判定。
   存在 data.checkinNote[日期] = { kind: '补记' }，没有这个字段时一律当没写。 */
const JV_NOTE_KINDS = ['补记', '补做', '请假', '生病', '外出', '加班', '出差', '太累', '忘了', '断了', '其他'];
function checkinNoteOf(day) {
  const m = data.checkinNote && data.checkinNote[day];
  return (m && typeof m.kind === 'string' && m.kind) ? m : null;
}
function setCheckinNote(day, kind) {
  if (!data.checkinNote || typeof data.checkinNote !== 'object' || Array.isArray(data.checkinNote)) data.checkinNote = {};
  if (kind) data.checkinNote[day] = { kind: kind };
  else delete data.checkinNote[day];
  saveData();
  renderJourney();
}

/* 点格子选情况的小气泡：11 种情况 + 清除。点外面就关。 */
let jvNotePop = null;
function closeJvNotePop() {
  if (jvNotePop) {
    jvNotePop.remove();
    jvNotePop = null;
    document.removeEventListener('click', onJvDocClick, true);
  }
}
function onJvDocClick(ev) {
  if (jvNotePop && !jvNotePop.contains(ev.target)) closeJvNotePop();
}
function openJvNotePop(day, rect) {
  closeJvNotePop();
  const cur = checkinNoteOf(day);
  const el = document.createElement('div');
  el.className = 'jv-note-pop';
  el.innerHTML =
    '<div class="jv-note-pop-h">' + escapeHtml(day) + ' 的情况</div>' +
    JV_NOTE_KINDS.map(k => '<button class="jv-note-opt' + (cur && cur.kind === k ? ' on' : '') +
      '" data-kind="' + k + '">' + k + '</button>').join('') +
    (cur ? '<button class="jv-note-opt clear" data-kind="">清除</button>' : '');
  document.body.appendChild(el);
  const w = el.offsetWidth, h = el.offsetHeight;
  let left = Math.round(rect.left + rect.width / 2 - w / 2);
  left = Math.max(8, Math.min(window.innerWidth - w - 8, left));
  let top = Math.round(rect.bottom + 6);
  if (top + h > window.innerHeight - 8) top = Math.max(8, Math.round(rect.top - h - 6));
  el.style.left = left + 'px';
  el.style.top = top + 'px';
  el.addEventListener('click', ev => {
    const b = ev.target.closest('[data-kind]');
    if (!b) return;
    const kind = b.dataset.kind || '';
    setCheckinNote(day, kind);
    closeJvNotePop();
    showToast(kind ? ('记下了：' + kind) : '已清掉这一天的情况');
  });
  jvNotePop = el;
  setTimeout(() => document.addEventListener('click', onJvDocClick, true), 0);
}
function moodEntryOf(day) {
  const m = data.mood && data.mood[day];
  return (m && (m.word || m.emoji)) ? m : null;
}

function renderJourney() {
  if (window.NvAudit) NvAudit.touch('journey');    // 【R194】同上
  if (!journeyDate) journeyDate = todayStr();
  const dateInput = document.getElementById('journeyDate');
  if (dateInput && dateInput.value !== journeyDate) dateInput.value = journeyDate;

  const today = todayStr();
  const thisWeek = weekStartOf(today);
  const weekStart = weekStartOf(journeyDate);
  const weekEnd = isoAddDays(weekStart, 6);

  // 右上角：本周写「今天」，别的周写截止日
  const rangeEl = document.getElementById('journeyRange');
  if (rangeEl) {
    rangeEl.textContent = (weekStart === thisWeek)
      ? '本周 · ' + mdOf(weekStart) + ' → 今天'
      : mdOf(weekStart) + ' → ' + mdOf(weekEnd);
  }
  // 本周 / 上周 高亮：看的是更早的周就两个都不亮
  document.querySelectorAll('#journeyWeekTabs .jv-tab').forEach(el => {
    el.classList.toggle('on', weekStart === isoAddDays(thisWeek, -7 * Number(el.dataset.journeyWeek)));
  });

  const rows = [];
  for (let i = 0; i < 7; i++) {
    const d = isoAddDays(weekStart, i);
    const future = d > today;
    const ts = (data.todos || []).filter(t => t.date === d);
    // 【2026.12.18 改】天级三态走统一取数：达标 / 点过未达标 / 没点
    const f = future ? null : NvDayFacts.of(data, d, today);
    const hit = f ? f.hitCount : 0;
    // 【2026.12.18 定稿】达标口径以桌面为准：当天打卡项**全部**到目标才算达标（深色实心）；
    // 打过但没打满（哪怕只差一项）一律 soft（浅底 + 中心淡点）；一点没点留空洞。
    // 桌面 home_page._day_state 是基准（met >= len(habits)），这里对等写成 hit >= total。
    const total = f ? f.checkins.length : 0;
    const ok = !!f && total > 0 && hit >= total;
    const soft = !!f && !ok && f.checkedCount > 0;
    rows.push({
      date: d, future, wd: i, hit,
      ok,
      soft,
      checked: f ? f.checkedCount : 0,
      mood: future ? null : moodEntryOf(d),
      note: future ? null : checkinNoteOf(d),
      todoT: ts.length, todoD: ts.filter(t => t.done).length,
    });
  }
  const passed = rows.filter(r => !r.future);            // 已过的日子才进分母
  const okDays = passed.filter(r => r.ok).length;
  const moodDays = passed.filter(r => r.mood).length;
  const todoT = rows.reduce((s, r) => s + r.todoT, 0);
  const todoD = rows.reduce((s, r) => s + r.todoD, 0);
  journeyStats = { okDays, passed: passed.length };

  const kpi = document.getElementById('journeyKpis');
  if (kpi) {
    const dash = '—';
    kpi.innerHTML =
      '<div><b>' + (passed.length ? okDays + '/' + passed.length : dash) + '</b><span>打卡达标</span></div>' +
      '<div><b>' + (todoT ? todoD + '/' + todoT : dash) + '</b><span>待办结掉</span></div>' +
      '<div><b>' + (passed.length ? moodDays + '/' + passed.length : dash) + '</b><span>心情记录</span></div>';
  }

  // 打卡七格：达标填色 / 断了留虚线空洞 / 未来留浅底
  // 【2026.12.18 改】每格可点：选了「情况」的格子内写两行小字（日期在上、情况在下）
  const cells = document.getElementById('journeyCells');
  if (cells) {
    cells.innerHTML = rows.map(r => {
      if (r.future) return '<i></i>';
      const cls = (r.ok ? 'ok' : (r.soft ? 'soft' : 'gap')) + (r.date === today ? ' today' : '');
      if (r.note) {
        return '<i class="' + cls + ' has-note" data-jvday="' + r.date +
          '" title="' + escapeHtml(r.date + ' · ' + r.note.kind + '（点击可改）') + '">' +
          '<b>' + mdOf(r.date) + '</b><span>' + escapeHtml(r.note.kind) + '</span></i>';
      }
      const hint = r.soft
        ? '（点过 ' + r.checked + ' 项但没打满，点击记一句情况）'
        : '（点击记一句情况）';
      return '<i class="' + cls + '" data-jvday="' + r.date +
        '" title="' + escapeHtml(r.date + hint) + '"></i>';
    }).join('');
  }

  // 星期标注：只有正在看本周时，才把今天那一列加粗
  const daysEl = document.getElementById('journeyDays');
  if (daysEl) {
    const todayWd = (weekStart === thisWeek)
      ? (new Date(today + 'T00:00:00').getDay() + 6) % 7 : -1;
    daysEl.innerHTML = WD_CN.map((w, i) =>
      '<span class="' + (i === todayWd ? 'on' : '') + '">' + w + '</span>').join('');
  }

  // 心情七条：颜色看效价，高度看唤醒；没记的那天留短条
  const moodEl = document.getElementById('journeyMoodBars');
  if (moodEl) {
    moodEl.innerHTML = rows.map(r => {
      if (r.future || !r.mood) return '<i></i>';
      const word = moodWordOf(r.mood);
      const info = moodInfoOfWord(word);
      const color = JV_VALENCE_COLOR[info ? info.valence : '中'] || JV_VALENCE_COLOR['中'];
      const h = JV_AROUSAL_HEIGHT[info ? info.arousal : '中'] || JV_AROUSAL_HEIGHT['中'];
      const tip = word || r.mood.emoji || '';
      return '<i style="height:' + h + '%;background:' + color + '" title="' + escapeHtml(tip) + '"></i>';
    }).join('');
  }

  // 本周结论：先看有没有断，再看断在哪天、后面接回几天
  const sayEl = document.getElementById('journeyLine');
  if (sayEl) {
    let say = '', muted = false;
    if (!passed.length) {
      say = '这一周还没开始'; muted = true;
    } else if (!okDays && moodDays === 0 && !passed.some(r => r.checked)) {
      say = '这一周还没有记录'; muted = true;
    } else {
      const gaps = passed.filter(r => !r.ok);
      if (!gaps.length) {
        say = '这 ' + passed.length + ' 天每天都达标了';
      } else {
        const g = gaps[0];
        let run = 0;
        for (const r of passed.filter(x => x.date > g.date)) { if (!r.ok) break; run++; }
        const head = g.soft
          ? '周' + WD_CN[g.wd] + '点过但没打满'
          : '打卡断在周' + WD_CN[g.wd];
        say = run > 0 ? head + '，后面 ' + run + ' 天接上了' : head;
        if (moodDays === 0) say += '，这周还没记心情';
      }
    }
    sayEl.textContent = say;
    sayEl.classList.toggle('muted', muted);
  }
}
/* ============================================
   模块显隐
   ============================================ */
function applyModuleVisibility() {
  // 【修改点】习惯卡已合并进"习惯与打卡"（card-checkin），map 中移除 habit；
  // card-checkin 只要 checkin 或 habit 任一开启即显示
  const map = { todo:'card-todo', mood:'card-mood', checkin:'card-checkin', quote:'card-quote', note:'card-note', journey:'card-journey' };
  Object.keys(map).forEach(k => {
    const el = document.getElementById(map[k]);
    if (el) el.style.display = data.modules[k] ? '' : 'none';
  });
  const checkinEl = document.getElementById('card-checkin');
  if (checkinEl) checkinEl.style.display = (data.modules.checkin || data.modules.habit) ? '' : 'none';
  // 【2026.12.08 修】便签已并进待办卡，没有 #card-note 了：开关改管卡内那块 #todoNoteBlock，
  // 否则点「便签」关掉后没有任何元素被隐藏，刷新后看着还是显示着
  // 【2026.12.09 再修】只关「待办」时便签被连带藏掉：便签块是 #card-todo 的子节点，
  // 父卡一 display:none 谁也看不见。现在待办关、便签开时把整块搬到 #card-note-standalone，
  // 待办开再搬回待办卡底部（原来就在最后一个子节点，append 回去位置不变）。
  const noteBlock = document.getElementById('todoNoteBlock');
  const noteHome = document.getElementById('card-todo');
  const noteShell = document.getElementById('card-note-standalone');
  const noteBody = document.getElementById('noteStandaloneBody');
  const todoOn = !!data.modules.todo;
  const noteOn = !!data.modules.note;
  // 【2026.12.11 再修】搬回待办卡时要落进 .card-body 里，不能直接 append 到 <section>：
  // initCollapsibleCards() 把标题之后的兄弟都收进 .card-body，折叠时只隐藏 .card-body；
  // 若便签块挂在 card 根上，待办收起后它会留在外面，看着「不跟着收起」。
  const foldBody = (host) => host.querySelector(':scope > .card-body') || host;
  if (noteBlock && noteShell && noteBody) {
    const target = todoOn ? foldBody(noteHome) : foldBody(noteBody);
    if (target && noteBlock.parentElement !== target) target.appendChild(noteBlock);
    noteBlock.classList.toggle('note-standalone', !todoOn);
    noteShell.style.display = (noteOn && !todoOn) ? '' : 'none';
  }
  if (noteBlock) noteBlock.style.display = noteOn ? '' : 'none';
  document.querySelectorAll('.toggle[data-module]').forEach(el => el.classList.toggle('on', !!data.modules[el.dataset.module]));
}

/* ============================================
   折叠概览数据：折叠时在标题右侧显示数据摘要
   ============================================ */
// 【修改点】根据卡片类型计算概览文本
function getCardOverviewData(card) {
  if (card.id === 'card-todo') {
    // 【本轮改】概览数字跟随当前筛选，与进度条同一数据源
    const all = getVisibleTodos();
    return `${all.filter(t => t.done).length}/${all.length}`;
  }
  if (card.id === 'card-checkin') {
    const done = data.checkins.filter(c => c.count >= c.target).length;
    return `${done}/${data.checkins.length}`;
  }
  if (card.id === 'card-mood') {
    const m = data.mood[todayStr()];
    return m ? (moodWordOf(m) || m.emoji || '—') : '—';
  }
  // 【2026.12.05 新增】坚持历程折叠后显示本周打卡达标天数
  if (card.id === 'card-journey' && journeyStats) {
    return journeyStats.passed ? `${journeyStats.okDays}/${journeyStats.passed}` : '—';
  }
  return null;
}
// 【修改点】插入/更新/移除某张卡片的概览数据（展开时移除，折叠时插入）
function updateCardOverview(card) {
  const title = card.querySelector(':scope > .card-title');
  if (!title) return;
  const anchor = title.querySelector('.card-title-right') || title;
  let chip = anchor.querySelector('.overview-data');
  if (!card.classList.contains('collapsed')) {
    if (chip) chip.remove();
    return;
  }
  const text = getCardOverviewData(card);
  if (text == null) { if (chip) chip.remove(); return; }
  if (!chip) {
    chip = document.createElement('span');
    chip.className = 'overview-data';
    anchor.appendChild(chip);
  }
  chip.textContent = text;
}
// 【修改点】批量刷新所有卡片的概览数据
function updateCardOverviews() {
  document.querySelectorAll('.card').forEach(updateCardOverview);
}

/* ============================================
   全局卡片折叠：动态包裹 .card-title 之后的兄弟节点
   ============================================ */
const COLLAPSE_KEY = 'Novarise_card_state'; // localStorage 键：{ cardId: true/false }

function loadCardStates() {
  try { return JSON.parse(localStorage.getItem(COLLAPSE_KEY)) || {}; }
  catch(e) { return {}; }
}
function saveCardState(cardId, collapsed) {
  const s = loadCardStates();
  s[cardId] = collapsed;
  try { localStorage.setItem(COLLAPSE_KEY, JSON.stringify(s)); } catch(e) {}
}

function initCollapsibleCards() {
  const states = loadCardStates();
  const cards = document.querySelectorAll('.card');
  cards.forEach((card, idx) => {
    // 给卡片一个唯一 id（没有就自动生成）
    const cardId = card.id || ('card-' + idx);
    if (!card.id) card.id = cardId;

    // 已经处理过就跳过
    if (card.dataset.collapseInit) return;

    // 兼容旧的 <details> 结构：把 summary 提到顶层，把 details-body 内容展开
    const oldDetails = card.querySelector(':scope > details');
    if (oldDetails) {
      const summary = oldDetails.querySelector(':scope > summary');
      const bodyInner = oldDetails.querySelector(':scope > .details-body') || oldDetails;
      // 把 summary 包装成统一的 .card-title（如果它还不是）
      if (summary) {
        summary.classList.add('card-title');
        summary.style.cursor = 'pointer';
        // 把 summary 插到 details 之前
        card.insertBefore(summary, oldDetails);
      }
      // 把 details 内部所有节点（除 summary）移到临时 fragment
      const frag = document.createDocumentFragment();
      Array.from(bodyInner.childNodes).forEach(n => frag.appendChild(n));
      // 删除 details
      card.removeChild(oldDetails);
      // 把 fragment 中的节点暂存，稍后统一包裹
      // 我们用一个临时 marker 记录这些节点
      card.__pendingBodyNodes = frag;
    }

    // 找到标题元素（.card-title）
    const title = card.querySelector(':scope > .card-title');
    if (!title) return;

    // 在标题右侧（card-title-right，否则整个 title 末尾）插入箭头
    let arrowAnchor = title.querySelector('.card-title-right') || title;
    const arrow = document.createElement('span');
    arrow.className = 'card-fold-arrow';
    arrow.textContent = '▾';
    arrowAnchor.appendChild(arrow);

    // 收集标题之后的所有兄弟节点，包进 .card-body
    const body = document.createElement('div');
    body.className = 'card-body';
    // 先把 details 解构出来的 pending 节点放进去
    if (card.__pendingBodyNodes) body.appendChild(card.__pendingBodyNodes);
    // 再把标题之后的兄弟节点移过来
    let node = title.nextSibling;
    while (node) {
      const next = node.nextSibling;
      body.appendChild(node);
      node = next;
    }
    // 把 body 追加到卡片末尾
    card.appendChild(body);

    // 还原折叠状态
    const collapsed = !!states[cardId];
    if (collapsed) card.classList.add('collapsed');
    // 【修改点】折叠状态恢复后立即补上概览数据
    updateCardOverview(card);

    // 点击标题切换折叠（click + touchend 双绑定）
    const toggle = (e) => {
      // 避免点到标题内的按钮/输入框时误触发（如视图切换 tab、清空按钮）
      if (e.target.closest('button, input, select, textarea, a, .view-tab, [data-nofold]')) return;
      const isCollapsed = card.classList.toggle('collapsed');
      saveCardState(cardId, isCollapsed);
      // 【修改点】折叠/展开时同步插入或移除概览数据
      updateCardOverview(card);
    };
    bindTap(title, toggle);

    card.dataset.collapseInit = '1';
  });
}

/* ============================================
   总刷新
   ============================================ */
function refreshAll() {
  normalizeCheckins();
  applyTheme(); renderHeader(); renderTodos();
  renderCheckins(); renderMoodCalendar(); renderQuote(); renderNote();
  renderJourney(); applyModuleVisibility();
  // 【修改点】折叠中的卡片概览数据也随数据变化实时刷新
  updateCardOverviews();
  document.querySelectorAll('#todoViewTabs .view-tab').forEach(el => el.classList.toggle('active', el.dataset.view === data.todoViewMode));
  document.querySelectorAll('#checkinViewTabs .view-tab').forEach(el => el.classList.toggle('active', el.dataset.mode === data.checkinViewMode));
  document.getElementById('todoSearch').value = data.todoSearch || '';
  // 【本轮改】#todoDate 是全页唯一日期框，兼作列表筛选：初始必须留空，
  // 留空 = 显示全部待办；一旦自动填今天，页面一打开就只筛当天，也回不到全部
  const todoDateEl = document.getElementById('todoDate');
  if (todoDateEl) todoDateEl.value = '';
  if (!journeyDate) journeyDate = todayStr();
  document.getElementById('journeyDate').value = journeyDate;
}

/* 【2026.12.18 新增】跨天看守：页面一直开着、过了零点要自动翻篇。
   不做这件事的话，countDate 还停在昨天，dayfacts 会把「今天」判成 0 次，
   但内存里的 item.count 仍是昨天的数字，用户随手点一下 +1 就会把昨天的次数写进今天。
   只在日期真的变了才动，平时每 30 秒一次空转（开销可以忽略）。 */
function startDayWatcher() {
  let lastDay = todayStr();
  setInterval(() => {
    const now = todayStr();
    if (now === lastDay) return;
    lastDay = now;
    data.checkinViewDate = '';       // 与启动时一致：回到今天视图
    selectedMoodDate = now;
    journeyDate = now;
    normalizeCheckins();
    saveData();
    refreshAll();
  }, 30 * 1000);
}

/* ============================================
   事件绑定
   ============================================ */
function bindTap(el, handler) {
  let touched = false;
  el.addEventListener('touchend', function(e) {
    // 【2026.12.02 修复 R01】标题栏里的按钮 / tab / 输入框有自己的 click 逻辑：
    // 这里若无条件 preventDefault，触屏上会把它们的 click 一起吃掉（表现为点了没反应）。
    // el 自身就是按钮时（如「添加」）保持原行为，避免同一动作触发两次。
    const hit = e.target.closest('button, input, select, textarea, a, .view-tab, [data-nofold]');
    if (hit && !el.matches('button, input, select, textarea, a')) return;
    touched = true; e.preventDefault(); handler(e);
    setTimeout(() => { touched = false; }, 350);
  }, { passive: false });
  el.addEventListener('click', function(e) { if (touched) return; handler(e); });
}

function bindEvents() {
  // 待办
  bindTap(document.getElementById('addTodoBtn'), addTodo);
  document.getElementById('todoInput').addEventListener('keydown', e => { if (e.key==='Enter'){e.preventDefault();addTodo();} });
  document.getElementById('todoInput').addEventListener('blur', debouncedAddFromBlur);
  document.getElementById('todoSearch').addEventListener('input', debounce(e => {
    data.todoSearch = e.target.value; saveData(); renderTodos();
  }, 200));
  const tc = document.getElementById('todoContainer');
  tc.addEventListener('click', handleTodoClick);
  tc.addEventListener('click', handleGroupToggle);
  document.getElementById('clearDoneBtn').addEventListener('click', clearDone);

  // 【2026.12.02 修复 R01】待办「按日期 / 按类型」切换原先没有点击处理：
  // 只有 refreshAll 里同步 active 样式，没人写 data.todoViewMode，列表自然不重排。
  const todoTabs = document.getElementById('todoViewTabs');
  if (todoTabs) {
    todoTabs.addEventListener('click', e => {
      const tab = e.target.closest('.view-tab');
      if (!tab) return;
      const mode = tab.dataset.view;
      if (!mode || mode === data.todoViewMode) return;
      data.todoViewMode = mode;
      saveData();
      todoTabs.querySelectorAll('.view-tab').forEach(el => el.classList.toggle('active', el === tab));
      renderTodos();
      updateCardOverviews();
    });
  }

  // --- 【本轮改】全页唯一日期框 #todoDate：既是新增日期，也是列表筛选 ---
  // 选完日期（日历弹层的确定）或点卡片外空白处都会触发一次刷新
  const dateEl = document.getElementById('todoDate');
  if (dateEl) {
    dateEl.addEventListener('change', () => { renderTodos(); updateCardOverviews(); });
    dateEl.addEventListener('blur', () => { renderTodos(); updateCardOverviews(); });
  }
  const clearDateBtn = document.getElementById('clearTodoDateBtn');
  if (clearDateBtn) clearDateBtn.addEventListener('click', clearDateTodos);

  // --- 【本轮新增】多选批量 与 组内手动排序 ---
  bindTodoBatchEvents();
  bindTodoDragEvents();

  // 【删除】原"习惯"卡片的 addHabitBtn / habitInput 绑定已随卡片合并移除

  // 每日打卡
  document.getElementById('checkinContainer').addEventListener('click', e => {
    const a = e.target.closest('[data-checkin-add]'); if (a) { checkinAdd(a.dataset.checkinAdd); return; }
    const m = e.target.closest('[data-checkin-minus]'); if (m) { checkinMinus(m.dataset.checkinMinus); return; }
    // 【2026.12.18 新增】看历史日期时的加减，只改那一天
    const ha = e.target.closest('[data-checkin-hadd]'); if (ha) { checkinApply(ha.dataset.checkinHadd, +1); return; }
    const hm = e.target.closest('[data-checkin-hminus]'); if (hm) { checkinApply(hm.dataset.checkinHminus, -1); return; }
    const d = e.target.closest('[data-checkin-del]'); if (d) { deleteCheckin(d.dataset.checkinDel); return; }
    const t = e.target.closest('[data-target-edit]'); if (t) { editTarget(t.dataset.targetEdit); return; }
    const tag = e.target.closest('[data-tag-id]');
    if (tag) {
      const id = tag.dataset.tagId;
      const item = data.checkins.find(x => String(x.id) === String(id));
      if (item) {
        const ds = viewCheckinDate();
        const cur = habitCountOn(item, ds);
        const op = confirm(`「${item.name}」${mdOf(ds)} 记的是 ${cur} 次\n\n确定 = +1\n取消 = -1`);
        checkinApply(id, op ? +1 : -1);
      }
    }
  });
  document.getElementById('checkinViewTabs').addEventListener('click', e => {
    const tab = e.target.closest('.view-tab'); if (!tab) return;
    data.checkinViewMode = tab.dataset.mode; saveData();
    document.querySelectorAll('#checkinViewTabs .view-tab').forEach(el => el.classList.toggle('active', el===tab));
    renderCheckins();
  });

  // 【修改点】新建习惯弹窗绑定（元素来自升级版 index.html，缺失时跳过）
  safeBind('openHabitFormBtn', 'click', openHabitForm);
  safeBind('hfSubmit', 'click', submitHabitForm);
  safeBind('hfCancel', 'click', closeHabitForm);
  safeBind('hfClose', 'click', closeHabitForm);
  safeBind('habitFormMask', 'click', e => { if (e.target === e.currentTarget) closeHabitForm(); });
  safeBind('hfName', 'keydown', e => { if (e.key === 'Enter') { e.preventDefault(); submitHabitForm(); } });
  safeBind('habitIconPicker', 'click', e => {
    const opt = e.target.closest('.habit-icon-option');
    if (!opt) return;
    opt.parentElement.querySelectorAll('.habit-icon-option').forEach(el => el.classList.remove('active'));
    opt.classList.add('active');
  });

  // 心情
  const moodWordsBox = document.getElementById('moodWords');
  if (moodWordsBox) moodWordsBox.addEventListener('click', e => {
    const btn = e.target.closest('.mood-word');
    if (btn) selectMoodWord(btn.dataset.word);
  });
  document.getElementById('moodNote').addEventListener('input', saveMoodNote);
  // 【2026.12.02 新增 R17】自己写一句：点「记下」或回车都算
  const moodCustomBtn = document.getElementById('moodCustomBtn');
  if (moodCustomBtn) moodCustomBtn.addEventListener('click', selectMoodCustom);
  const moodCustomInput = document.getElementById('moodCustomInput');
  if (moodCustomInput) moodCustomInput.addEventListener('keydown', e => {
    if (e.key === 'Enter') { e.preventDefault(); selectMoodCustom(); }
  });
  document.getElementById('calPrev').addEventListener('click', () => {
    calMonth--; if (calMonth<0){calMonth=11;calYear--;} renderMoodCalendar();
  });
  document.getElementById('calNext').addEventListener('click', () => {
    calMonth++; if (calMonth>11){calMonth=0;calYear++;} renderMoodCalendar();
  });
  document.getElementById('calGrid').addEventListener('click', e => {
    const day = e.target.closest('.cal-day'); if (!day) return;
    const ds = day.dataset.date;
    selectMoodDate(ds);   // 更新选中态（选中态仍保留）
    openMoodDetail(ds);   // 【修改点】点击日期弹出当天详情
  });

  // 【修改点】心情详情弹窗绑定（元素来自升级版 index.html，缺失时跳过）
  safeBind('mdClose', 'click', closeMoodDetail);
  safeBind('moodDetailModal', 'click', e => { if (e.target === e.currentTarget) closeMoodDetail(); });
  // 【11.24 新增】弹窗底部「跳转至当日」
  safeBind('mdJumpBtn', 'click', () => jumpToDate(mdCurrentDate));

  // 每日一句
  document.getElementById('newQuoteBtn').addEventListener('click', nextQuote);
  document.getElementById('favoriteQuoteBtn').addEventListener('click', favoriteCurrentQuote);
  document.getElementById('favoritesItems').addEventListener('click', e => {
    const del = e.target.closest('[data-fav-del]'); if (del) deleteFavorite(Number(del.dataset.favDel));
  });

  // 【11.24 新增】每日一句操作栏：自定义输入实时同步展示区
  const quoteInput = document.getElementById('quoteCustomInput');
  if (quoteInput) {
    quoteInput.addEventListener('input', () => {
      data.quote.customText = quoteInput.value;
      const t = document.getElementById('quoteText');
      if (t) t.textContent = quoteInput.value.trim() || (QUOTES[data.quote.currentIdx] || '');
    });
    // 失焦时落盘并回填输入框（避免每个按键都写 localStorage）
    quoteInput.addEventListener('change', () => { saveData(); renderQuote(); });
  }
  // 搜索句子库
  safeBind('quoteSearchBtn', 'click', openQuoteSearch);
  safeBind('qsClose', 'click', closeQuoteSearch);
  safeBind('quoteSearchMask', 'click', e => { if (e.target === e.currentTarget) closeQuoteSearch(); });
  safeBind('qsInput', 'input', e => renderQuoteSearchResults(e.target.value));
  safeBind('qsResults', 'click', e => {
    const item = e.target.closest('[data-qs-pick]'); if (!item) return;
    pickSearchResult(Number(item.dataset.qsPick));
  });
  // 收藏分类选择
  safeBind('qfClose', 'click', closeQuoteFav);
  safeBind('qfCancel', 'click', closeQuoteFav);
  safeBind('quoteFavMask', 'click', e => { if (e.target === e.currentTarget) closeQuoteFav(); });
  safeBind('qfCats', 'click', e => {
    const chip = e.target.closest('[data-qfcat]'); if (!chip) return;
    qfCat = chip.dataset.qfcat; renderQfCats();
  });
  safeBind('qfConfirm', 'click', confirmQuoteFav);
  // 我的收藏分类筛选
  safeBind('favFilterBar', 'click', e => {
    const chip = e.target.closest('[data-favcat]'); if (!chip) return;
    data.quote.favFilter = chip.dataset.favcat; saveData(); renderQuote();
  });
  // 习惯分类筛选
  safeBind('checkinCatFilter', 'click', e => {
    const chip = e.target.closest('[data-cat]'); if (!chip) return;
    data.checkinFilterCat = chip.dataset.cat; saveData();
    renderCheckins(); updateCardOverviews();
  });
  // 分类管理弹窗（待办 / 习惯共用）
  safeBind('checkinBackTodayBtn', 'click', () => jumpToDate(todayStr()));
  safeBind('todoCatManageBtn', 'click', () => openCatManage('todo'));
  safeBind('habitCatManageBtn', 'click', () => openCatManage('habit'));
  // 【2026.12.02 新增】管理习惯（R14）与通用确认框（R13）
  safeBind('habitItemManageBtn', 'click', openHabitItemManage);
  safeBind('hiClose', 'click', closeHabitItemManage);
  safeBind('habitItemMask', 'click', e => { if (e.target === e.currentTarget) closeHabitItemManage(); });
  safeBind('hiList', 'click', e => {
    const emo = e.target.closest('[data-hi-emoji]');
    if (emo) { habitCycleEmoji(+emo.dataset.hiEmoji); return; }
    const up = e.target.closest('[data-hi-up]');
    if (up) { habitMove(+up.dataset.hiUp, -1); return; }
    const down = e.target.closest('[data-hi-down]');
    if (down) { habitMove(+down.dataset.hiDown, 1); return; }
    const del = e.target.closest('[data-hi-del]');
    if (del) { habitDelete(+del.dataset.hiDel); return; }
  });
  safeBind('hiList', 'change', e => {
    const inp = e.target.closest('[data-hi-name]');
    if (inp) habitRename(+inp.dataset.hiName, inp.value);
  });
  safeBind('confirmOk', 'click', () => closeConfirm(true));
  safeBind('confirmCancel', 'click', () => closeConfirm(false));
  safeBind('confirmMask', 'click', e => { if (e.target === e.currentTarget) closeConfirm(false); });
  safeBind('cmClose', 'click', closeCatManage);
  safeBind('catManageMask', 'click', e => { if (e.target === e.currentTarget) closeCatManage(); });
  safeBind('cmAdd', 'click', () => addCategory(document.getElementById('cmInput').value));
  safeBind('cmInput', 'keydown', e => { if (e.key === 'Enter') { e.preventDefault(); addCategory(e.target.value); } });
  safeBind('cmList', 'click', e => {
    const rn = e.target.closest('[data-cm-rename]'); if (rn) { renameCategory(Number(rn.dataset.cmRename)); return; }
    const dl = e.target.closest('[data-cm-del]'); if (dl && !dl.disabled) { deleteCategory(Number(dl.dataset.cmDel)); return; }
  });

  // 便签
  const noteSaveDebounced = debounce(saveNote, 500);
  document.getElementById('noteArea').addEventListener('input', () => {
    noteDirty = true;
    const saved = document.getElementById('noteSaved');
    if (saved) saved.textContent = '正在保存…';
    noteSaveDebounced();
  });
  // 【2026.12.16 新增】离开输入框 / 切后台时立刻落库，不等防抖
  document.getElementById('noteArea').addEventListener('blur', () => { flushNote(); });
  document.addEventListener('visibilitychange', () => { if (document.hidden) flushNote(); });
  window.addEventListener('beforeunload', () => { flushNote(); });
  const noteCopyBtn = document.getElementById('noteCopyBtn');
  if (noteCopyBtn) noteCopyBtn.addEventListener('click', copyNote);
  const noteBackBtn = document.getElementById('noteBackToday');
  if (noteBackBtn) noteBackBtn.addEventListener('click', noteBackToday);

  // 主题
  document.getElementById('themeToggle').addEventListener('click', () => {
    data.darkMode = !data.darkMode; saveData(); applyTheme();
    document.getElementById('darkModeToggle').classList.toggle('on', data.darkMode);
  });

  // 设置面板
  document.getElementById('settingsBtn').addEventListener('click', openSettings);
  document.getElementById('closeSettings').addEventListener('click', closeSettings);
  document.getElementById('settingsOverlay').addEventListener('click', e => { if (e.target===e.currentTarget) closeSettings(); });

  // 【2026.12.18 增，R194】数据体检弹层（只读）
  document.getElementById('dataAuditBtn').addEventListener('click', openDataAudit);
  document.getElementById('auditClose').addEventListener('click', closeDataAudit);
  document.getElementById('auditOverlay').addEventListener('click', e => { if (e.target===e.currentTarget) closeDataAudit(); });
  document.getElementById('auditRerun').addEventListener('click', () => {
    refreshViews('体检'); renderAuditList(); showToast('已重新体检');
  });

  // 昵称（失焦保存 + Toast）
  document.getElementById('nicknameInput').addEventListener('change', e => {
    data.nickname = e.target.value.trim() || '小伙伴';
    saveData(); renderHeader();
    showToast('个人信息已保存');
  });

  // 头像 emoji 选择
  document.getElementById('avatarPicker').addEventListener('click', e => {
    if (e.target.classList.contains('emoji-option')) {
      applyAvatar(e.target.dataset.emoji, 'emoji');
    }
  });

  /* 【2026.12.18 改｜两条死规矩】头像：不裁切、不压缩
     1) 不裁切：任何情况下都按原比例缩放，绝不取中心正方形（旧实现是中心方形裁切，违规）
     2) 不压缩：dataURL 不超过 AVATAR_LIMIT 时**原样保存原图**，一个字节都不动；
        超过分界线才等比缩到线内——这是用户批准的例外，且必须等比、不得裁切
     3) 预览与大图读的都是 data.avatar 本身；超线时它已经是缩过的，
        设置面板用一行小字如实写「已等比缩到 W×H（未裁切）」，不假装是原图 */
  const AVATAR_LIMIT = Math.round(1.1 * 1024 * 1024);   // dataURL 字符数上限（localStorage 全域约 5MB，留余量）
  const AVATAR_MAX_SIDE = 1600;                          // 原图长边超过它才缩，缩小也等比

  function readFileAsDataURL(file) {
    return new Promise((resolve, reject) => {
      const fr = new FileReader();
      fr.onerror = () => reject(new Error('read'));
      fr.onload = () => resolve(String(fr.result));
      fr.readAsDataURL(file);
    });
  }

  function imageSize(url) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve({ img, w: img.width, h: img.height });
      img.onerror = () => reject(new Error('decode'));
      img.src = url;
    });
  }

  // 等比画到新画布：同一个 scale 同时作用于宽高，不裁掉任何一边
  function drawScaled(img, scale) {
    const w = Math.max(1, Math.round(img.width * scale));
    const h = Math.max(1, Math.round(img.height * scale));
    const cv = document.createElement('canvas');
    cv.width = w; cv.height = h;
    const cx = cv.getContext('2d');
    cx.imageSmoothingQuality = 'high';
    cx.drawImage(img, 0, 0, img.width, img.height, 0, 0, w, h);
    return { cv, w, h };
  }

  function encodeCanvas(cv, q) {
    const webp = cv.toDataURL('image/webp', q);
    if (webp.indexOf('data:image/webp') === 0) return webp;
    // 不支持 webp：铺白底再给 JPEG，避免透明区发黑（仍然不裁切）
    const cx = cv.getContext('2d');
    cx.globalCompositeOperation = 'destination-over';
    cx.fillStyle = '#fff';
    cx.fillRect(0, 0, cv.width, cv.height);
    cx.globalCompositeOperation = 'source-over';
    return cv.toDataURL('image/jpeg', q);
  }

  /* 把一张 dataURL 收进体积线内：先缩长边到 1600，再逐档「降质量 → 缩边」，全程等比 */
  function fitImageDataUrl(srcUrl, limit) {
    return imageSize(srcUrl).then(({ img, w, h }) => {
      let scale = Math.min(1, AVATAR_MAX_SIDE / Math.max(w, h));
      let last = null;
      for (let i = 0; i < 14; i++) {
        const { cv, w: cw, h: ch } = drawScaled(img, scale);
        let url = encodeCanvas(cv, 0.92);
        last = { url, w: cw, h: ch, bytes: url.length, origW: w, origH: h };
        if (url.length <= limit) return last;
        const q = encodeCanvas(cv, 0.6);
        if (q.length < url.length) {
          last = { url: q, w: cw, h: ch, bytes: q.length, origW: w, origH: h };
          if (q.length <= limit) return last;
        }
        if (Math.max(cw, ch) <= 240) break;
        scale *= 0.82;
      }
      return last;
    });
  }

  /* 上传入口：先读原图，够小就原样用；超线才等比缩，并带一份 meta 给界面写实话 */
  function prepareAvatar(file) {
    return readFileAsDataURL(file).then(src => {
      const size = src.length;
      if (size <= AVATAR_LIMIT) {
        return imageSize(src).then(({ w, h }) => ({
          url: src, kept: true, w, h, origW: w, origH: h, bytes: size,
        }));
      }
      // 超线分支：fitImageDataUrl 只负责缩，这里补上 kept=false（它就是「缩过的」）
      return fitImageDataUrl(src, AVATAR_LIMIT).then(out => ({
        url: out.url, kept: false, w: out.w, h: out.h,
        origW: out.origW, origH: out.origH, bytes: out.bytes,
      }));
    });
  }

  /* 存量大头像：旧实现会把它们无条件压成 320×320 并裁成方形（两条规矩都违规，已撤）。
     现在只处理「超过体积线」的，按新规则等比缩，线内的原样不动。 */
  function fitStoredAvatar() {
    const a = data.avatar;
    if (typeof a !== 'string' || a.indexOf('data:image/') !== 0) return;
    if (a.length <= AVATAR_LIMIT) return;
    fitImageDataUrl(a, AVATAR_LIMIT).then(out => {
      if (!out || !out.url || out.url.length >= a.length) return;
      data.avatar = out.url;
      data.avatarMeta = { kept: false, w: out.w, h: out.h, bytes: out.url.length,
        origW: out.origW, origH: out.origH, at: todayStr() };
      saveData();
      renderHeader();
      renderAvatar(document.getElementById('avatarPreviewSm'));
      renderAvatarMeta();
    }).catch(() => {});
  }
  setTimeout(fitStoredAvatar, 0);

  /* 一行实情小字由顶层 renderAvatarMeta() 统一渲染（它要用到 applyAvatar 那边的状态），
     这里只负责调用，不重复实现。 */

  /* 【2026.12.18 增·再改】点按钮到系统文件框弹出之间，Edge 侧可能等几秒（实测我们自己的
     JS 只占 0.3ms，剩下都在系统对话框那边，应用层改不了）。既然改不了那几秒，就把「等」
     变得看得见：按下去立刻把按钮改成「正在打开…」并置灰，框一弹出来（页面失焦）就恢复；
     真弹不出来就 6 秒后恢复并给一句提示。同时挡住连点——置灰期间再点不会再开第二个框。 */
  const upLabel = document.querySelector('label[for="avatarFileInput"]');
  if (upLabel) {
    const UP_TEXT = upLabel.textContent;
    let reviveTimer = 0;
    const restoreUpload = () => {
      clearTimeout(reviveTimer);
      upLabel.classList.remove('opening');
      upLabel.textContent = UP_TEXT;
    };
    upLabel.addEventListener('click', e => {
      if (upLabel.classList.contains('opening')) { e.preventDefault(); return; }
      upLabel.classList.add('opening');
      upLabel.textContent = '正在打开…';
      let left = false;
      const onBlur = () => { left = true; restoreUpload(); };
      window.addEventListener('blur', onBlur, { once: true });
      reviveTimer = setTimeout(() => {
        window.removeEventListener('blur', onBlur);
        if (!left) showToast('文件选择器还没打开，再点一次试试');
        restoreUpload();
      }, 6000);
    });
  }

  // 上传本地图片（【2026.12.04 改】按钮已是 <label for="avatarFileInput">，不再 JS 触发 click）
  document.getElementById('avatarFileInput').addEventListener('change', e => {
    const file = e.target.files[0];
    e.target.value = '';
    if (!file) return;
    if (!/^image\//.test(file.type)) { showToast('请选一张图片'); return; }
    if (file.size > 20 * 1024 * 1024) { showToast('图片超过 20MB，换一张小一点的'); return; }
    prepareAvatar(file)
      .then(r => {
        applyAvatar(r.url, 'local', r);
        if (r.kept) showToast('原图已保存（' + r.w + '×' + r.h + '）');
        else showToast('超过 ' + Math.round(AVATAR_LIMIT / 1024) + ' KB 线，已等比缩到 '
          + r.w + '×' + r.h + '（未裁切）');
      })
      .catch(() => showToast('这张图片读不出来，换一张试试'));
  });

  // 网络图片 URL
  document.getElementById('avatarUrlInput').addEventListener('change', e => {
    const url = e.target.value.trim();
    if (!url) return;
    if (!/^https?:\/\/.+/i.test(url)) { showToast('请输入以 http(s):// 开头的链接'); return; }
    applyAvatar(url, 'url');
  });

  // 点击顶部头像打开设置
  document.getElementById('avatar').addEventListener('click', openSettings);

  /* 【2026.12.18 新增】预览点开看大图：读的就是 data.avatar 本身，
     所以线内是原图，超线时是「缩过但没裁」的那张，靠上面那行小字区分。 */
  const lb = document.getElementById('avatarLightbox');
  const lbImg = document.getElementById('avatarLightboxImg');
  const sm = document.getElementById('avatarPreviewSm');
  if (lb && lbImg && sm) {
    sm.addEventListener('click', () => {
      const a = data.avatar || '';
      if (!isImageAvatar(a)) return;
      lbImg.src = a;
      lb.classList.add('open');
    });
    lb.addEventListener('click', () => lb.classList.remove('open'));
  }

  // 主题色
  document.getElementById('colorPicker').addEventListener('click', e => {
    if (e.target.classList.contains('color-dot')) {
      data.themeColor = e.target.dataset.color; saveData(); applyTheme();
      document.querySelectorAll('.color-dot').forEach(el => el.classList.toggle('active', el===e.target));
      showToast('主题色已保存');
    }
  });
  document.getElementById('darkModeToggle').addEventListener('click', () => {
    data.darkMode = !data.darkMode; saveData(); applyTheme();
    document.getElementById('darkModeToggle').classList.toggle('on', data.darkMode);
  });
  document.querySelectorAll('.toggle[data-module]').forEach(el => {
    el.addEventListener('click', () => {
      const k = el.dataset.module; data.modules[k] = !data.modules[k]; saveData(); applyModuleVisibility();
    });
  });
  document.getElementById('clearCheckinsBtn').addEventListener('click', clearAllCheckins);
  // 【2026.12.06 改（R64/R65）】导出与导入各只剩一颗按钮，逻辑搬到 core/report.js：
  // 导出弹窗要切版本、勾类别，导入要按文件内容分流，都放不进这一处 bindEvents 里。
  document.getElementById('resetBtn').addEventListener('click', resetData);
  // 【新增】快照恢复
  const snapBtn = document.getElementById('snapRestoreBtn');
  if (snapBtn) snapBtn.addEventListener('click', function () {
    const sel = document.getElementById('snapSelect');
    const day = sel ? sel.value : '';
    if (!day) { showToast('暂无可恢复的快照'); return; }
    restoreSnapshot(day);
    renderSnapOptions();
  });

  // 坚持历程日期选择：选哪一天，就看那一天所在的那一周
  document.getElementById('journeyDate').addEventListener('change', e => {
    journeyDate = e.target.value || todayStr();
    renderJourney();
  });

  // 【2026.12.05 改】坚持历程改成周视图，卡内不再有可编辑明细，
  // 原 journeyDetail 的点击/输入委托整块删除；这里只留本周/上周切换。
  const weekTabs = document.getElementById('journeyWeekTabs');
  if (weekTabs) weekTabs.addEventListener('click', e => {
    const btn = e.target.closest('[data-journey-week]');
    if (!btn) return;
    journeyDate = isoAddDays(weekStartOf(todayStr()), -7 * Number(btn.dataset.journeyWeek));
    renderJourney();
  });

  // 【2026.12.18 新增】点打卡格子记一句情况（只标注，不改达标判定）
  const jvCellsEl = document.getElementById('journeyCells');
  if (jvCellsEl) jvCellsEl.addEventListener('click', e => {
    const cell = e.target.closest('[data-jvday]');
    if (!cell) return;
    openJvNotePop(cell.dataset.jvday, cell.getBoundingClientRect());
  });

  // 【修改点】AI 输入框高度自适应
  // 说明：现在 index.html 里的 #aiChatInput 还是单行 <input type="text">，
  // 对单行 input 设 height = scrollHeight 会把输入框撑高、外观走形，
  // 所以只在控件确实换成 <textarea> 时才接管，当前版本零副作用。
  const aiInputEl = document.getElementById('aiChatInput');
  if (aiInputEl) {
    aiInputEl.addEventListener('input', function () {
      if (this.tagName !== 'TEXTAREA') return;
      this.style.height = 'auto';
      this.style.height = this.scrollHeight + 'px';
    });
  }
}

// ========== 【分区 6】页面初始化入口（主业务启动：读数据 → 包裹卡片 → 绑事件 → 首渲染） ==========
// ---------- 启动 ----------
/* 【2026.12.02 新增 R16】心情卡右上角的「!」：填一次模型 ↔ 图 对照浮层并绑定悬停 0.5s。
   表在 core/archive.js 的 MODEL_ROWS，桌面端 core/models.py 是同一份内容。 */
function initMoodHelp() {
  const box = document.getElementById('moodHelp');
  if (!box || box.dataset.built === '1') return;
  const A = window.NvArchive;
  if (!A || typeof A.helpHTML !== 'function') return;
  box.innerHTML = A.helpHTML();
  A.bindHelp(box);
  box.dataset.built = '1';
}

document.addEventListener('DOMContentLoaded', () => {
  loadData();
  // 【2026.12.08 加】读完数据先按开关定显隐，再包裹卡片、渲染内容：
  // 否则被关掉的卡片会先画出来再消失，刷新时看着像「信息闪一下全没了」
  applyModuleVisibility();
  // 【11.24】习惯区的「历史日期视图」只在本次跳转内临时生效：刷新/重开页面一律回到今天，
  // 否则一进来就是一堆只读的旧习惯，容易让人以为打卡坏了
  data.checkinViewDate = '';
  selectedMoodDate = todayStr();
  journeyDate = todayStr();
  initCollapsibleCards();  // 先动态包裹所有卡片，再绑定事件和渲染内容
  bindEvents();
  refreshAll();
  initMoodHelp();
  writeSnapshot();         // 【新增】每天首次打开存一份快照，防误删
  startDayWatcher();       // 【2026.12.18 新增】页面长期开着时，过零点自动翻篇
});

/* ============================================
   【补充实现】设置面板 / 头像 / 数据导入导出
   —— 原文件里 openSettings、closeSettings、applyAvatar、exportData、
      importData、resetData 这 6 个函数只有调用、没有定义。
      缺了它们，bindEvents() 执行到「设置」按钮那一行就会抛出
      ReferenceError: openSettings is not defined，后面的绑定全部失效，
      且 DOMContentLoaded 回调中断导致 refreshAll() 不执行（页面数据区空白）。
      这里按既有数据模型补齐实现，不改动上面任何原有逻辑。
   ============================================ */
/* ============================================
   【2026.12.18 增，台账 R194 / T151】数据体检（只读）
   —— 规则全在 core/audit.js（K1–K6 数据自洽 + F1 读源核对），这里只负责摆出来；
     体检本身不改数据、不写库。
   —— 读源核对（F1）自 2026-12-18 起常开，不打开这个弹层也在记；
     弹层只负责把 K1–K6 六条规则跑一遍并显示出来。
   ============================================ */
function auditEsc(s) {
  return String(s == null ? '' : s).replace(/[&<>"]/g, ch => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[ch]));
}
function renderAuditList() {
  const A = window.NvAudit;
  const box = document.getElementById('auditList');
  const sum = document.getElementById('auditSummary');
  if (!A || !box) return;
  const list = A.audit(data);
  if (!list.length) {
    box.innerHTML = '<div class="audit-item ok"><span class="code">OK</span><span>六条规则都没查出问题：' +
      '今天桶与日志对得上、日志里没有未来日期、情况都落在有打卡的日子、词都在词表里、' +
      '连击与日志出入不大、没有孤儿记录。</span></div>';
    if (sum) sum.textContent = '体检 ' + A.today() + ' · 0 处可疑';
    return;
  }
  const rank = { error: 3, warn: 2, info: 1 };
  const sorted = list.slice().sort((a, b) => (rank[b.level] || 0) - (rank[a.level] || 0));
  box.innerHTML = sorted.map(x =>
    '<div class="audit-item ' + auditEsc(x.level || 'info') + '">' +
      '<span class="code">' + auditEsc(x.code) + '</span><span>' + auditEsc(x.msg) + '</span></div>'
  ).join('');
  if (sum) sum.textContent = '体检 ' + A.today() + ' · ' + list.length + ' 处可疑（只报不改）';
}
function openDataAudit() {
  if (window.NvAudit) NvAudit.debug(true);
  refreshViews('体检');            // 跑一轮帧守卫，顺带把读源核对补上
  renderAuditList();
  const overlay = document.getElementById('auditOverlay');
  if (overlay) overlay.classList.add('open');
}
function closeDataAudit() {
  const overlay = document.getElementById('auditOverlay');
  if (overlay) overlay.classList.remove('open');
  // 【2026.12.18 改】这里原来会 NvAudit.debug(false)，等于「开一次体检就把常开核对关掉」。已删。
}

function openSettings() {
  const overlay = document.getElementById('settingsOverlay');
  if (!overlay) return;
  overlay.classList.add('open');            // CSS: .settings-overlay.open { display:flex }
  renderSnapOptions();                      // 【新增】填充快照下拉
  const nickname = document.getElementById('nicknameInput');
  if (nickname) nickname.value = data.nickname || '';
  renderAvatar(document.getElementById('avatarPreviewSm'));   // 头像预览
  renderAvatarMeta();                                        // 【2026.12.18 增】原图/缩过的实情
  // 主题色选中态
  document.querySelectorAll('.color-dot').forEach(el => el.classList.toggle('active', el.dataset.color === data.themeColor));
  // 深色模式开关
  const darkToggle = document.getElementById('darkModeToggle');
  if (darkToggle) darkToggle.classList.toggle('on', !!data.darkMode);
  // 模块开关
  document.querySelectorAll('.toggle[data-module]').forEach(el => el.classList.toggle('on', !!data.modules[el.dataset.module]));
}

function closeSettings() {
  const overlay = document.getElementById('settingsOverlay');
  if (overlay) overlay.classList.remove('open');
}

/* 【2026.12.18 增】一行实情小字：手里这张是原图，还是超线等比缩过的（都没裁切）。
   放在顶层，因为 openSettings / applyAvatar / 开机迁移三处都要调它。 */
function renderAvatarMeta() {
  const el = document.getElementById('avatarMeta');
  if (!el) return;
  const a = data.avatar || '';
  const m = data.avatarMeta || {};
  if (!isImageAvatar(a)) { el.textContent = ''; return; }
  if (a.indexOf('data:image/') !== 0) {
    el.textContent = '网络图片 · ' + a.replace(/^https?:\/\//, '').slice(0, 40);
    return;
  }
  const kb = Math.max(1, Math.round((m.bytes || a.length) / 1024));
  const wh = (m.w && m.h) ? ' · ' + m.w + '×' + m.h : '';
  el.textContent = (m.kept === false ? '已等比缩到线内（未裁切）' + wh : '按原图保存' + wh) + ' · ' + kb + ' KB';
}

// 保存头像（支持 emoji / 本地图片 Base64 / 网络 URL，三者统一交给 renderAvatar 渲染）
// 【2026.12.18 改】多收一个 meta：记下「这张是原图，还是超线等比缩过的（未裁切）」，
// 界面据此如实写字，不把缩过的当原图宣传。
function applyAvatar(value, source, meta) {
  if (!value) return;
  data.avatar = value;
  if (meta) {
    data.avatarMeta = { kept: meta.kept !== false, w: meta.w || 0, h: meta.h || 0,
      bytes: meta.bytes || value.length, origW: meta.origW || 0, origH: meta.origH || 0,
      at: todayStr() };
  } else if (source === 'emoji') {
    data.avatarMeta = { kind: 'emoji', at: todayStr() };
  } else {
    data.avatarMeta = { kind: source || 'other', bytes: value.length, at: todayStr() };
  }
  saveData();
  renderHeader();                                            // 顶部头像
  renderAvatar(document.getElementById('avatarPreviewSm'));  // 设置面板预览
  renderAvatarMeta();                                        // 一行实情小字
  // emoji 选中态
  document.querySelectorAll('.emoji-option').forEach(el =>
    el.classList.toggle('active', source === 'emoji' && el.dataset.emoji === value)
  );
  showToast('头像已更新');
}

/* 【2026.12.06 改（R64/R65）】原来的 exportData / importData 两个函数已删除：
   导出只剩「导出报告」一份 HTML（core/report.js），导入也从同一份文件取数，
   旧 JSON 仍能读，但入口与格式都归到 report.js 一处，免得再出现三套格式。 */

function resetData() {
  if (!confirm('确定恢复默认数据吗？当前所有待办、打卡、心情记录都会被清空。')) return;
  data = defaultData();
  saveData();
  refreshAll();
  showToast('已恢复默认');
}

/* ============================================
   【新增 C】事件绑定 + 与 index.html 内联旧脚本去重
   index.html 底部有一段内联 IIFE，给「游戏按钮 / AI 球 / 发送 / 回车」
   绑了上一轮的临时占位逻辑。两套逻辑同时收到一次点击会互相打架：
     · AI 一次发送追加两条用户消息
     · 悬浮球被开关两次，等于点了没反应
   这里在 document 的【捕获阶段】拦下这些事件并改用本文件的实现，
   内联旧实现不会再被执行。将来把那段内联脚本删掉，这段拦截依然正常。
   ============================================ */
// ========== 【分区 6】页面初始化入口（游戏面板 / AI / 事件拦截的初始化） ==========
document.addEventListener('DOMContentLoaded', () => {
  ensureGdBackBtn();

  // 【本轮】模型选择器：记住上次选中的平台；没有记录时回落到阿里云百炼（QWEN）
  const modelSel = document.getElementById('aiModelSelect');
  if (modelSel) {
    let savedPlatform = '';
    try { savedPlatform = localStorage.getItem('novarise_ai_model') || ''; } catch (e) { /* 隐私模式读不到就走默认 */ }
    // 记录里的平台已经不存在（比如被删掉的旧选项）时，同样回落 QWEN，不留一个空选择
    modelSel.value = (savedPlatform && AI_PROVIDERS[savedPlatform]) ? savedPlatform : 'dashscope';
    modelSel.addEventListener('change', () => {
      try { localStorage.setItem('novarise_ai_model', modelSel.value); } catch (e) {}
      refreshAiKeyDot();
    });
  }

  bindRightPanelToggle();   // 【Bug2 修复】游戏面板默认收起，🎮 球展开、面板 ✕ 收起

  refreshAiKeyDot();      // 按当前平台的 Key 校正状态灯（晚于 index.html 内联 IIFE 执行）

  // 点击类事件拦截
  document.addEventListener('click', e => {
    const t = e.target;
    if (!t || !t.closest) return;

    const gameItem = t.closest('.rp-game');
    if (gameItem) { e.stopPropagation(); handleGameClick(gameItem); return; }

    if (t.closest('#aiChatBtn')) { e.stopPropagation(); toggleAiChat(); return; }
    if (t.closest('#aiChatSend')) { e.stopPropagation(); sendAiMessage(); return; }
    if (t.closest('#closeAiChat')) { e.stopPropagation(); closeAiChat(); return; }
    // ⚙️ 改为 prompt 采集 Key：拦在捕获阶段，index.html 里那个设置浮层不再弹出
    if (t.closest('#aiSettingsBtn')) { e.stopPropagation(); promptAiApiKey(); return; }

    // ========== 【11.23 新增】点击空白自动收起面板 ==========
    // 以上 5 条核心绑定全部原样保留；以下代码只在“未命中任何一条分支”、即点了空白处时才执行
    const target = e.target;
    if (!target || !target.closest) return;

    // 1. AI 聊天面板：展开状态下，点击面板外区域自动收起
    const aiPanel = document.getElementById('aiChatPanel');
    if (aiPanel && aiPanel.style.display === 'flex') {
      if (!target.closest('#aiChatPanel') && !target.closest('#aiChatBtn') && !target.closest('#aiSettingsBtn')) {
        if (typeof closeAiChat === 'function') closeAiChat();
      }
    }

    // 2. 右侧游戏菜单：展开状态下，点击面板外区域自动收起
    const rightPanel = document.getElementById('rightPanel');
    const rpOpenBtn = document.getElementById('rpOpenBtn');
    if (rightPanel && rightPanel.style.display !== 'none') {
      if (!target.closest('#rightPanel') && !target.closest('#rpOpenBtn')) {
        rightPanel.style.display = 'none';
        if (rpOpenBtn) rpOpenBtn.style.display = 'flex';
      }
    }

    // 3. 设置面板：点击遮罩层自动关闭
    const settingsOverlay = document.getElementById('settingsOverlay');
    if (settingsOverlay && settingsOverlay.classList.contains('open')) {
      if (target === settingsOverlay && typeof closeSettings === 'function') {
        closeSettings();
      }
    }
  }, true);

  // 输入框回车逻辑：电脑端发送，手机端不发送
  document.addEventListener('keydown', e => {
    const t = e.target;
    if (!t || t.id !== 'aiChatInput') return;
    if (e.key !== 'Enter' || e.shiftKey) return;

    const isMobile = window.innerWidth < 768;

    // 手机端：Enter 不发送。这里依然要 stopPropagation —— 否则事件会继续落到
    // 分区 5 的旧聊天逻辑上，触发 sendMessage() 往面板里塞一条
    // “（AI 服务尚未接入…）” 的假回复。
    if (isMobile) { e.stopPropagation(); return; }

    // 电脑端：Enter 发送（Shift+Enter 不拦截，留给换行）
    e.stopPropagation();
    e.preventDefault();
    sendAiMessage();
  }, true);

  // 【本轮】点击面板外部关闭 AI 聊天面板
  // 上面的点击拦截走的是捕获阶段 + stopPropagation，点球 / 点面板内部时事件根本走不到这里，
  // 所以这个监听只处理“点了别处”这一种情况，不会和开关逻辑打架。
  document.addEventListener('click', e => {
    const panel = document.getElementById('aiChatPanel');
    if (!panel) return;
    if (panel.style.display !== 'flex') return;      // 面板本来就收着，不用管

    const t = e.target;
    if (!t || !t.closest) return;
    if (t.closest('#aiChatPanel')) return;            // 点在面板内部
    if (t.closest('#aiChatBtn')) return;              // 点悬浮球（由上面的拦截负责开关）
    if (t.closest('#aiSettingsBtn')) return;          // ⚙️ 交给 prompt 逻辑处理

    closeAiChat();
  });
});

/* ============================================
   【2026.12.06 新增（R64）】给 core/report.js 的取数口
   为什么要有它：data 是脚本作用域的 let，别的文件拿不到；导出必须用内存里这份
   （可能还没落盘），所以开三个口子：读当前数据、写回导入结果、立刻存快照。
   只开这三个，别的函数不往外透。
   ============================================ */
window.NvLife = {
  appVersion: APP_VERSION,
  dataVersion: DATA_VERSION,
  getData: function () { return data; },
  // 导入回填：只覆盖文件里带来的字段，没带来的保持原样（外发版缺类不能把现有数据冲掉）
  applyImported: function (obj, mergeKeys) {
    if (!obj || typeof obj !== 'object') return false;
    const next = migrateData(obj);
    const keys = Array.isArray(mergeKeys) && mergeKeys.length ? mergeKeys : Object.keys(next);
    keys.forEach(function (k) {
      if (next[k] !== undefined) data[k] = next[k];
    });
    data.version = DATA_VERSION;
    saveData();
    refreshAll();
    return true;
  },
  snapshotNow: function (force) { return writeSnapshot(!!force); },
  // 【2026.12.16 新增】导出报告前先把便签输入框里没落库的字存下来，
  // 否则导出拿到的是旧值，用户以为「导完便签就没了」。
  flushNote: function () { flushNote(); },
  listSnapshots: listSnapshots
};
