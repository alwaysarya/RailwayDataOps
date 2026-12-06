/* RailGuard legacy-screen authentication.
 *
 * The React SPA and the Jinja screens share one Supabase session stored under
 * `railguard-auth`. This script refreshes that session, adds the bearer token to
 * every /api request, and blocks the legacy screens behind a sign-in overlay
 * until a verified Supabase session exists.
 */
(function () {
  'use strict';

  var cfg = window.RAILGUARD_AUTH || {};
  var baseUrl = String(cfg.supabase_url || '').replace(/\/+$/, '');
  var anonKey = String(cfg.supabase_anon_key || '');
  var storageKey = cfg.storage_key || 'railguard-auth';
  var configured = !!(baseUrl && anonKey);
  var refreshing = null;
  var view = '';

  function readSession() {
    try {
      return JSON.parse(window.localStorage.getItem(storageKey) || 'null');
    } catch (err) {
      return null;
    }
  }

  function writeSession(session) {
    try {
      if (session) window.localStorage.setItem(storageKey, JSON.stringify(session));
      else window.localStorage.removeItem(storageKey);
    } catch (err) {
      /* storage unavailable */
    }
  }

  function tokenValid(session) {
    return !!(
      session &&
      session.access_token &&
      (!session.expires_at || session.expires_at * 1000 > Date.now() + 15000)
    );
  }

  function refreshSession(session) {
    if (!session || !session.refresh_token) return Promise.resolve(null);
    if (refreshing) return refreshing;
    refreshing = fetch(baseUrl + '/auth/v1/token?grant_type=refresh_token', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        apikey: anonKey,
        Authorization: 'Bearer ' + anonKey,
      },
      body: JSON.stringify({ refresh_token: session.refresh_token }),
    })
      .then(function (res) {
        return res.ok ? res.json() : null;
      })
      .then(function (data) {
        if (!data || !data.access_token) return null;
        data.expires_at = Math.floor(Date.now() / 1000) + (data.expires_in || 3600);
        writeSession(data);
        return data;
      })
      .catch(function () {
        return null;
      })
      .then(function (data) {
        refreshing = null;
        return data;
      });
    return refreshing;
  }

  function ensureToken() {
    var session = readSession();
    if (!session || !session.access_token) return Promise.resolve(null);
    if (tokenValid(session)) return Promise.resolve(session.access_token);
    return refreshSession(session).then(function (next) {
      return next && next.access_token ? next.access_token : null;
    });
  }

  function isApiUrl(input) {
    var raw = typeof input === 'string' ? input : (input && input.url) || '';
    if (!raw) return false;
    try {
      var url = new URL(raw, window.location.origin);
      return (
        url.origin === window.location.origin &&
        (url.pathname === '/api' || url.pathname.indexOf('/api/') === 0)
      );
    } catch (err) {
      return false;
    }
  }

  function notifyError(message) {
    if (window.RailGuard && typeof window.RailGuard.toast === 'function') {
      window.RailGuard.toast(message, 'error');
    } else if (window.console && window.console.error) {
      window.console.error(message);
    }
  }

  function filenameFromDisposition(header, fallback) {
    if (!header) return fallback;
    var utf8 = /filename\*=UTF-8''([^;]+)/i.exec(header);
    if (utf8 && utf8[1]) {
      try {
        return decodeURIComponent(utf8[1].trim());
      } catch (err) {
        return utf8[1].trim();
      }
    }
    var plain = /filename="?([^";]+)"?/i.exec(header);
    return (plain && plain[1] && plain[1].trim()) || fallback;
  }

  function saveBlob(blob, filename) {
    var objectUrl = window.URL.createObjectURL(blob);
    var link = document.createElement('a');
    link.href = objectUrl;
    link.download = filename || 'download.csv';
    link.style.display = 'none';
    document.body.appendChild(link);
    link.click();
    link.remove();
    // Revoke on the next tick so browsers that start the download
    // asynchronously can still read the object URL.
    window.setTimeout(function () {
      window.URL.revokeObjectURL(objectUrl);
    }, 0);
  }

  function download(url, fallbackName) {
    if (!isApiUrl(url)) {
      return Promise.reject(new Error('Refusing to download from an untrusted address.'));
    }
    return ensureToken()
      .then(function (token) {
        if (!token) {
          handleUnauthorized();
          throw new Error('Your session has expired. Please sign in again.');
        }
        return nativeFetch(url, {
          method: 'GET',
          headers: { Authorization: 'Bearer ' + token },
          credentials: 'same-origin',
          cache: 'no-store',
        });
      })
      .then(function (res) {
        if (res.status === 401) {
          handleUnauthorized();
          throw new Error('Your session has expired. Please sign in again.');
        }
        if (res.status === 403) {
          if (res.headers.get('X-RailGuard-Access') === 'denied') handleForbidden();
          throw new Error('You are not authorised to download this file.');
        }
        if (!res.ok) {
          throw new Error('Download failed (HTTP ' + res.status + ').');
        }
        var name = filenameFromDisposition(
          res.headers.get('Content-Disposition'),
          fallbackName || 'download.csv'
        );
        return res.blob().then(function (blob) {
          saveBlob(blob, name);
        });
      });
  }

  function whenBody(fn) {
    if (document.body) fn();
    else document.addEventListener('DOMContentLoaded', fn);
  }

  function overlay() {
    var el = document.getElementById('rg-auth-overlay');
    if (el) return el;
    el = document.createElement('div');
    el.id = 'rg-auth-overlay';
    el.className = 'rg-auth-overlay';
    return el;
  }

  function mount(html) {
    whenBody(function () {
      var el = overlay();
      el.innerHTML = html;
      if (!el.parentNode) document.body.appendChild(el);
      el.style.display = 'flex';
      document.body.classList.add('rg-auth-locked');
    });
  }

  function unmount() {
    var el = document.getElementById('rg-auth-overlay');
    if (el) el.remove();
    document.body.classList.remove('rg-auth-locked');
    view = '';
  }

  function escapeHtml(value) {
    return String(value == null ? '' : value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function shell(inner) {
    return (
      '<div class="rg-auth-card">' +
      '<div class="rg-auth-brand"><span class="rg-auth-mark">' +
      '<i class="fa-solid fa-train-subway"></i></span>' +
      '<div><div class="rg-auth-name">RailGuard</div>' +
      '<div class="rg-auth-sub">Railway Data Quality Platform</div></div></div>' +
      inner +
      '</div>'
    );
  }

  function showLogin(message) {
    view = 'login';
    mount(
      shell(
        '<h1 class="rg-auth-title">Sign in</h1>' +
        '<p class="rg-auth-copy">Use your RailGuard account to continue.</p>' +
        '<form id="rg-auth-form" novalidate>' +
        '<label class="rg-auth-label" for="rg-auth-email">Email</label>' +
        '<input class="rg-auth-input" id="rg-auth-email" type="email" autocomplete="email" required>' +
        '<label class="rg-auth-label" for="rg-auth-password">Password</label>' +
        '<input class="rg-auth-input" id="rg-auth-password" type="password" autocomplete="current-password" required>' +
        '<div class="rg-auth-error" id="rg-auth-error" role="alert">' +
        escapeHtml(message || '') +
        '</div>' +
        '<button class="rg-auth-btn" id="rg-auth-submit" type="submit">Sign in</button>' +
        '</form>' +
        '<p class="rg-auth-note">Accounts are provisioned by your RailGuard administrator. Access is limited to approved users.</p>'
      )
    );

    whenBody(function () {
      var form = document.getElementById('rg-auth-form');
      if (!form) return;
      var submit = document.getElementById('rg-auth-submit');
      var error = document.getElementById('rg-auth-error');
      form.addEventListener('submit', function (event) {
        event.preventDefault();
        var email = document.getElementById('rg-auth-email').value.trim();
        var password = document.getElementById('rg-auth-password').value;
        if (!email || !password) {
          error.textContent = 'Enter your email and password.';
          return;
        }
        submit.disabled = true;
        submit.textContent = 'Signing in…';
        error.textContent = '';
        fetch(baseUrl + '/auth/v1/token?grant_type=password', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            apikey: anonKey,
            Authorization: 'Bearer ' + anonKey,
          },
          body: JSON.stringify({ email: email, password: password }),
        })
          .then(function (res) {
            return res.json().then(function (data) {
              return { ok: res.ok, data: data || {} };
            });
          })
          .then(function (result) {
            if (!result.ok || !result.data.access_token) {
              var detail =
                result.data.error_description ||
                result.data.msg ||
                result.data.error ||
                'Sign in failed. Check your credentials.';
              throw new Error(detail);
            }
            result.data.expires_at =
              Math.floor(Date.now() / 1000) + (result.data.expires_in || 3600);
            writeSession(result.data);
            window.location.reload();
          })
          .catch(function (err) {
            error.textContent = err.message || 'Sign in failed. Please try again.';
            submit.disabled = false;
            submit.textContent = 'Sign in';
          });
      });
    });
  }

  function showDenied() {
    view = 'denied';
    mount(
      shell(
        '<div class="rg-auth-icon"><i class="fa-solid fa-shield-halved"></i></div>' +
        '<h1 class="rg-auth-title">Access not authorised</h1>' +
        '<p class="rg-auth-copy">This Supabase account is signed in, but it is not on the RailGuard access list. Ask an administrator to add your account.</p>' +
        '<button class="rg-auth-btn" id="rg-auth-signout" type="button">Sign out</button>'
      )
    );
    whenBody(function () {
      var button = document.getElementById('rg-auth-signout');
      if (button) button.addEventListener('click', signOut);
    });
  }

  function showUnconfigured() {
    view = 'unconfigured';
    mount(
      shell(
        '<div class="rg-auth-icon"><i class="fa-solid fa-server"></i></div>' +
        '<h1 class="rg-auth-title">Authentication not configured</h1>' +
        '<p class="rg-auth-copy">This deployment is missing its Supabase settings. Set SUPABASE_URL and SUPABASE_ANON_KEY for the backend, then restart.</p>'
      )
    );
  }

  function showChecking() {
    view = 'checking';
    mount(
      shell(
        '<div class="rg-auth-checking"><span class="rg-auth-spinner"></span>' +
        '<div><div class="rg-auth-checking-title">Verifying your access…</div>' +
        '<div class="rg-auth-checking-sub">Checking your secure session.</div></div></div>'
      )
    );
  }

  function signOut() {
    writeSession(null);
    window.location.reload();
  }

  function handleUnauthorized() {
    writeSession(null);
    if (view !== 'login') {
      showLogin('Your session has expired. Please sign in again.');
    }
  }

  function handleForbidden() {
    if (view !== 'denied') showDenied();
  }

  function bootstrap() {
    if (!configured) {
      showUnconfigured();
      return;
    }
    var session = readSession();
    if (!session) {
      showLogin('');
      return;
    }
    if (tokenValid(session)) return;
    showChecking();
    refreshSession(session).then(function (next) {
      if (!next) {
        writeSession(null);
        showLogin('Your session has expired. Please sign in again.');
      } else {
        unmount();
      }
    });
  }

  // Attach the bearer token to same-origin API calls made by the legacy screens.
  var nativeFetch = window.fetch ? window.fetch.bind(window) : null;
  if (nativeFetch) {
    window.fetch = function (input, init) {
      var apiRequest = isApiUrl(input);
      if (!apiRequest) return nativeFetch(input, init);
      return ensureToken()
        .then(function (token) {
          init = init || {};
          var headers = new Headers(init.headers || {});
          if (token && !headers.has('Authorization')) {
            headers.set('Authorization', 'Bearer ' + token);
          }
          init.headers = headers;
          return nativeFetch(input, init);
        })
        .then(function (res) {
          if (res.status === 401) {
            handleUnauthorized();
          } else if (res.status === 403 && res.headers.get('X-RailGuard-Access') === 'denied') {
            handleForbidden();
          }
          return res;
        });
    };
  }

  document.addEventListener('DOMContentLoaded', function () {
    var logout = document.getElementById('railguard-logout');
    if (logout) {
      logout.addEventListener('click', function (event) {
        event.preventDefault();
        signOut();
      });
    }
    if (window.jQuery) {
      window.jQuery(document).ajaxSend(function (event, xhr, settings) {
        if (!settings || !isApiUrl(settings.url)) return;
        var session = readSession();
        if (session && session.access_token) {
          xhr.setRequestHeader('Authorization', 'Bearer ' + session.access_token);
        }
      });
      window.jQuery(document).ajaxError(function (event, xhr) {
        if (!xhr) return;
        if (xhr.status === 401) {
          handleUnauthorized();
        } else if (xhr.status === 403 && xhr.getResponseHeader('X-RailGuard-Access') === 'denied') {
          handleForbidden();
        }
      });
    }
  });

  // Any legacy download link can opt in with data-auth-download; the click is
  // handled here so the bearer token never appears in a URL or referrer.
  document.addEventListener('click', function (event) {
    var link = event.target && event.target.closest
      ? event.target.closest('[data-auth-download]')
      : null;
    if (!link || event.defaultPrevented || event.button !== 0) return;
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    var url = link.getAttribute('data-download-url') || link.getAttribute('href') || '';
    var name = link.getAttribute('data-download-name') || 'download.csv';
    download(url, name).catch(function (err) {
      notifyError(err && err.message ? err.message : 'The download failed.');
    });
  });

  window.RailGuardAuth = {
    configured: configured,
    getSession: readSession,
    getAccessToken: ensureToken,
    refreshSession: function () {
      return refreshSession(readSession());
    },
    download: function (url, name) {
      return download(url, name).catch(function (err) {
        notifyError(err && err.message ? err.message : 'The download failed.');
      });
    },
    handleUnauthorized: handleUnauthorized,
    handleForbidden: handleForbidden,
  };

  bootstrap();
})();
