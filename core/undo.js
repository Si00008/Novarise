/* ============================================================
   【全局撤销层】undo.js
   作用：网页端任意页面按 Ctrl+Z（Mac 为 Cmd+Z）即可撤回上一步操作。
   ------------------------------------------------------------
   为什么这么做：
     全站 40 多处写数据都收敛到「读—改—写 localStorage」这一步，
     与其在 44 个 saveData() 调用点各自记一笔（改漏一处就不灵），
     不如在存储入口处统一记「写之前的旧值」，撤回时把旧值写回去再重渲染。
     这样新加的功能只要还走 localStorage，就自动带撤销，不需要再改一次。

   只记这三把钥匙（用户内容，不含凭证、快照、界面偏好）：
     · Novarise_data        主数据（待办 / 习惯 / 心情 / 便签 / 旅程）
     · novarise_archive_v1  档案（舞萌 / 舞立方 / 英雄联盟四个板块）
     · novarise_lol_profile 英雄联盟档案
   Token、AI Key、折叠状态、模型选择、每日快照一律不记 —— 撤回凭证等于把
   用户登录态改掉，撤回快照等于把备份改坏，都不该出现在「上一步」里。

   边界（刻意不做的事）：
     · 不落盘：撤销栈只存在内存里，刷新即清空，避免把旧数据再存一份进
       localStorage（那里已经有每日快照这份退路了）。
     · 不做重做（Ctrl+Shift+Z）：本次只要求撤回；重做需另一条栈，等需要了再补。
     · 输入框里的 Ctrl+Z 不接管：让浏览器自己的文字撤销优先，避免把
       用户刚打的字整段撤回去。
     · 相邻 600ms 内的多次写入合并成一步：一次操作里常常连写两三次
       （改完 A 又补 B），分开记会让用户按一次 Ctrl+Z 只退回半个操作。
   加载顺序：必须排在 app.js 之前（在 shared.js 之后）——要在任何业务
             脚本第一次写存储之前把入口拦住。
   ============================================================ */
(function () {
  'use strict';

  var IV = 'undo';                       // 版本序号，便于排查
  var KEYS = ['Novarise_data', 'novarise_archive_v1', 'novarise_lol_profile'];
  var LIMIT = 20;                        // 最多记 20 步
  var GROUP_MS = 600;                    // 同一次操作内的连写合并窗口

  var stack = [];                        // [{ts, prev:{key:旧值|null}}]
  var armed = false;                     // 页面 load 完成后才开始记，避开初始化回写
  var muted = false;                     // 撤回过程中不再记账，避免自己记自己

  var proto = Storage.prototype;
  var origSet = proto.setItem;
  var origRemove = proto.removeItem;

  function isTarget(k) { return KEYS.indexOf(k) >= 0; }

  function note(k, prev) {
    if (!armed || muted) return;
    var now = Date.now();
    var top = stack[stack.length - 1];
    if (top && (now - top.ts) <= GROUP_MS) {
      if (!Object.prototype.hasOwnProperty.call(top.prev, k)) top.prev[k] = prev;
      top.ts = now;
    } else {
      var rec = { ts: now, prev: {} };
      rec.prev[k] = prev;
      stack.push(rec);
      if (stack.length > LIMIT) stack.shift();
    }
  }

  /* ---------- 拦截写入：先记旧值，再放行原写入 ---------- */
  proto.setItem = function (k, v) {
    if (this === localStorage && isTarget(k)) {
      var prev = null;
      try { prev = this.getItem(k); } catch (e) { prev = null; }
      if (prev !== String(v)) note(k, prev);       // 值没变就不占一步
    }
    return origSet.apply(this, arguments);
  };
  proto.removeItem = function (k) {
    if (this === localStorage && isTarget(k)) {
      var prev = null;
      try { prev = this.getItem(k); } catch (e) { prev = null; }
      if (prev !== null) note(k, prev);
    }
    return origRemove.apply(this, arguments);
  };

  /* ---------- 回写 ---------- */
  function restore(prevMap) {
    Object.keys(prevMap).forEach(function (k) {
      var v = prevMap[k];
      try {
        if (v === null) origRemove.call(localStorage, k);
        else origSet.call(localStorage, k, v);
      } catch (e) { console.warn('[undo] 回写失败', k, e); }
    });
  }

  /* ---------- 重渲染：把内存里的 data 重新从存储读一遍，再走全量刷新 ---------- */
  function repaint(prevMap) {
    try { if (typeof loadData === 'function') loadData(); } catch (e) { console.warn('[undo] 重读失败', e); }
    try { if (typeof refreshAll === 'function') refreshAll(); } catch (e) { console.warn('[undo] 重绘失败', e); }
    if (Object.prototype.hasOwnProperty.call(prevMap, 'novarise_archive_v1') &&
        window.NvArchive && typeof window.NvArchive.start === 'function') {
      try { window.NvArchive.start(); } catch (e) { console.warn('[undo] 档案重绘失败', e); }
    }
  }

  function undo() {
    if (!stack.length) {
      if (typeof showToast === 'function') showToast('没有可撤回的操作');
      return false;
    }
    var rec = stack.pop();
    muted = true;
    try {
      restore(rec.prev);
      repaint(rec.prev);
    } finally {
      muted = false;
    }
    if (typeof showToast === 'function') showToast('已撤回上一步');
    return true;
  }

  /* ---------- 快捷键 ---------- */
  function inEditable(el) {
    if (!el) return false;
    var tag = (el.tagName || '').toUpperCase();
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true;
    return !!(el.isContentEditable || (el.closest && el.closest('[contenteditable="true"]')));
  }

  document.addEventListener('keydown', function (e) {
    if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.altKey) return;
    if (e.key !== 'z' && e.key !== 'Z') return;
    if (inEditable(e.target)) return;          // 输入框里交给浏览器自己撤销
    e.preventDefault();
    undo();
  }, true);

  if (document.readyState === 'complete') armed = true;
  else window.addEventListener('load', function () { setTimeout(function () { armed = true; }, 0); });

  /* ---------- 对外接口（自检与后续扩展用） ---------- */
  window.NvUndo = {
    version: IV,
    keys: KEYS.slice(),
    undo: undo,
    canUndo: function () { return stack.length > 0; },
    depth: function () { return stack.length; },
    clear: function () { stack.length = 0; }
  };
})();
