/* dayfacts.js —— 「某一天到底发生了什么」的唯一取数入口（2026.12.18）

   两端共用这一份逻辑：
     · 网页：index.html 用 <script> 引入，必须排在 app.js / report.js 之前；
     · 桌面：导出报告时由 core/report_html.py 内联进 <script>；
     · 桌面界面本身用 Python 侧的 core/storage.py::day_facts，两处语义必须一致
       （改任何一边都要同步改另一边，验收靠两端跑同一组用例比对）。

   为什么要单独一个文件：
     同一个问题（某天某习惯打卡几次）原来在网页端被读了四种写法——
     countDate 快照、checkinLog、两者混合、只读 countDate。
     countDate 每次跨天都会被 normalizeCheckins() 改写成今天，
     所以「只读 countDate」的两处（心情日历打卡点、心情详情弹窗）在历史日期上
     永远是 0，记录看着就丢了。这里把它统一成一条口径，别处不要再写第五种。

   口径（唯一）：
     今天：只有 countDate 也等于今天才认 count，否则按 0
           （跨天还没清零时不拿昨天的数字冒充今天）
     历史：只认 checkinLog[day][id]，绝不读 countDate
           （历史日期的 countDate 在结构上不可能保留下来）
   纯函数：不读全局 data，调用方把 life 对象传进来。
*/
(function (global) {
  'use strict';

  function pad2(n) { return n < 10 ? '0' + n : String(n); }

  function todayStr() {
    var d = new Date();
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }

  /* 某习惯在某天的次数。life 需要 checkinLog；habit 需要 id / count / countDate。 */
  function countOn(life, habit, day, today) {
    if (!habit) return 0;
    day = day || '';
    today = today || todayStr();
    if (day === today) {
      if (habit.countDate === day) {
        var c = Number(habit.count);
        return c > 0 ? c : 0;
      }
      // 跨天还没清零时：今天日志里若已有记录，以日志为准，不让记录消失；
      // 日志也没有就是真的没记过，返回 0（不拿昨天的数字冒充今天）。
      var lg = life && life.checkinLog && life.checkinLog[day];
      if (lg && typeof lg[habit.id] === 'number') {
        var v = Number(lg[habit.id]);
        return v > 0 ? v : 0;
      }
      return 0;
    }
    var log = life && life.checkinLog && life.checkinLog[day];
    if (log && typeof log[habit.id] === 'number') {
      var n = Number(log[habit.id]);
      return n > 0 ? n : 0;
    }
    return 0;
  }

  /* 那天有没有记心情：词、表情、备注任一有值才算（与 report.js 里的判定一致） */
  function moodOf(life, day) {
    var m = life && life.mood && life.mood[day];
    if (!m || typeof m !== 'object') return null;
    if (!m.word && !m.emoji && !String(m.note || '').trim()) return null;
    return m;
  }

  /* 那天标的情况（补记/请假/…），只做标注，不参与达标判定 */
  function noteOf(life, day) {
    var m = life && life.checkinNote && life.checkinNote[day];
    return (m && typeof m.kind === 'string' && m.kind) ? m.kind : null;
  }

  /* 一天的事实快照。
     state: none（没点）/ soft（点过但没到目标）/ ok（达标）—— 三态就是这一处算出来的 */
  function of(life, day, today) {
    life = life || {};
    today = today || todayStr();
    day = day || today;
    var habits = Array.isArray(life.checkins) ? life.checkins : [];
    var items = [];
    for (var i = 0; i < habits.length; i++) {
      var h = habits[i];
      if (!h) continue;
      var tgt = Number(h.target);
      if (!(tgt > 0)) tgt = 1;
      var cnt = countOn(life, h, day, today);
      var state = cnt <= 0 ? 'none' : (cnt >= tgt ? 'ok' : 'soft');
      items.push({
        id: h.id, name: h.name, emoji: h.emoji,
        target: tgt, count: cnt,
        hit: state === 'ok', touched: cnt > 0, state: state,
        category: h.category, planDays: h.planDays
      });
    }
    var all = Array.isArray(life.todos) ? life.todos : [];
    var todos = [];
    for (var j = 0; j < all.length; j++) {
      if (all[j] && all[j].date === day) todos.push(all[j]);
    }
    var done = 0;
    for (var k = 0; k < todos.length; k++) { if (todos[k].done) done++; }
    var checked = 0, hit = 0;
    for (var q = 0; q < items.length; q++) {
      if (items[q].count > 0) checked++;
      if (items[q].hit) hit++;
    }
    return {
      day: day,
      isToday: day === today,
      checkins: items,
      checkedCount: checked,      // 那天点过的习惯数（日历圆点 / 详情标题用它）
      hitCount: hit,              // 那天达标的习惯数（坚持历程判定用它）
      todos: todos,
      todoTotal: todos.length,
      todoDone: done,
      mood: moodOf(life, day),
      note: noteOf(life, day)
    };
  }

  var api = { of: of, countOn: countOn, moodOf: moodOf, noteOf: noteOf, today: todayStr };
  global.NvDayFacts = api;
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
