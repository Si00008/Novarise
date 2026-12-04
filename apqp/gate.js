/* 冉星 · 加密页门禁（公开脚本，不含口令，可以随便看）
 *
 * 它做的事：向同目录的 xxx.enc 取加密包 → 用你输的口令派生出密钥 → 在浏览器本地解密。
 * 口令从没写在这个文件里；服务器（GitHub）上只有密文，没有口令，也没有明文。
 * 所以它不是"前端比一下密码就放行"那种纸糊的门——没口令，谁来也解不开。
 */
(function () {
  var PASS_KEY = 'nr_pass';       // 本次标签页里记住的口令（关掉标签页就没了）
  var FAIL_N = 'nr_fail_n';       // 连续错几次
  var FAIL_UNTIL = 'nr_fail_until';
  // 隐私模式 / 微信某些内核里 sessionStorage 会抛异常，包一层，坏了也能用（只是不记忆口令）
  var S = {
    get: function (k) { try { return sessionStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { sessionStorage.setItem(k, v); } catch (e) {} },
    del: function (k) { try { sessionStorage.removeItem(k); } catch (e) {} }
  };

  function bytesFromB64(s) {
    var bin = atob(s), out = new Uint8Array(bin.length), i;
    for (i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  function derive(pass, salt, iter) {
    var enc = new TextEncoder();
    return crypto.subtle.importKey('raw', enc.encode(pass), { name: 'PBKDF2' }, false, ['deriveKey'])
      .then(function (k) {
        return crypto.subtle.deriveKey(
          { name: 'PBKDF2', salt: salt, iterations: iter, hash: 'SHA-256' },
          k, { name: 'AES-GCM', length: 256 }, false, ['decrypt']);
      });
  }

  // 包格式：{ v:1, kdf:{ iter, salt }, iv, ct }，ct = 密文 + GCM 认证标签
  function decrypt(pass, pkg) {
    return derive(pass, bytesFromB64(pkg.kdf.salt), pkg.kdf.iter)
      .then(function (key) {
        return crypto.subtle.decrypt({ name: 'AES-GCM', iv: bytesFromB64(pkg.iv) }, key, bytesFromB64(pkg.ct));
      });
  }

  function fetchPkg(src) {
    return fetch(src, { cache: 'no-store' }).then(function (r) {
      if (!r.ok) throw new Error('加密包不存在：' + src);
      return r.json();
    });
  }

  function injectStyle() {
    if (document.getElementById('nr-gate-style')) return;
    var css = '' +
      '#nr-gate{position:fixed;inset:0;display:flex;align-items:center;justify-content:center;' +
      'background:#F5F7FA;color:#2D3436;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;z-index:9999;padding:20px}' +
      '#nr-gate .box{width:100%;max-width:380px;background:#fff;border:1px solid #E3E8EF;border-radius:14px;padding:26px 22px;box-shadow:0 2px 14px rgba(45,52,54,.08)}' +
      '#nr-gate .mk{width:40px;height:40px;border-radius:11px;background:#6CB4EE;color:#fff;display:flex;align-items:center;justify-content:center;font-size:20px;margin-bottom:14px}' +
      '#nr-gate h1{font-size:17px;margin:0 0 6px;font-weight:600}' +
      '#nr-gate p{font-size:12px;color:#6B7280;margin:0 0 16px;line-height:1.7}' +
      '#nr-gate input{width:100%;box-sizing:border-box;padding:11px 12px;font-size:15px;border:1px solid #E3E8EF;border-radius:9px;outline:none}' +
      '#nr-gate input:focus{border-color:#6CB4EE}' +
      '#nr-gate button{width:100%;margin-top:12px;padding:11px;font-size:14px;font-weight:500;color:#fff;background:#6CB4EE;border:0;border-radius:9px;cursor:pointer}' +
      '#nr-gate button:disabled{opacity:.6;cursor:default}' +
      '#nr-gate .msg{margin-top:12px;font-size:12px;color:#C0392B;min-height:16px;line-height:1.6}' +
      '#nr-gate .tip{margin-top:14px;font-size:11px;color:#9BA3AE;line-height:1.7}' +
      '@media (prefers-color-scheme:dark){#nr-gate{background:#1A1D23;color:#E4E7EB}' +
      '#nr-gate .box{background:#232830;border-color:#2F3640}#nr-gate input{background:#1A1D23;border-color:#2F3640;color:#E4E7EB}' +
      '#nr-gate p,#nr-gate .tip{color:#9BA3AE}}';
    var s = document.createElement('style');
    s.id = 'nr-gate-style';
    s.textContent = css;
    document.head.appendChild(s);
  }

  function showForm(cfg, msg) {
    injectStyle();
    if (document.getElementById('nr-gate')) return;
    var wrap = document.createElement('div');
    wrap.id = 'nr-gate';
    wrap.innerHTML =
      '<div class="box"><div class="mk">冉</div>' +
      '<h1>需要口令</h1>' +
      '<p>' + (cfg.title || '冉星 · 内部文件') + '<br>口令由冉晓设置，只给约定的人。</p>' +
      '<input id="nr-pass" type="password" autocomplete="current-password" placeholder="输入口令">' +
      '<button id="nr-go">打开</button>' +
      '<div class="msg" id="nr-msg"></div>' +
      '<div class="tip">输错 5 次会停 30 秒（关掉这个标签页可重来）。口令在本次标签页内有效，关掉即失效。</div></div>';
    document.body.appendChild(wrap);
    if (msg) document.getElementById('nr-msg').textContent = msg;

    var input = document.getElementById('nr-pass');
    var btn = document.getElementById('nr-go');
    var msgEl = document.getElementById('nr-msg');

    function cooldownLeft() {
      var until = parseInt(S.get(FAIL_UNTIL) || '0', 10);
      return Math.max(0, Math.ceil((until - Date.now()) / 1000));
    }

    function submit() {
      var pass = input.value;
      if (!pass) { msgEl.textContent = '先输入口令'; return; }
      var left = cooldownLeft();
      if (left > 0) { msgEl.textContent = '停一下，' + left + ' 秒后再试'; return; }
      btn.disabled = true;
      msgEl.textContent = '正在解…';
      unlock(pass, cfg, true).then(function () {
        btn.disabled = false;
      }).catch(function () {
        btn.disabled = false;
        var n = parseInt(S.get(FAIL_N) || '0', 10) + 1;
        S.set(FAIL_N, String(n));
        if (n % 5 === 0) {
          S.set(FAIL_UNTIL, String(Date.now() + 30000));
          msgEl.textContent = '错了 5 次，停 30 秒再试';
        } else {
          msgEl.textContent = '口令不对（还可以试 ' + (5 - n % 5) + ' 次）';
        }
        input.select();
      });
    }

    btn.addEventListener('click', submit);
    input.addEventListener('keydown', function (e) { if (e.key === 'Enter') submit(); });
    setTimeout(function () { input.focus(); }, 60);
  }

  function saveFile(buf, cfg) {
    var blob = new Blob([buf], { type: cfg.mime || 'application/octet-stream' });
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url;
    a.download = cfg.file || 'download';
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
  }

  function unlock(pass, cfg, fromForm) {
    return fetchPkg(cfg.src).then(function (pkg) {
      return decrypt(pass, pkg);
    }).then(function (buf) {
      S.set(PASS_KEY, pass);
      S.del(FAIL_N);
      S.del(FAIL_UNTIL);
      if (cfg.kind === 'html') {
        var text = new TextDecoder('utf-8').decode(buf);
        document.open();
        document.write(text);
        document.close();
      } else {
        saveFile(buf, cfg);
        if (fromForm) {
          var m = document.getElementById('nr-msg');
          if (m) { m.style.color = '#2E8B57'; m.textContent = '已开始下载：' + (cfg.file || ''); }
        }
        return { saved: true };
      }
    });
  }

  window.NRGate = function (cfg) {
    // 锁定：带 ?lock=1 进来先清口令
    if (/[?&]lock=1/.test(location.search)) {
      S.del(PASS_KEY);
      try { history.replaceState(null, '', location.pathname); } catch (e) {}
    }
    var saved = S.get(PASS_KEY);
    if (saved) {
      unlock(saved, cfg, false).catch(function () {
        S.del(PASS_KEY);
        showForm(cfg, '上次的口令失效了，重输');
      });
    } else {
      showForm(cfg, '');
    }
  };

  // 便于自测（公开的加解密函数，不含任何秘密）
  window.__nrDecrypt = decrypt;
})();
