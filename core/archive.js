/* ============================================================
   冉星档案 · 统一数据层（v1）
   ------------------------------------------------------------
   作用：
     1) 四个板块（玩家信息 / 核心数据 / 近期战绩 / 特色亮点）的数据
        原先只在页面闪一下，关掉就没了。现在按游戏分板块各存一份「最新状态」。
     2) 只保留最新一份，不存历史快照 —— 避免用户数据膨胀。
        同一次数据重复抓取时只更新采集时间，不重写内容。
     3) 导出为自包含 HTML：任何设备双击浏览器即可看到分类好的表格，
        不再是裸 JSON；同时保留 JSON 用于换设备导入。

   边界（刻意不做的事）：
     · 不存储、不读取任何 Token / 凭证。舞萌水鱼凭证仍在 novarise_df_token，
       舞立方在 novarise_dc_token / novarise_dc_userid，本模块一概不碰。
     · 坚持历程主数据仍在 Novarise_data，这里只做只读汇总，不写回。

   存储键：novarise_archive_v1
   容量：每游戏约 1–2 KB，四个板块合计通常 < 8 KB
   ============================================================ */
(function (global) {
  'use strict';

  var KEY = 'novarise_archive_v1';
  var SCHEMA = 'novarise.archive';
  var VERSION = '1.0';

  var PANEL_LABELS = {
    maimai: '舞萌 DX',
    dancecube: '舞立方',
    lol: '英雄联盟',
    lolm: '英雄联盟手游'
  };

  /* ------------------------------------------------------------
     心理学模型 ↔ 图 对照表（2026.12.02 新增，R16）
     ------------------------------------------------------------
     一份数据三处用：
       · 档案报告右上角的「!」
       · 心情记录卡片右上角的「!」
       · 桌面端 core/models.py 里的同内容 ROWS
     改这张表要同步桌面，否则两端浮层会出现对不上的行。
     内容来源：archive.html 右上角那张表（用户 2026-11-30 定的口径）。
     ------------------------------------------------------------ */
  var MODEL_TITLE = '模型 ↔ 图 的对应关系（点击模型名 → 百度百科）';
  var MODEL_NOTE = '除开类型占比，其余模块均使用了合适的心理学模型，右上角有对应标注';
  var MODEL_ROWS = [
    { name: '峰终定律', where: '心情·月', what: '整体印象由最强那一刻和结尾决定', chart: '日历热力图' },
    { name: '效价-唤醒', where: '心情·周', what: '情绪两维：好不好 × 有没有劲', chart: '折线只够画效价，二维要加“精力”' },
    { name: '进度原则', where: '待办·逐条', what: '看得见的小进展比总数更能推动人', chart: '每条一行，实心=已完成' },
    { name: '目标梯度效应', where: '待办/rating', what: '越接近目标投入越猛', chart: '进度条与距下一档差多少' },
    { name: '损失厌恶', where: '习惯打卡', what: '断一天的痛大于连一天的快', chart: '连续格子，断一天留空洞' },
    { name: '刻意练习', where: '单曲成长', what: '在能力边缘练 + 即时反馈', chart: '单曲折线 + 难度带' },
    { name: '心流', where: '难度选择', what: '难度略高于当前最投入', chart: '定数×达成率散点' },
    { name: '自我决定理论', where: '习惯标签', what: '自主 / 胜任 / 归属', chart: '文字标签，不画图' }
  ];

  function baike(word) {
    return 'https://baike.baidu.com/search/word?word=' + encodeURIComponent(word);
  }

  /* 浮层本体：样式在报告 CSS 与 core/style.css 里各有一份（都叫 .pop） */
  function modelPopHTML() {
    var rows = MODEL_ROWS.map(function (r) {
      return '<tr><td><a href="' + baike(r.name) + '" target="_blank" rel="noopener">' +
        esc(r.name) + '</a></td><td>' + esc(r.where) + '</td><td>' + esc(r.what) +
        '</td><td>' + esc(r.chart) + '</td></tr>';
    }).join('');
    return '<div class="pop"><h4>' + esc(MODEL_TITLE) + '</h4><table>' +
      '<tr><th>模型</th><th>用在哪</th><th>它解决什么</th><th>对应的图</th></tr>' +
      rows + '</table><p class="note">' + esc(MODEL_NOTE) + '</p></div>';
  }

  /* 「!」按钮 + 浮层；放进卡片标题或报告页头 */
  function helpHTML() {
    return '<div class="help"><button class="q" type="button" aria-label="模型说明">!</button>' +
      modelPopHTML() + '</div>';
  }

  /* 悬停 0.5s 出、移出即收、点空白收起；data 标记防重复绑定（心情卡会重渲染） */
  function bindHelp(root) {
    var scope = root || document;
    var helps = scope.querySelectorAll('.help');
    for (var i = 0; i < helps.length; i++) {
      (function (help) {
        if (help.dataset.nvHelp === '1') return;
        help.dataset.nvHelp = '1';
        var tmr = null;
        help.addEventListener('mouseenter', function () {
          if (tmr) { clearTimeout(tmr); }
          tmr = setTimeout(function () { help.classList.add('show'); }, 500);
        });
        help.addEventListener('mouseleave', function () {
          if (tmr) { clearTimeout(tmr); tmr = null; }
          help.classList.remove('show');
        });
        var q = help.querySelector('.q');
        if (q) q.addEventListener('click', function (e) {
          e.stopPropagation();
          if (tmr) { clearTimeout(tmr); tmr = null; }
          help.classList.toggle('show');
        });
        /* 浮层挂在卡片标题里，点里面的百科链接不能顺带把整张卡折叠掉 */
        var pop = help.querySelector('.pop');
        if (pop) pop.addEventListener('click', function (e) { e.stopPropagation(); });
        document.addEventListener('click', function (e) {
          if (!help.contains(e.target)) help.classList.remove('show');
        });
      })(helps[i]);
    }
  }

  /* 报告是自包含静态页，交互只能内联脚本；与桌面 core/models.py 的 HELP_SCRIPT 同逻辑 */
  var HELP_SCRIPT = "(function(){var h=document.querySelectorAll('.help');" +
    "for(var i=0;i<h.length;i++){(function(x){var t=null;" +
    "x.addEventListener('mouseenter',function(){if(t){clearTimeout(t);}" +
    "t=setTimeout(function(){x.classList.add('show');},500);});" +
    "x.addEventListener('mouseleave',function(){if(t){clearTimeout(t);t=null;}" +
    "x.classList.remove('show');});" +
    "var q=x.querySelector('.q');if(q){q.addEventListener('click',function(e){" +
    "e.stopPropagation();if(t){clearTimeout(t);t=null;}x.classList.toggle('show');});}" +
    "document.addEventListener('click',function(e){if(!x.contains(e.target)){x.classList.remove('show');}});" +
    "})(h[i]);}})();";

  /* ------------------------------------------------------------
     基线：用户当前账号四张卡的真实内容
     来源 = 用户提供的网页截图（2026-11-30），非实时接口返回，
     source 标为 screenshot，绝不冒充 live 数据。
     ------------------------------------------------------------ */
  var SEED = {
    ts: Date.parse('2026-11-30T09:00:00+08:00'),
    source: 'screenshot-2026-11-30',
    panel: {
      label: '舞萌 DX',
      player: {
        name: 'Si00008',
        sub: 'B50 平均 ra 247.1',
        level: '段位 未定',
        rank: 'rating 8752',
        avatar: ''
      },
      stats: [
        { label: '成绩记录', value: '366' },
        { label: 'B50 平均 ra', value: '247.1' }
      ],
      matches: [
        { main: 'ENERGY SYNERGY MATRIX · Expert', sub: '99.3% · SS' },
        { main: 'Cthugha · Expert', sub: '99.7% · SS' },
        { main: 'ガラテアの螺旋 · Expert', sub: '97.5% · A' },
        { main: 'Let you DIVE! · Expert', sub: '100.7% · SSS+' },
        { main: 'FREEDOM DIVE (tpz Overcute Remix) · Expert', sub: '98.6% · S' }
      ],
      highlights: [
        { text: '最高单曲 ra 268', color: 'blue' },
        { text: 'SSS 及以上 37 首', color: 'green' },
        { text: 'AP 0 首', color: 'amber' }
      ],
      tip: '数据来源于水鱼查分器实时获取'
    }
  };

  /* ---------------- 基础工具 ---------------- */
  function now() { return Date.now(); }
  function pad(n) { return n < 10 ? '0' + n : '' + n; }

  function dateOf(ts) {
    var d = new Date(ts || now());
    return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate());
  }

  function dateTimeOf(ts) {
    var d = new Date(ts || now());
    return dateOf(ts) + ' ' + pad(d.getHours()) + ':' + pad(d.getMinutes());
  }

  // 轻量哈希：只用于判断“这次抓到的和上次是否一样”
  function hashOf(str) {
    var h = 5381, i = str.length;
    while (i) { h = (h * 33) ^ str.charCodeAt(i -= 1); }
    return (h >>> 0).toString(36);
  }

  function esc(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  /* ---------------- 读写 ---------------- */

  function blank() {
    return {
      schema: SCHEMA,
      version: VERSION,
      createdAt: now(),
      updatedAt: now(),
      owner: { nickname: '' },
      panels: {}
    };
  }

  function load() {
    var obj = null;
    try {
      var raw = localStorage.getItem(KEY);
      if (raw) obj = JSON.parse(raw);
    } catch (e) {
      console.warn('[archive] 读取失败，按空档案处理', e);
    }
    if (!obj || obj.schema !== SCHEMA) obj = blank();
    if (!obj.panels || typeof obj.panels !== 'object') obj.panels = {};
    return obj;
  }

  function save(obj) {
    obj.updatedAt = now();
    try {
      localStorage.setItem(KEY, JSON.stringify(obj));
      return true;
    } catch (e) {
      console.warn('[archive] 写入失败（存储已满）', e);
      return false;
    }
  }

  function ensurePanel(obj, gameId) {
    if (!obj.panels[gameId]) {
      obj.panels[gameId] = {
        gameId: gameId,
        label: PANEL_LABELS[gameId] || gameId,
        firstAt: 0,
        updatedAt: 0,
        source: '',
        hash: '',
        panel: null
      };
    }
    return obj.panels[gameId];
  }

  /* ---------------- 归一化 ---------------- */

  // 把接口返回（或种子）的 4 块结构收敛成固定形状，缺字段补空
  function normalizePanel(panel, label) {
    panel = panel || {};
    var player = panel.player || {};
    return {
      label: panel.label || label || '',
      player: {
        name: String(player.name || ''),
        sub: String(player.sub || ''),
        level: String(player.level || ''),
        rank: String(player.rank || ''),
        avatar: String(player.avatar || '')
      },
      stats: (Array.isArray(panel.stats) ? panel.stats : []).map(function (s) {
        return { label: String(s && s.label || ''), value: String(s && s.value != null ? s.value : '') };
      }),
      matches: (Array.isArray(panel.matches) ? panel.matches : []).map(function (m) {
        return { main: String(m && m.main || ''), sub: String(m && m.sub || '') };
      }),
      highlights: (Array.isArray(panel.highlights) ? panel.highlights : []).map(function (h) {
        return { text: String(h && h.text || ''), color: String(h && h.color || 'blue') };
      }),
      tip: String(panel.tip || '')
    };
  }

  // 指纹：不含时间戳，只含内容。内容一样 = 没打新的一把
  function fingerprintOf(p) {
    return hashOf(JSON.stringify({
      player: p.player,
      stats: p.stats,
      matches: p.matches,
      highlights: p.highlights
    }));
  }

  /* ---------------- 对外：记录（只留最新一份） ---------------- */

  /**
   * 写入该游戏板块的最新状态（覆盖旧值，不留历史）
   * @param {string} gameId
   * @param {object} panel 四块结构 {player,stats,matches,highlights,tip,label}
   * @param {object} opt   {source:'live'|'manual'|'screenshot', ts:number, force:boolean}
   * @returns {{added:boolean, reason:string}}
   */
  function record(gameId, panel, opt) {
    opt = opt || {};
    var obj = load();
    var node = ensurePanel(obj, gameId);
    var norm = normalizePanel(panel, node.label);
    var fp = fingerprintOf(norm);
    var ts = opt.ts || now();

    // 内容没变：只更新采集时间，不重写正文
    if (node.hash === fp && node.panel && !opt.force) {
      node.updatedAt = ts;
      save(obj);
      return { added: false, reason: 'unchanged' };
    }

    if (!node.firstAt) node.firstAt = ts;
    node.hash = fp;
    node.panel = norm;
    node.source = opt.source || 'live';
    node.updatedAt = ts;

    var name = norm.player.name;
    if (name && !obj.owner.nickname) obj.owner.nickname = name;

    obj.lifeSummary = readLifeSummary();
    save(obj);
    return { added: true, reason: 'updated' };
  }

  function readLifeSummary() {
    try {
      var raw = localStorage.getItem('Novarise_data');
      if (!raw) return null;
      var d = JSON.parse(raw);
      // 2026.12.02 修正（R06）：原来读 d.habits / d.moodLog，而 life 模块实际写的是
      // d.checkins / d.mood，导致档案里的规模汇总长期是 0。三个旧名都留着兜底。
      var habits = Array.isArray(d.checkins) ? d.checkins : (Array.isArray(d.habits) ? d.habits : []);
      var todos = Array.isArray(d.todos) ? d.todos : [];
      var moods = (d.mood && typeof d.mood === 'object') ? d.mood
                : ((d.moodLog && typeof d.moodLog === 'object') ? d.moodLog
                : ((d.moods && typeof d.moods === 'object') ? d.moods : {}));
      var notes = (d.notes && typeof d.notes === 'object') ? d.notes : {};
      var moodDays = Object.keys(moods).filter(function (k) {
        var v = moods[k];
        return v && typeof v === 'object';
      }).length;
      var noteDays = Object.keys(notes).filter(function (k) {
        return String(notes[k] || '').trim();
      }).length;
      return {
        todos: todos.length,
        todosDone: todos.filter(function (t) { return t && t.done; }).length,
        habits: habits.length,
        moodDays: moodDays,
        noteDays: noteDays,
        version: d.version || ''
      };
    } catch (e) { return null; }
  }

  /**
   * 2026.12.02 新增（R06）：报告要能直接看到明细，不能只有一行规模数字。
   * 与桌面端 core\report_html.py 的取数口径逐条对齐：待办按日期倒序最多 300、
   * 心情最近 60 天、便签最近 30 天。
   */
  function readLifeDetail() {
    try {
      var raw = localStorage.getItem('Novarise_data');
      if (!raw) return null;
      var d = JSON.parse(raw);

      var todos = (Array.isArray(d.todos) ? d.todos : []).map(function (t) {
        return {
          text: (t && t.text) || '',
          date: (t && t.date) || '',
          type: (t && (t.type || t.cat)) || '',
          done: !!(t && t.done)
        };
      }).sort(function (a, b) {
        return a.date < b.date ? 1 : (a.date > b.date ? -1 : 0);
      }).slice(0, 300);

      var checkins = (Array.isArray(d.checkins) ? d.checkins : []).map(function (c) {
        return {
          name: (c && c.name) || '',
          emoji: (c && c.emoji) || '',
          target: (c && c.target) || 1,
          count: (c && c.count) || 0,
          streak: (c && c.streak) || 0,
          category: (c && c.category) || '',
          planDays: (c && c.planDays) || 0
        };
      });

      var moods = (d.mood && typeof d.mood === 'object') ? d.mood : {};
      var moodList = Object.keys(moods).filter(function (k) {
        var v = moods[k];
        if (!v || typeof v !== 'object') return false;
        return !!(v.word || v.emoji || String(v.note || '').trim());
      }).sort().reverse().slice(0, 60).map(function (k) {
        var v = moods[k];
        return {
          date: k,
          // 2026.12.02 改（R17）：带上 emoji，报告里的心情一行也能一眼看出状态
          emoji: v.emoji || '',
          word: v.word || v.emoji || '',
          note: String(v.note || '').slice(0, 60)
        };
      });

      var notes = (d.notes && typeof d.notes === 'object') ? d.notes : {};
      var noteList = Object.keys(notes).filter(function (k) {
        return String(notes[k] || '').trim();
      }).sort().reverse().slice(0, 30).map(function (k) {
        return { date: k, text: String(notes[k]).slice(0, 80) };
      });

      return { todos: todos, checkins: checkins, moods: moodList, notes: noteList };
    } catch (e) { return null; }
  }

  /* ---------------- 对外：读取 ---------------- */

  function panel(gameId) {
    var obj = load();
    var node = obj.panels[gameId];
    return node && node.panel ? node.panel : null;
  }

  function meta(gameId) {
    var obj = load();
    var node = obj.panels[gameId];
    if (!node) return null;
    return { firstAt: node.firstAt, updatedAt: node.updatedAt, source: node.source, label: node.label };
  }

  function start() {
    var obj = load();
    if (!obj.panels.maimai || !obj.panels.maimai.panel) {
      var node = ensurePanel(obj, 'maimai');
      var norm = normalizePanel(SEED.panel, '舞萌 DX');
      node.panel = norm;
      node.hash = fingerprintOf(norm);
      node.source = SEED.source;
      node.firstAt = SEED.ts;
      node.updatedAt = SEED.ts;
      obj.owner.nickname = obj.owner.nickname || 'Si00008';
    }
    obj.lifeSummary = readLifeSummary();
    save(obj);
  }

  /* ---------------- 导出 ---------------- */

  function download(filename, text, mime) {
    var blob = new Blob([text], { type: mime || 'application/octet-stream' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1500);
  }

  function exportJSON() {
    var obj = load();
    obj.lifeSummary = readLifeSummary();
    obj.exportedAt = now();
    var text = JSON.stringify(obj, null, 2);
    download('冉星档案-' + dateOf() + '.json', text, 'application/json');
    return text;
  }

  function sourceLabel(s) {
    if (!s) return '未知';
    if (s === 'live') return '接口实时';
    if (s === 'import') return '导入';
    if (s === 'manual') return '手动录入';
    if (s.indexOf('screenshot') === 0) return '截图录入';
    return s;
  }

  function renderPanelSection(gameId, node) {
    var p = node.panel || normalizePanel({}, node.label);
    var h = '<section class="block">';
    // 2026.12.02 改（R06）：标题带 rating，报告里一眼能分清游戏板块与生活板块
    h += '<h2>' + esc(node.label || PANEL_LABELS[gameId] || gameId) + ' <span class="src">rating</span></h2>';

    /* 玩家信息 */
    h += '<div class="card"><h3>玩家信息</h3><table>';
    [['昵称', p.player.name],
     ['副标题', p.player.sub],
     ['段位 / 等级', p.player.level],
     ['评分', p.player.rank]].forEach(function (r) {
      if (r[1]) h += '<tr><th>' + esc(r[0]) + '</th><td>' + esc(r[1]) + '</td></tr>';
    });
    h += '<tr><th>采集时间</th><td>' + esc(dateTimeOf(node.updatedAt)) +
         ' <span class="src">' + esc(sourceLabel(node.source)) + '</span></td></tr>';
    h += '</table></div>';

    /* 核心数据 */
    h += '<div class="card"><h3>核心数据</h3>';
    if (p.stats.length) {
      h += '<table>';
      p.stats.forEach(function (s) {
        h += '<tr><th>' + esc(s.label) + '</th><td class="num">' + esc(s.value) + '</td></tr>';
      });
      h += '</table>';
    } else { h += '<p class="muted">暂无</p>'; }
    h += '</div>';

    /* 近期战绩 */
    h += '<div class="card"><h3>近期战绩</h3>';
    if (p.matches.length) {
      h += '<table>';
      p.matches.forEach(function (m) {
        h += '<tr><td>' + esc(m.main) + '</td><td class="num">' + esc(m.sub) + '</td></tr>';
      });
      h += '</table>';
    } else { h += '<p class="muted">暂无</p>'; }
    h += '</div>';

    /* 特色亮点 */
    h += '<div class="card"><h3>特色亮点</h3>';
    if (p.highlights.length) {
      h += '<div class="tags">' + p.highlights.map(function (t) {
        return '<span class="tag ' + esc(t.color) + '">' + esc(t.text) + '</span>';
      }).join('') + '</div>';
    } else { h += '<p class="muted">暂无</p>'; }
    if (p.tip) h += '<p class="muted">' + esc(p.tip) + '</p>';
    h += '</div>';

    h += '</section>';
    return h;
  }

  function buildHTML(obj) {
    var gameIds = Object.keys(obj.panels || {}).filter(function (g) {
      return obj.panels[g] && obj.panels[g].panel;
    });
    var life = obj.lifeSummary;

    var css = [
      ':root{color-scheme:light}',
      'body{margin:0;padding:28px 18px 60px;background:#f6f7fb;color:#222;',
      'font:14px/1.7 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}',
      '.wrap{max-width:940px;margin:0 auto}',
      'h1{font-size:22px;margin:0 0 6px}',
      '.meta{color:#666;font-size:12.5px;margin-bottom:22px}',
      'section.block{margin:0 0 30px}',
      'h2{font-size:17px;margin:0 0 12px;padding-left:10px;border-left:4px solid #66CCFF}',
      '.card{background:#fff;border:1px solid #e6e9f0;border-radius:12px;padding:14px 16px;margin-bottom:10px}',
      'h3{font-size:13.5px;margin:0 0 8px;color:#444}',
      'table{width:100%;border-collapse:collapse;font-size:13px}',
      'th,td{text-align:left;padding:6px 4px;border-bottom:1px solid #f0f2f7;vertical-align:top}',
      'th{width:118px;color:#666;font-weight:500;white-space:nowrap}',
      '.num{font-variant-numeric:tabular-nums}',
      '.src{color:#999;font-size:11.5px}',
      '.tags{display:flex;flex-wrap:wrap;gap:6px}',
      '.tag{font-size:12px;padding:3px 10px;border-radius:10px;background:rgba(108,180,238,.16);color:#3d7ea6}',
      '.tag.green{background:rgba(107,203,119,.16);color:#3f7d49}',
      '.tag.amber{background:rgba(255,179,71,.18);color:#9a6b1f}',
      '.muted{color:#999;font-size:12.5px;margin:4px 0 0}',
      '.done{color:#9CA3AF;text-decoration:line-through}',
      '.note{background:#fff;border:1px dashed #ccd3e0;border-radius:12px;padding:14px 16px;font-size:12.5px;color:#666}',
      /* 2026.12.02 新增（R16）：右上角「!」+ 模型↔图 对照浮层，与桌面 report_html.py 逐条一致 */
      '.hd{position:relative;margin:0 0 6px}',
      '.help{position:absolute;right:0;top:0}',
      '.q{width:26px;height:26px;border-radius:50%;border:1px solid #dbe3ef;background:#fff;',
      'color:#2f6f95;font:700 14px/1 inherit;cursor:pointer;padding:0}',
      '.help::after{content:"";position:absolute;right:0;top:26px;width:26px;height:12px}',
      '.pop{position:absolute;right:0;top:32px;width:600px;max-width:calc(100vw - 40px);',
      'background:#fff;border:1px solid #e2e8f1;border-radius:12px;',
      'box-shadow:0 12px 30px rgba(30,50,90,.16);padding:12px 14px;',
      'opacity:0;visibility:hidden;transition:opacity .14s ease,visibility .14s;z-index:9}',
      '.help:hover .pop,.help:focus-within .pop,.help.show .pop{opacity:1;visibility:visible}',
      '.pop h4{margin:0 0 8px;font-size:13px;color:#2f6f95}',
      '.pop table{width:100%;border-collapse:collapse;font-size:11.5px}',
      '.pop th,.pop td{text-align:left;padding:5px 6px;border-bottom:1px solid #f1f3f8;',
      'vertical-align:top;width:auto}',
      '.pop th{color:#8892a4;font-weight:500}',
      '.pop td:first-child,.pop td:nth-child(2){white-space:nowrap}',
      '.pop a{color:#2f6f95;text-decoration:none;border-bottom:1px dashed #b9d6ea}',
      '.pop a:hover{color:#66CCFF;border-bottom-color:#66CCFF}',
      '.pop .note{color:#9aa3b4;font-size:11px;margin:8px 0 0;background:none;border:none;padding:0}'
    ].join('');

    var h = '<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">';
    h += '<meta name="viewport" content="width=device-width,initial-scale=1">';
    h += '<title>冉星档案 · ' + esc(obj.owner && obj.owner.nickname || '') + '</title>';
    h += '<style>' + css + '</style></head><body><div class="wrap">';
    h += '<div class="hd"><h1>冉星档案</h1>' + helpHTML() + '</div>';
    h += '<div class="meta">昵称：' + esc(obj.owner && obj.owner.nickname || '未设置') +
         ' ｜ 板块：' + gameIds.length + ' 个 ｜ 导出时间：' + esc(dateTimeOf()) + '</div>';

    /* 概览：与桌面端 report_html.py 同一顺序——概览 → 游戏 rating → 生活明细 */
    if (life) {
      h += '<section class="block"><h2>概览</h2>';
      h += '<div class="card"><h3>当前规模</h3><table>';
      h += '<tr><th>待办</th><td>' + esc(life.todos) + ' 条（已完成 ' + esc(life.todosDone) + '）</td></tr>';
      h += '<tr><th>习惯</th><td>' + esc(life.habits) + ' 个</td></tr>';
      h += '<tr><th>心情记录</th><td>' + esc(life.moodDays) + ' 天</td></tr>';
      h += '<tr><th>便签</th><td>' + esc(life.noteDays || 0) + ' 天</td></tr>';
      h += '</table></div></section>';
    }

    if (!gameIds.length) {
      h += '<div class="note">还没有游戏板块。打开冉星并绑定查分凭证后，rating 会出现在这里。</div>';
    } else {
      gameIds.sort(function (a, b) { return a < b ? -1 : 1; }).forEach(function (g) {
        h += renderPanelSection(g, obj.panels[g]);
      });
    }

    /* 明细：待办 / 习惯打卡 / 心情记录 / 今日便签
       2026.12.02 新增（R06）：原来只有「规模汇总」三行，报告打开看不到内容；
       这里与桌面端 report_html.py 的板块、列、上限逐条对齐，两端导出结构一致 */
    var detail = obj.lifeDetail || readLifeDetail();
    if (detail) {
      h += '<section class="block"><h2>待办 <span class="src">按日期倒序</span></h2>';
      var trTodo = detail.todos.map(function (t) {
        return '<tr><td' + (t.done ? ' class="done"' : '') + '>' + esc(t.text) + '</td>' +
               '<td class="num">' + esc(t.date) + ' · ' + esc(t.type || '—') + '</td></tr>';
      }).join('');
      h += '<div class="card"><h3>明细</h3>' +
           (trTodo ? '<table>' + trTodo + '</table>' : '<p class="muted">还没有待办</p>') + '</div></section>';

      h += '<section class="block"><h2>习惯打卡</h2>';
      var trHabit = detail.checkins.map(function (c) {
        return '<tr><td>' + esc(c.emoji) + ' ' + esc(c.name) + '</td>' +
               '<td class="num">目标 ' + esc(c.target) + ' · 连续 ' + esc(c.streak) + ' 天</td></tr>';
      }).join('');
      h += '<div class="card"><h3>打卡项</h3>' +
           (trHabit ? '<table>' + trHabit + '</table>' : '<p class="muted">还没有习惯</p>') + '</div></section>';

      h += '<section class="block"><h2>心情记录 <span class="src">效价 × 唤醒</span></h2>';
      var trMood = detail.moods.map(function (m) {
        // 2026.12.02 改（R17）：词前带 emoji，与桌面报告、心情页一致
        var w = m.word === '—' || !m.word ? '—' : ((m.emoji ? m.emoji + ' ' : '') + m.word);
        return '<tr><td>' + esc(m.date) + '</td><td>' + esc(w) + '</td>' +
               '<td>' + esc(m.note) + '</td></tr>';
      }).join('');
      h += '<div class="card"><h3>心情</h3>' +
           (trMood ? '<table>' + trMood + '</table>' : '<p class="muted">还没有记录</p>') + '</div></section>';

      h += '<section class="block"><h2>今日便签</h2>';
      var trNote = detail.notes.map(function (n) {
        return '<tr><td>' + esc(n.date) + '</td><td>' + esc(n.text) + '</td></tr>';
      }).join('');
      h += '<div class="card"><h3>便签</h3>' +
           (trNote ? '<table>' + trNote + '</table>' : '<p class="muted">还没有便签</p>') + '</div></section>';
    }

    // 2026.12.02 改（R06）：明细也进报告了，声明要跟着改，且与桌面端 report_html.py 逐字一致
    h += '<div class="note">本报告含概览与明细（待办、习惯打卡、心情记录、便签），'
      + '游戏板块只保留各游戏最新一份；不含查分凭证、Token 或后端地址。</div>';
    h += '</div><script>' + HELP_SCRIPT + '</script></body></html>';
    return h;
  }

  function exportHTML() {
    var obj = load();
    obj.lifeSummary = readLifeSummary();
    // 2026.12.02 新增（R06）：明细一起写进导出的 JSON，报告才自包含
    obj.lifeDetail = readLifeDetail();
    var html = buildHTML(obj);
    download('冉星档案-' + dateOf() + '.html', html, 'text/html;charset=utf-8');
    return html;
  }

  /* ---------------- 导入 / 合并 ---------------- */

  function merge(obj) {
    if (!obj || obj.schema !== SCHEMA) throw new Error('不是冉星档案文件');
    var cur = load();
    var updated = 0;

    Object.keys(obj.panels || {}).forEach(function (g) {
      var src = obj.panels[g];
      if (!src || !src.panel) return;
      var node = ensurePanel(cur, g);
      // 只保留较新的那份，避免把旧设备上的过期数据盖到当前
      if (node.panel && node.updatedAt && src.updatedAt && src.updatedAt <= node.updatedAt) return;
      node.panel = src.panel;
      node.hash = src.hash || fingerprintOf(src.panel);
      node.source = src.source || 'import';
      node.firstAt = src.firstAt || node.firstAt || src.updatedAt || now();
      node.updatedAt = src.updatedAt || now();
      updated++;
    });

    if (!cur.owner.nickname && obj.owner && obj.owner.nickname) cur.owner.nickname = obj.owner.nickname;
    save(cur);
    return updated;
  }

  function importText(text) {
    return merge(JSON.parse(text));
  }

  /* ---------------- 对外接口 ---------------- */

  var API = {
    KEY: KEY,
    load: load,
    start: start,
    record: record,
    panel: panel,
    meta: meta,
    readLifeSummary: readLifeSummary,
    readLifeDetail: readLifeDetail,
    exportJSON: exportJSON,
    exportHTML: exportHTML,
    buildHTML: buildHTML,
    MODEL_ROWS: MODEL_ROWS,
    modelPopHTML: modelPopHTML,
    helpHTML: helpHTML,
    bindHelp: bindHelp,
    merge: merge,
    importText: importText
  };
  global.NvArchive = API;

  /* ---------------- UI 绑定 ---------------- */

  function toast(msg) {
    if (typeof global.showToast === 'function') { global.showToast(msg); return; }
    try { console.log('[archive]', msg); } catch (e) {}
  }

  document.addEventListener('DOMContentLoaded', function () {
    try { start(); } catch (e) { console.warn('[archive] 初始化失败', e); }

    var htmlBtn = document.getElementById('archiveHtmlBtn');
    if (htmlBtn) htmlBtn.addEventListener('click', function () {
      try { exportHTML(); toast('已导出档案 HTML，可直接用浏览器打开'); }
      catch (e) { console.warn(e); toast('导出失败'); }
    });

    var jsonBtn = document.getElementById('archiveJsonBtn');
    if (jsonBtn) jsonBtn.addEventListener('click', function () {
      try { exportJSON(); toast('已导出档案 JSON'); }
      catch (e) { console.warn(e); toast('导出失败'); }
    });

    var impFile = document.getElementById('archiveImportFile');
    // 【2026.12.04 改】按钮已改成 <label for="archiveImportFile">，不再用 JS 触发 .click()：
    // 微信内置浏览器会拦对隐藏 input 的 .click()，点了没反应。
    if (impFile) {
      impFile.addEventListener('change', function (e) {
        var f = e.target.files && e.target.files[0];
        if (!f) return;
        var r = new FileReader();
        r.onload = function (ev) {
          try {
            var n = importText(String(ev.target.result));
            toast(n ? '档案已导入，更新 ' + n + ' 个板块' : '档案版本比当前旧，未覆盖');
          } catch (err) {
            console.warn('[archive] 导入失败', err);
            toast('导入失败：' + ((err && err.message) || '不是冉星档案文件'));
          }
        };
        r.onerror = function () { toast('导入失败：文件读不出来，换一个再试'); };
        r.readAsText(f);
        e.target.value = '';
      });
    }
  });

})(window);
