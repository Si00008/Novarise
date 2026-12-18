/* audit.js —— 数据体检 + 刷新守卫（2026.12.18，台账 R194 / T151）

   一个文件装四件事，业务代码只多一行调用，不往各模块里散检查：

     1) rev      写库版本号。写点不用记，saveData() 里 bump 一次就够。
     2) 帧守卫   refresh() 前后比对 rev；渲染期间数据又被改了，就再刷一次（上限 2 次，
                 防「刷不完就死循环」）。解决「改了这处那处不动、或者显示的是旧值」。
     3) 足迹    本帧里哪些视图真的走了 NvDayFacts。抓「新写的模块自己算一遍、没转调统一取数」
                 的那一类漏网，只记一条 warn，不改数、不拦渲染。
                 2026-12-18 起默认常开（曾默认关）：核对只在 refreshViews() 那一帧里进行，
                 而那一帧必定调用 renderMoodCalendar() 与 renderJourney()，两者的 touch()
                 都在函数第一行、早于任何分支，所以「面板没打开就误报」的情形并不存在；
                 开销只是每帧两次字符串比较。直接调 renderXxx 的帧没有 beginFrame，
                 不会被判，也就不会误报。若将来 refreshViews 改成按需渲染（某模块关掉
                 就跳过渲染），必须同步收窄 required 名单，否则会开始误报。
     4) 体检     audit(life) 六条规则，规则号两端同一套（K1–K6），网页与桌面各实现一遍
                 算法、用同一份夹具对拍，别指望 JS 和 Python 共用一份代码。

   谁引入：网页 index.html（排在 dayfacts.js 之后、app.js 之前）；
          桌面导出报告时不进报告，桌面侧用 Python 的同名实现 core/audit.py。
*/
(function (global) {
  'use strict';

  var NOTE_KINDS = ['补记', '补做', '请假', '生病', '外出', '加班', '出差', '太累', '忘了', '断了', '其他'];

  var _rev = 0;          // 写库版本号
  var _why = '';         // 最近一次写库的原因（只用于体检面板显示）
  var _frame = null;     // { atRev, touched: {} }
  var _issues = [];      // 体检结果
  var _debug = true;     // 读源核对（F1）常开；理由见文件头第 3 条

  function rev() { return _rev; }
  function why() { return _why; }
  function issues() { return _issues.slice(); }
  function clear() { _issues = []; }
  function debug(on) { _debug = !!on; return _debug; }
  function isDebug() { return _debug; }

  /* 写库后调一次。saveData() 里挂，写点不需要各写一遍。 */
  function bump(reason) {
    _rev++;
    _why = String(reason || '');
    return _rev;
  }

  /* ---------- 帧守卫 ---------- */
  function beginFrame(tag) {
    _frame = { atRev: _rev, touched: {}, tag: String(tag || '') };
    return _frame;
  }
  /* 视图取数后调一次，记「这个视图走过统一取数」 */
  function touch(name) {
    if (!_frame) return;
    _frame.touched[String(name || '')] = true;
  }
  /* 返回 { stale: bool, missing: [视图名] }；stale=true 表示要再刷一次 */
  function endFrame(required) {
    var f = _frame;
    _frame = null;
    if (!f) return { stale: false, missing: [] };
    var missing = [];
    if (_debug && Array.isArray(required)) {
      for (var i = 0; i < required.length; i++) {
        if (!f.touched[required[i]]) missing.push(required[i]);
      }
      if (missing.length) {
        _issues.push({
          code: 'F1', level: 'warn', day: '',
          msg: '这些视图本帧没走 NvDayFacts，可能在自己算：' + missing.join(' / ')
        });
      }
    }
    return { stale: _rev !== f.atRev, missing: missing };
  }

  /* ---------- 体检 K1–K6 ----------
     入参是生活数据本体（网页 data / 桌面 data 字典），不改它，只读。
     每条都写成「只在能被证明时才报」，宁可少报也不误报。 */
  function pad2(n) { return n < 10 ? '0' + n : String(n); }
  function todayStr() {
    var d = new Date();
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }
  function isDay(s) { return typeof s === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(s); }

  function audit(life, today) {
    life = life || {};
    today = today || todayStr();
    var out = [];
    var habits = Array.isArray(life.checkins) ? life.checkins : [];
    var log = (life.checkinLog && typeof life.checkinLog === 'object') ? life.checkinLog : {};
    var note = (life.checkinNote && typeof life.checkinNote === 'object') ? life.checkinNote : {};
    var ids = {};
    var i;
    for (i = 0; i < habits.length; i++) { if (habits[i] && habits[i].id) ids[habits[i].id] = habits[i]; }

    /* K1 今天：桶里的 count 与今天的日志必须对得上（两个 direction 都查） */
    var lgToday = log[today] && typeof log[today] === 'object' ? log[today] : null;
    for (i = 0; i < habits.length; i++) {
      var h = habits[i];
      if (!h || !h.id) continue;
      var cnt = Number(h.count) || 0;
      var lgv = lgToday && typeof lgToday[h.id] === 'number' ? Number(lgToday[h.id]) : null;
      if (h.countDate === today && lgv !== null && lgv !== cnt) {
        out.push({ code: 'K1', level: 'warn', day: today,
          msg: '「' + (h.name || h.id) + '」今天桶里 ' + cnt + ' 次，今天日志 ' + lgv + ' 次，两处不一致' });
      }
      /* K1b 桶里有数，但今天的日志里没有这条（今天这一格不该缺） */
      if (h.countDate === today && cnt > 0 && lgv === null) {
        out.push({ code: 'K1', level: 'info', day: today,
          msg: '「' + (h.name || h.id) + '」今天桶里 ' + cnt + ' 次，但今天日志里没有这条' });
      }
    }

    /* K2 日志里出现未来日期（结构上不该有） */
    Object.keys(log).forEach(function (day) {
      if (!isDay(day)) {
        out.push({ code: 'K2', level: 'error', day: day, msg: '日志里的日期格式不对：' + day });
      } else if (day > today) {
        out.push({ code: 'K2', level: 'error', day: day, msg: '日志里出现了未来日期：' + day });
      }
    });

    /* K3 标了情况，但那天打卡日志是空的（且不是今天） */
    Object.keys(note).forEach(function (day) {
      var kind = note[day] && note[day].kind;
      if (!kind) return;
      if (day === today) return;
      var node = log[day];
      var any = false;
      if (node && typeof node === 'object') {
        Object.keys(node).forEach(function (id) { if (Number(node[id]) > 0) any = true; });
      }
      if (!any) {
        out.push({ code: 'K3', level: 'warn', day: day,
          msg: day + ' 标了「' + kind + '」，但那天没有任何打卡记录' });
      }
    });

    /* K4 情况词不在词表里 */
    Object.keys(note).forEach(function (day) {
      var kind = note[day] && note[day].kind;
      if (!kind) return;
      if (NOTE_KINDS.indexOf(String(kind)) === -1) {
        out.push({ code: 'K4', level: 'warn', day: day, msg: day + ' 的情况词不在词表：' + kind });
      }
    });

    /* K5 连击天数与日志推出来的不一致——只在「今天真打过」时核验，
       跨天口径各家保留余地，不在这里判对错 */
    for (i = 0; i < habits.length; i++) {
      var h2 = habits[i];
      if (!h2 || !h2.id) continue;
      if (h2.countDate !== today) continue;
      var claimed = Number(h2.streak) || 0;
      if (claimed <= 0) continue;
      var run = 0;
      var d = new Date(today + 'T00:00:00');
      if (Number(h2.count) > 0) run = 1;
      var guard = 0;
      while (guard++ < 400) {
        d.setDate(d.getDate() - 1);
        var ds = d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
        var n = log[ds] && typeof log[ds][h2.id] === 'number' ? Number(log[ds][h2.id]) : 0;
        if (n <= 0) break;
        run++;
      }
      if (Math.abs(run - claimed) >= 2) {
        out.push({ code: 'K5', level: 'info', day: today,
          msg: '「' + (h2.name || h2.id) + '」写着连续 ' + claimed + ' 天，日志推出来 ' + run + ' 天' });
      }
    }

    /* K6 日志里有已删除习惯的孤儿 id */
    Object.keys(log).forEach(function (day) {
      var node = log[day];
      if (!node || typeof node !== 'object') return;
      Object.keys(node).forEach(function (id) {
        if (!ids[id] && Number(node[id]) > 0) {
          out.push({ code: 'K6', level: 'warn', day: day,
            msg: day + ' 的日志里有不存在的习惯 id：' + id });
        }
      });
    });

    _issues = out;
    return out.slice();
  }

  var api = {
    rev: rev, why: why, bump: bump,
    beginFrame: beginFrame, touch: touch, endFrame: endFrame,
    audit: audit, issues: issues, clear: clear,
    debug: debug, isDebug: isDebug,
    NOTE_KINDS: NOTE_KINDS, today: todayStr
  };
  global.NvAudit = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
