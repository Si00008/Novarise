/* ============================================================
   canonical.js — 报告的规范化序列化（RFC 8785 / JCS 的三条落地）
   【2026.12.16 新建】第一步「规范化 + 签名 + 结构自检」的地基。

   为什么要有它：签名只能签字节。同一份数据，浏览器和桌面各自的
   JSON.stringify 只要有一处差异（键顺序、空格、转义），签名就对不上。
   所以先把「同一份数据 → 同一串字节」这件事钉死，再谈签名。

   三条规则（与 RFC 8785 对齐，够本产品用）：
   1. 压行：不产生任何空白，冒号后不加空格，逗号后不加空格。
   2. 键递归字典序：对象每个层级都按键名排序，比较用 UTF-16 码元（JS 默认排序即此）。
   3. 数字/字符串/布尔/null 走原生 JSON 序列化，不手写转义——手写必出错。

   不支持：undefined、函数、Symbol、NaN、Infinity、BigInt、Date、循环引用。
   遇到就抛错，不做静默降级：签名场景里，"悄悄改成 null" 比报错危险得多。

   用法：NvCanonical.canonicalize(value) → string
   ============================================================ */
(function (root) {
  'use strict';

  var MAX_DEPTH = 64;

  function fail(msg) { throw new TypeError('[NvCanonical] ' + msg); }

  function isPlainObject(v) {
    if (v === null || typeof v !== 'object') return false;
    var proto = Object.getPrototypeOf(v);
    return proto === Object.prototype || proto === null;
  }

  function encode(value, depth, seen) {
    if (depth > MAX_DEPTH) fail('嵌套超过 ' + MAX_DEPTH + ' 层，疑似循环引用');
    if (value === null) return 'null';

    var t = typeof value;
    if (t === 'boolean') return value ? 'true' : 'false';
    if (t === 'string') return JSON.stringify(value);   // 转义交给原生，规则与 JCS 一致
    if (t === 'number') {
      if (!isFinite(value)) fail('数字必须是有限值，收到 ' + value);
      // 注意：2^53 以上的整数在 JS 里本来就是 double，桌面端也按 double 处理，
      // 两端字节一致但可能丢精度。长 ID / 订单号请以字符串存，别指望这里保住末几位。
      // -0 与 0 在 JCS 里是同一个 0
      return value === 0 ? '0' : JSON.stringify(value);
    }
    if (t === 'undefined') fail('值里出现 undefined，规范化不认；请先剔除字段');
    if (t === 'function' || t === 'symbol' || t === 'bigint') fail('值里出现 ' + t + '，无法规范化');
    if (t !== 'object') fail('不认识的类型 ' + t);

    // 到这里只剩对象与数组
    if (seen.indexOf(value) >= 0) fail('存在循环引用');
    seen.push(value);

    var out;
    if (Array.isArray(value)) {
      var parts = [];
      for (var i = 0; i < value.length; i++) {
        var item = value[i];
        // 数组里的 undefined 在 JSON 里会变成 null，这里明确禁止，避免两边不一致
        if (item === undefined) fail('数组第 ' + i + ' 项是 undefined');
        parts.push(encode(item, depth + 1, seen));
      }
      out = '[' + parts.join(',') + ']';
    } else {
      if (!isPlainObject(value)) {
        fail('只接受纯对象与数组，收到 ' + (Object.prototype.toString.call(value)));
      }
      var keys = Object.keys(value).sort();
      var pairs = [];
      for (var k = 0; k < keys.length; k++) {
        var key = keys[k];
        var v = value[key];
        if (v === undefined) fail('对象键 "' + key + '" 的值是 undefined');
        // RFC 8785 的键同样按 JSON 字符串写，中文键照原样
        pairs.push(JSON.stringify(key) + ':' + encode(v, depth + 1, seen));
      }
      out = '{' + pairs.join(',') + '}';
    }

    seen.pop();
    return out;
  }

  function canonicalize(value) {
    return encode(value, 0, []);
  }

  // 规范化的指纹：同一份数据永远同一串字符，便于日志与自检比对
  function fingerprint(value) {
    var s = canonicalize(value);
    var h = 0x811c9dc5;                      // FNV-1a 32 位，只为对账，不用于安全
    for (var i = 0; i < s.length; i++) {
      h ^= s.charCodeAt(i);
      h = (h + ((h << 1) + (h << 4) + (h << 7) + (h << 8) + (h << 24))) >>> 0;
    }
    return ('00000000' + h.toString(16)).slice(-8) + ':' + s.length;
  }

  var API = { canonicalize: canonicalize, fingerprint: fingerprint, version: '1.0' };

  if (typeof module === 'object' && module && module.exports) module.exports = API;
  root.NvCanonical = API;
})(typeof globalThis !== 'undefined' ? globalThis : this);
