/* ============================================================
   sign.js — 报告签名的密钥与签名（ECDSA P-256 / WebCrypto）
   【2026.12.16 新建】报告保护第一步：规范化（canonical.js）→ 本文件。

   签什么：数据段的规范化串（NvCanonical.canonicalize(rep)），不是渲染区。
   为什么：渲染区是给人看的，改一个字不影响事实；数据段才是导入要写回的东西。
   私钥：generateKey(extractable=false)，浏览器里导不出明文，进程内存里有。
   存哪：IndexedDB（file:// 下若被禁，退回本次会话内存，并在 identity() 里标 ephemeral）。

   【算法改过一次】原定 Ed25519（V7 文档口径），实测本机 Edge 131 的 WebCrypto
   直接抛 "Algorithm: Unrecognized name"——Chromium 要 137+ 才认 Ed25519，
   而用户浏览器版本不可控。改用 ECDSA P-256：Edge/Chrome/Safari 全都有，
   签名 64 字节（r||s），桌面对应实现只需一次模幂，纯 Python 就能验。

   失败不静默：拿不到 WebCrypto / 不支持 P-256 / 存不了密钥，一律抛错，
   调用方必须显式处理（导出时提示"本机签名不可用"，导入时标"来源未验证"）。
   ============================================================ */
(function (root) {
  'use strict';

  var ALG = { name: 'ECDSA', namedCurve: 'P-256' };
  var SIGN_ALG = { name: 'ECDSA', hash: { name: 'SHA-256' } };
  var DB_NAME = 'novarise_keys';
  var STORE = 'keys';
  var KEY_ID = 'report-sign-v1';

  var mem = {};          // IndexedDB 不可用时的退路：只活在这次会话里
  var mode = '';         // 'idb' | 'memory'

  function err(m) { var e = new Error('[NvSign] ' + m); e.code = 'NVSIGN'; return e; }

  function b64u(buf) {
    var bytes = new Uint8Array(buf);
    var s = '';
    for (var i = 0; i < bytes.length; i++) s += String.fromCharCode(bytes[i]);
    return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  }

  function unb64u(str) {
    var s = String(str).replace(/-/g, '+').replace(/_/g, '/');
    while (s.length % 4) s += '=';
    var bin = atob(s);
    var out = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  function subtle() {
    if (!root.crypto || !root.crypto.subtle) throw err('这个环境没有 WebCrypto（crypto.subtle），签不了名');
    return root.crypto.subtle;
  }

  // ---------------- IndexedDB 存取 ----------------
  // file:// 下 IndexedDB 可能既不成功也不报错（请求一直挂着），
  // 所以每个 IDB 动作都带超时，超时就当"存不了"，退回内存模式。
  var IDB_TIMEOUT = 2500;

  function withTimeout(promise, ms, label) {
    return new Promise(function (res, rej) {
      var done = false;
      var t = setTimeout(function () {
        if (done) return;
        done = true;
        rej(err('IndexedDB ' + label + ' 超时 ' + ms + 'ms'));
      }, ms);
      promise.then(function (v) {
        if (done) return;
        done = true; clearTimeout(t); res(v);
      }, function (e) {
        if (done) return;
        done = true; clearTimeout(t); rej(e);
      });
    });
  }

  function idbOpen() {
    var p = new Promise(function (res, rej) {
      var req;
      try { req = root.indexedDB.open(DB_NAME, 1); } catch (e) { rej(e); return; }
      req.onupgradeneeded = function () {
        var db = req.result;
        if (!db.objectStoreNames.contains(STORE)) db.createObjectStore(STORE);
      };
      req.onsuccess = function () { res(req.result); };
      req.onerror = function () { rej(req.error || err('IndexedDB 打不开')); };
      req.onblocked = function () { rej(err('IndexedDB 被占用')); };
    });
    return withTimeout(p, IDB_TIMEOUT, 'open');
  }

  function idbGet(k) {
    return idbOpen().then(function (db) {
      return withTimeout(new Promise(function (res, rej) {
        var tx = db.transaction(STORE, 'readonly');
        var r = tx.objectStore(STORE).get(k);
        r.onsuccess = function () { res(r.result); };
        r.onerror = function () { rej(r.error); };
      }), IDB_TIMEOUT, 'read');
    });
  }

  function idbPut(k, v) {
    return idbOpen().then(function (db) {
      return withTimeout(new Promise(function (res, rej) {
        var tx = db.transaction(STORE, 'readwrite');
        var r = tx.objectStore(STORE).put(v, k);
        r.onsuccess = function () { res(true); };
        r.onerror = function () { rej(r.error); };
      }), IDB_TIMEOUT, 'write');
    });
  }

  function idbDel(k) {
    return idbOpen().then(function (db) {
      return new Promise(function (res, rej) {
        var tx = db.transaction(STORE, 'readwrite');
        var r = tx.objectStore(STORE).delete(k);
        r.onsuccess = function () { res(true); };
        r.onerror = function () { rej(r.error); };
      });
    });
  }

  // ---------------- 能力探测 ----------------
  function available() {
    var s;
    try { s = subtle(); } catch (e) { return Promise.resolve({ ok: false, why: e.message }); }
    // 用一次极小的生成来探路：不支持 P-256 时会在这里抛 NotSupportedError
    return s.generateKey(ALG, false, ['sign', 'verify']).then(function () {
      return { ok: true, mode: mode || 'probe' };
    }, function (e) {
      return { ok: false, why: '本机 WebCrypto 不支持 ECDSA P-256：' + (e && e.message ? e.message : e) };
    });
  }

  // ---------------- 密钥 ----------------
  function newKeys() {
    return subtle().generateKey(ALG, false, ['sign', 'verify']).then(function (kp) {
      return { priv: kp.privateKey, pub: kp.publicKey };
    });
  }

  function pubRaw(pubKey) {
    return subtle().exportKey('raw', pubKey).catch(function () {
      // 个别实现只给 spki，P-256 的 spki 末尾 65 字节（0x04||X||Y）就是原始公钥
      return subtle().exportKey('spki', pubKey).then(function (spki) {
        var all = new Uint8Array(spki);
        return all.slice(all.length - 32);
      });
    }).then(function (raw) {
      var buf = raw instanceof ArrayBuffer ? raw : new Uint8Array(raw);
      return b64u(buf);
    });
  }

  function sha256Hex(buf) {
    return subtle().digest('SHA-256', buf).then(function (d) {
      var a = new Uint8Array(d), s = '';
      for (var i = 0; i < a.length; i++) s += (a[i] < 16 ? '0' : '') + a[i].toString(16);
      return s;
    });
  }

  // file:// 下的 IndexedDB 是「既不成功也不报错」：请求一直挂着，页面永远等不到
  // （2026.12.16 实测）。所以直接判定不可用，不发起请求，免得留下一堆挂起的句柄。
  function idbUsable() {
    try {
      if (typeof root.indexedDB === 'undefined' || !root.indexedDB) return false;
      if (root.location && root.location.protocol === 'file:') return false;
      return true;
    } catch (e) { return false; }
  }

  function load() {
    if (!idbUsable()) return memoryKeys();
    return idbGet(KEY_ID).then(function (rec) {
      mode = 'idb';
      if (rec && rec.priv && rec.pub) return rec;
      return newKeys().then(function (kp) {
        return pubRaw(kp.pub).then(function (pubB64) {
          var rec2 = { priv: kp.priv, pub: kp.pub, pubB64: pubB64, madeAt: new Date().toISOString() };
          return idbPut(KEY_ID, rec2).then(function () { return rec2; });
        });
      });
    }).catch(function () {
      // 隐私模式等情况下 IndexedDB 也可能整块不可用：退回内存，本次会话有效
      return memoryKeys();
    });
  }

  function memoryKeys() {
    mode = 'memory';
    if (mem[KEY_ID]) return Promise.resolve(mem[KEY_ID]);
    return newKeys().then(function (kp) {
      return pubRaw(kp.pub).then(function (pubB64) {
        mem[KEY_ID] = { priv: kp.priv, pub: kp.pub, pubB64: pubB64, madeAt: new Date().toISOString(), ephemeral: true };
        return mem[KEY_ID];
      });
    });
  }

  var loading = null;
  function ensureKeys() {
    if (!loading) {
      loading = load().then(function (rec) { return rec; }, function (e) {
        loading = null;         // 失败不缓存，下次还能重试
        throw e;
      });
    }
    return loading;
  }

  function identity() {
    return ensureKeys().then(function (rec) {
      return sha256Hex(unb64u(rec.pubB64)).then(function (h) {
        return {
          pub: rec.pubB64,
          fp: h.slice(0, 16),          // 16 位十六进制，够人眼比对，教训不够当安全边界
          fpFull: h,
          mode: mode,
          ephemeral: !!rec.ephemeral,
          madeAt: rec.madeAt
        };
      });
    });
  }

  // ---------------- 签 / 验 ----------------
  function signText(text) {
    if (typeof text !== 'string') return Promise.reject(err('签名对象必须是规范化后的字符串'));
    return ensureKeys().then(function (rec) {
      return subtle().sign(SIGN_ALG, rec.priv, new TextEncoder().encode(text)).then(function (sigBuf) {
        return identity().then(function (id) {
          return {
            v: 1,
            alg: 'ECDSA-P256-SHA256',
            canon: 'JCS',
            sig: b64u(sigBuf),
            pub: id.pub,
            fp: id.fp,
            signedAt: new Date().toISOString()
          };
        });
      });
    });
  }

  function verifyText(text, sig, pubB64) {
    if (typeof text !== 'string') return Promise.resolve(false);
    if (!sig || !pubB64) return Promise.resolve(false);
    var raw = unb64u(pubB64);
    return subtle().importKey('raw', raw, ALG, false, ['verify']).then(function (pubKey) {
      return subtle().verify(SIGN_ALG, pubKey, unb64u(sig), new TextEncoder().encode(text));
    }).then(function (ok) { return !!ok; }, function () { return false; });
  }

  function forget() {
    mem[KEY_ID] = null;
    loading = null;
    return idbDel(KEY_ID).catch(function () { return true; });
  }

  var API = {
    available: available,
    identity: identity,
    signText: signText,
    verifyText: verifyText,
    forget: forget,
    b64u: b64u,
    unb64u: unb64u,
    version: '1.0'
  };

  if (typeof module === 'object' && module && module.exports) module.exports = API;
  root.NvSign = API;
})(typeof globalThis !== 'undefined' ? globalThis : this);
