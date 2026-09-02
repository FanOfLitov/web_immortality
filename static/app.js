/* Immortality — клиентское приложение (SPA без зависимостей). */
(function () {
  'use strict';

  // --- Состояние -----------------------------------------------------------

  function initialLang() {
    var saved = localStorage.getItem('tc_lang');
    if (saved === 'ru' || saved === 'en') return saved;
    return (navigator.language || 'en').slice(0, 2).toLowerCase() === 'ru' ? 'ru' : 'en';
  }

  var state = {
    lang: initialLang(),
    user: null,
    route: { name: 'home', param: null, query: {} },
    timers: []
  };

  var BRAND = document.body.dataset.brand || 'Immortality';

  // Подставляет бренд в тексты, которые не проходят через t() (About, FAQ).
  function withBrand(text) {
    return String(text).replace(/\{\{BRAND\}\}/g, BRAND);
  }

  function t(key) {
    var dict = window.I18N[state.lang] || window.I18N.en;
    var text = dict[key] !== undefined ? dict[key] : (window.I18N.en[key] || key);
    // Бренд приходит с бэкенда (IMMORTALITY_APP_NAME / IMMORTALITY_BRAND),
    // поэтому переименование сайта не требует правки словарей.
    return String(text).replace(/\{\{BRAND\}\}/g, BRAND);
  }

  // --- Утилиты -------------------------------------------------------------

  function el(tag, attrs, children) {
    var node = document.createElement(tag);
    if (attrs) {
      Object.keys(attrs).forEach(function (k) {
        var v = attrs[k];
        if (v === null || v === undefined || v === false) return;
        if (k === 'class') node.className = v;
        else if (k === 'html') node.innerHTML = v;
        else if (k === 'text') node.textContent = v;
        else if (k.slice(0, 2) === 'on') node.addEventListener(k.slice(2), v);
        else node.setAttribute(k, v === true ? '' : v);
      });
    }
    (children || []).forEach(function (c) {
      if (c === null || c === undefined || c === false) return;
      node.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
    });
    return node;
  }

  function escapeHtml(s) {
    return String(s === null || s === undefined ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  /* Разметка BBCode: bold / italic / underline / ссылки. */
  function bbcode(raw) {
    var html = escapeHtml(raw);
    html = html.replace(/\[b\]([\s\S]*?)\[\/b\]/gi, '<strong>$1</strong>');
    html = html.replace(/\[i\]([\s\S]*?)\[\/i\]/gi, '<em>$1</em>');
    html = html.replace(/\[u\]([\s\S]*?)\[\/u\]/gi, '<u>$1</u>');
    html = html.replace(/\[url=(https?:\/\/[^\]\s"']+)\]([\s\S]*?)\[\/url\]/gi,
      '<a href="$1" target="_blank" rel="noopener nofollow">$2</a>');
    html = html.replace(/\[url\](https?:\/\/[^\[\s"']+)\[\/url\]/gi,
      '<a href="$1" target="_blank" rel="noopener nofollow">$1</a>');
    return html.replace(/\n/g, '<br>');
  }

  function fmtDate(iso, withTime) {
    if (!iso) return '—';
    var d = new Date(iso);
    if (isNaN(d)) return '—';
    var opts = { year: 'numeric', month: 'short', day: 'numeric' };
    if (withTime) { opts.hour = '2-digit'; opts.minute = '2-digit'; }
    return d.toLocaleDateString(state.lang === 'ru' ? 'ru-RU' : 'en-US', opts);
  }

  function fmtNum(n) {
    return String(n || 0).replace(/\B(?=(\d{3})+(?!\d))/g, '\u2009');
  }

  function splitRemaining(sec) {
    sec = Math.max(0, Math.floor(sec));
    return {
      d: Math.floor(sec / 86400),
      h: Math.floor(sec / 3600) % 24,
      m: Math.floor(sec / 60) % 60,
      s: sec % 60
    };
  }

  function toast(message, isError) {
    var box = document.getElementById('toasts');
    var node = el('div', { class: 'toast' + (isError ? ' error' : ''), text: message });
    box.appendChild(node);
    setTimeout(function () {
      node.style.opacity = '0';
      setTimeout(function () { node.remove(); }, 300);
    }, 3600);
  }

  function clearTimers() {
    state.timers.forEach(clearInterval);
    state.timers = [];
  }

  // --- API -----------------------------------------------------------------

  function api(path, options) {
    options = options || {};
    var init = {
      method: options.method || 'GET',
      credentials: 'same-origin',
      headers: Object.assign({}, options.headers || {})
    };
    if (options.body !== undefined) {
      if (options.body instanceof FormData) {
        init.body = options.body;
      } else {
        init.headers['Content-Type'] = 'application/json';
        init.body = JSON.stringify(options.body);
      }
    }
    return fetch('/api' + path, init).then(function (res) {
      if (res.status === 204) return null;
      return res.text().then(function (text) {
        var data = null;
        try { data = text ? JSON.parse(text) : null; } catch (e) { data = { detail: text }; }
        if (!res.ok) {
          var detail = data && data.detail;
          if (Array.isArray(detail)) detail = detail.map(function (d) { return d.msg; }).join('; ');
          var err = new Error(detail || t('err.generic'));
          err.status = res.status;
          throw err;
        }
        return data;
      });
    });
  }

  // --- Токены управления (для анонимных авторов) ---------------------------

  function manageTokens() {
    try { return JSON.parse(localStorage.getItem('tc_tokens') || '{}'); } catch (e) { return {}; }
  }
  function rememberToken(slug, token) {
    if (!token) return;
    var all = manageTokens();
    all[slug] = token;
    localStorage.setItem('tc_tokens', JSON.stringify(all));
  }
  function forgetToken(slug) {
    var all = manageTokens();
    delete all[slug];
    localStorage.setItem('tc_tokens', JSON.stringify(all));
  }
  function tokenHeaders(slug) {
    var token = manageTokens()[slug];
    return token ? { 'X-Manage-Token': token } : {};
  }

  // --- Роутинг -------------------------------------------------------------

  var ROUTES = ['home', 'create', 'opened', 'upcoming', 'blog', 'about', 'faq', 'contact', 'mine'];

  function parseLocation() {
    var path = location.pathname.replace(/\/+$/, '') || '/';
    var query = {};
    new URLSearchParams(location.search).forEach(function (v, k) { query[k] = v; });

    if (path === '/') return { name: 'home', param: null, query: query };
    var parts = path.split('/').filter(Boolean);
    if (parts[0] === 'c' && parts[1]) return { name: 'capsule', param: parts[1], query: query };
    if (ROUTES.indexOf(parts[0]) >= 0) return { name: parts[0], param: null, query: query };
    return { name: '404', param: path, query: query };
  }

  function navigate(url, replace) {
    if (replace) history.replaceState({}, '', url);
    else history.pushState({}, '', url);
    render();
  }

  document.addEventListener('click', function (ev) {
    var link = ev.target.closest('a[data-link]');
    if (!link) return;
    var href = link.getAttribute('href');
    if (!href || href.charAt(0) !== '/') return;
    ev.preventDefault();
    navigate(href);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  });
  window.addEventListener('popstate', render);

  // --- Шапка ---------------------------------------------------------------

  function renderChrome() {
    document.documentElement.lang = state.lang;
    document.title = BRAND + ' — ' + t('hero.title');

    var nav = document.getElementById('nav');
    nav.innerHTML = '';
    var items = [
      ['/', 'nav.home', 'home'],
      ['/create', 'nav.create', 'create'],
      ['/opened', 'nav.opened', 'opened'],
      ['/upcoming', 'nav.upcoming', 'upcoming'],
      ['/blog', 'nav.blog', 'blog'],
      ['/about', 'nav.about', 'about'],
      ['/faq', 'nav.faq', 'faq'],
      ['/contact', 'nav.contact', 'contact']
    ];
    if (state.user) items.push(['/mine', 'nav.mine', 'mine']);
    items.forEach(function (it) {
      nav.appendChild(el('a', {
        href: it[0], 'data-link': true, text: t(it[1]),
        class: state.route.name === it[2] ? 'active' : ''
      }));
    });

    Array.prototype.forEach.call(document.querySelectorAll('.lang-switch button'), function (b) {
      b.classList.toggle('active', b.dataset.lang === state.lang);
    });

    var slot = document.getElementById('auth-slot');
    slot.innerHTML = '';
    if (state.user) {
      slot.appendChild(el('button', {
        class: 'btn ghost sm', text: t('auth.logout'),
        onclick: function () {
          api('/auth/logout', { method: 'POST' }).then(function () {
            state.user = null;
            navigate('/');
          });
        }
      }));
    } else {
      slot.appendChild(el('button', {
        class: 'btn ghost sm', text: t('auth.login'), onclick: function () { authModal('login'); }
      }));
    }

    Array.prototype.forEach.call(document.querySelectorAll('[data-i18n]'), function (n) {
      n.textContent = t(n.dataset.i18n);
    });
  }

  // --- Модалка -------------------------------------------------------------

  function closeModal() { document.getElementById('modal-root').innerHTML = ''; }

  function openModal(title, contentNode) {
    var root = document.getElementById('modal-root');
    root.innerHTML = '';
    var bg = el('div', { class: 'modal-bg', onclick: function (e) { if (e.target === bg) closeModal(); } }, [
      el('div', { class: 'modal' }, [el('h3', { text: title }), contentNode])
    ]);
    root.appendChild(bg);
  }

  function authModal(mode) {
    var wrap = el('div');

    function build() {
      wrap.innerHTML = '';
      var isLogin = mode === 'login';
      var form = el('form', { class: 'stack' });
      var fields = isLogin
        ? [['login', t('auth.handle') + ' / ' + t('auth.email'), 'text'], ['password', t('auth.password'), 'password']]
        : [['handle', t('auth.handle'), 'text'], ['email', t('auth.email'), 'email'],
           ['password', t('auth.password'), 'password'], ['display_name', t('auth.name'), 'text']];

      fields.forEach(function (f) {
        form.appendChild(el('div', { class: 'field' }, [
          el('label', { text: f[1] }),
          el('input', { name: f[0], type: f[2], required: f[0] !== 'display_name' })
        ]));
      });
      form.appendChild(el('p', { class: 'help', text: t('auth.hint') }));
      form.appendChild(el('button', { class: 'btn block', type: 'submit', text: isLogin ? t('auth.login') : t('auth.register') }));
      form.appendChild(el('button', {
        class: 'btn ghost block', type: 'button',
        text: isLogin ? t('auth.needAccount') : t('auth.haveAccount'),
        onclick: function () { mode = isLogin ? 'register' : 'login'; build(); }
      }));

      form.addEventListener('submit', function (ev) {
        ev.preventDefault();
        var body = {};
        fields.forEach(function (f) {
          var v = form.elements[f[0]].value.trim();
          if (v) body[f[0]] = v;
        });
        api(isLogin ? '/auth/login' : '/auth/register', { method: 'POST', body: body })
          .then(function (res) {
            state.user = res.user;
            closeModal();
            toast(isLogin ? t('auth.welcome') : t('auth.created'));
            render();
          })
          .catch(function (err) { toast(err.message, true); });
      });
      wrap.appendChild(form);
    }

    build();
    openModal(mode === 'login' ? t('auth.login') : t('auth.register'), wrap);
  }

  // --- Общие блоки ---------------------------------------------------------

  function sectionHead(title, sub, extra) {
    return el('div', { class: 'section-head' }, [
      el('div', {}, [el('h2', { text: title }), sub ? el('p', { text: sub }) : null]),
      extra || null
    ]);
  }

  function rankChip(rank, count) {
    return el('span', { class: 'chip rank-' + rank, text: '\u2691 ' + rank + ' \u00b7 ' + count });
  }

  function categoryLabel(cat) {
    return cat ? t('cat.' + cat) : t('cat.other');
  }

  function countdownNode(seconds, small) {
    var box = el('div', { class: 'countdown' + (small ? ' sm' : '') });
    var units = [['d', 'unit.d'], ['h', 'unit.h'], ['m', 'unit.m'], ['s', 'unit.s']];
    var values = {};
    units.forEach(function (u) {
      var v = el('b');
      values[u[0]] = v;
      box.appendChild(el('div', { class: 'cd-unit' }, [v, el('span', { text: t(u[1]) })]));
    });
    var left = seconds;
    function paint() {
      var p = splitRemaining(left);
      values.d.textContent = p.d;
      values.h.textContent = ('0' + p.h).slice(-2);
      values.m.textContent = ('0' + p.m).slice(-2);
      values.s.textContent = ('0' + p.s).slice(-2);
    }
    paint();
    if (left > 0) {
      var id = setInterval(function () {
        left -= 1;
        if (left <= 0) { clearInterval(id); left = 0; paint(); return; }
        paint();
      }, 1000);
      state.timers.push(id);
    }
    return box;
  }

  function capsuleCard(c) {
    var opened = !c.is_sealed;
    var thumb = c.image_url
      ? el('div', { class: 'capsule-thumb', style: 'background-image:url(' + c.image_url + ')' })
      : el('div', { class: 'capsule-thumb', text: opened ? '\ud83d\udcdc' : '\ud83d\udd12' });

    var excerpt = opened && c.body
      ? c.body.replace(/\[[^\]]*\]/g, '').slice(0, 160)
      : t('capsule.sealedText');

    return el('a', { class: 'capsule-card', href: '/c/' + c.slug, 'data-link': true }, [
      thumb,
      el('div', { class: 'capsule-body' }, [
        el('div', { class: 'capsule-meta' }, [
          el('span', { class: 'chip ' + (opened ? 'open' : 'sealed'), text: opened ? t('capsule.opened') : t('capsule.sealed') }),
          el('span', { class: 'chip', text: categoryLabel(c.category) })
        ]),
        el('h3', { class: 'capsule-title', text: c.title }),
        el('p', { class: 'capsule-excerpt', text: excerpt }),
        opened
          ? el('div', { class: 'capsule-meta' }, [
              el('span', { class: 'faint', text: t('capsule.openedAt') + ': ' + fmtDate(c.opened_at) }),
              rankChip(c.rank, c.observer_count)
            ])
          : countdownNode(c.seconds_remaining, true)
      ])
    ]);
  }

  function emptyBlock(text) {
    return el('div', { class: 'empty' }, [el('div', { class: 'ico', text: '\ud83d\udd52' }), el('p', { text: text })]);
  }

  function skeletonGrid(n) {
    var g = el('div', { class: 'grid cols-3' });
    for (var i = 0; i < (n || 3); i++) g.appendChild(el('div', { class: 'skeleton' }));
    return g;
  }

  // --- Страница: главная ---------------------------------------------------

  function pageHome(root) {
    root.appendChild(el('section', { class: 'hero' }, [
      el('div', { class: 'wrap' }, [
        el('div', { class: 'hero-badge' }, [el('b', { text: '\u2728' }), t('hero.badge')]),
        el('h1', { html: t('hero.title') }),
        el('p', { class: 'lead', text: t('hero.lead') }),
        el('div', { class: 'hero-actions' }, [
          el('a', { class: 'btn lg', href: '/create', 'data-link': true, text: t('hero.cta') }),
          el('a', { class: 'btn ghost lg', href: '/about', 'data-link': true, text: t('hero.learn') })
        ])
      ])
    ]));

    var body = el('div', { class: 'wrap' });
    root.appendChild(body);
    var loading = skeletonGrid(3);
    body.appendChild(loading);

    api('/home').then(function (data) {
      loading.remove();

      var stats = el('div', { class: 'stats-row' }, [
        ['stats.total', data.stats.total], ['stats.sealed', data.stats.sealed],
        ['stats.opened', data.stats.opened], ['stats.observers', data.stats.observers]
      ].map(function (s) {
        return el('div', { class: 'stat' }, [
          el('div', { class: 'num', text: fmtNum(s[1]) }),
          el('div', { class: 'lbl', text: t(s[0]) })
        ]);
      }));
      body.appendChild(el('section', { class: 'section' }, [stats]));

      if (data.timeline && data.timeline.length) {
        var strip = el('div', { class: 'timeline-scroll' });
        data.timeline.forEach(function (day) {
          var d = new Date(day.date + 'T00:00:00');
          strip.appendChild(el('a', { class: 'day-card', href: '/upcoming', 'data-link': true }, [
            el('div', { class: 'dow', text: d.toLocaleDateString(state.lang === 'ru' ? 'ru-RU' : 'en-US', { weekday: 'short' }) }),
            el('div', { class: 'dnum', text: d.getDate() }),
            el('div', { class: 'dow', text: d.toLocaleDateString(state.lang === 'ru' ? 'ru-RU' : 'en-US', { month: 'short' }) }),
            el('div', { class: 'cnt', text: day.count })
          ]));
        });
        body.appendChild(el('section', { class: 'section' }, [
          sectionHead(t('home.timeline'), t('home.timelineSub'),
            el('a', { class: 'btn ghost sm', href: '/upcoming', 'data-link': true, text: t('home.viewAll') })),
          strip
        ]));
      }

      var recentGrid = el('div', { class: 'grid cols-3' });
      if (data.recent.length) data.recent.forEach(function (c) { recentGrid.appendChild(capsuleCard(c)); });
      else recentGrid.appendChild(emptyBlock(t('list.empty')));
      body.appendChild(el('section', { class: 'section' }, [
        sectionHead(t('home.recent'), t('home.recentSub'),
          el('a', { class: 'btn ghost sm', href: '/opened', 'data-link': true, text: t('home.viewAll') })),
        recentGrid
      ]));

      if (data.featured && data.featured.length) {
        var fg = el('div', { class: 'grid cols-4' });
        data.featured.forEach(function (c) { fg.appendChild(capsuleCard(c)); });
        body.appendChild(el('section', { class: 'section' }, [sectionHead(t('home.featured'), ''), fg]));
      }

      var why = el('div', { class: 'grid cols-3' });
      [['\ud83d\udd2e', 'why.predict', 'why.predictText'],
       ['\u2709\ufe0f', 'why.message', 'why.messageText'],
       ['\u23f0', 'why.remind', 'why.remindText'],
       ['\ud83d\udd10', 'why.secure', 'why.secureText'],
       ['\ud83c\udf10', 'why.share', 'why.shareText'],
       ['\u267e\ufe0f', 'why.any', 'why.anyText']].forEach(function (f) {
        why.appendChild(el('div', { class: 'feature' }, [
          el('div', { class: 'ico', text: f[0] }),
          el('h3', { text: t(f[1]) }),
          el('p', { text: t(f[2]) })
        ]));
      });
      body.appendChild(el('section', { class: 'section' }, [sectionHead(t('home.why'), ''), why]));

      body.appendChild(el('section', { class: 'section' }, [
        el('div', { class: 'card center' }, [
          el('h2', { text: t('home.ctaTitle') }),
          el('p', { class: 'muted', text: t('home.ctaText') }),
          el('a', { class: 'btn lg', href: '/create', 'data-link': true, text: t('hero.cta') })
        ])
      ]));

      // Свежие посты блога — как на оригинале.
      api('/blog').then(function (posts) {
        if (!posts.length) return;
        var grid = el('div', { class: 'grid cols-4' });
        posts.slice(0, 4).forEach(function (p) { grid.appendChild(blogCard(p)); });
        body.appendChild(el('section', { class: 'section' }, [
          sectionHead(t('blog.title'), '',
            el('a', { class: 'btn ghost sm', href: '/blog', 'data-link': true, text: t('home.viewAll') })),
          grid
        ]));
      }).catch(function () {});
    }).catch(function (err) {
      loading.remove();
      body.appendChild(emptyBlock(err.message));
    });
  }

  // --- Страница: витрины ---------------------------------------------------

  function pageList(root, kind) {
    var isOpened = kind === 'opened';
    var wrap = el('div', { class: 'wrap section' });
    root.appendChild(wrap);
    wrap.appendChild(sectionHead(
      isOpened ? t('list.opened') : t('list.upcoming'),
      isOpened ? t('list.openedSub') : t('list.upcomingSub'),
      el('a', { class: 'btn sm', href: '/create', 'data-link': true, text: t('hero.cta') })
    ));

    var cats = ['', 'predictions', 'personal', 'family', 'sports', 'technology', 'economy', 'society', 'other'];
    var current = state.route.query.category || '';
    var tabs = el('div', { class: 'tabs' });
    cats.forEach(function (c) {
      tabs.appendChild(el('button', {
        class: 'tab' + (c === current ? ' active' : ''),
        text: c ? t('cat.' + c) : t('list.all'),
        onclick: function () {
          navigate('/' + kind + (c ? '?category=' + c : ''));
        }
      }));
    });
    wrap.appendChild(tabs);

    var grid = el('div', { class: 'grid cols-3' });
    wrap.appendChild(grid);
    var moreWrap = el('div', { class: 'center' });
    wrap.appendChild(moreWrap);

    var offset = 0;
    var limit = 12;

    function load() {
      var q = '/capsules?state=' + kind + '&limit=' + limit + '&offset=' + offset +
        (current ? '&category=' + encodeURIComponent(current) : '');
      api(q).then(function (data) {
        if (!data.items.length && offset === 0) {
          grid.appendChild(emptyBlock(t('list.empty')));
        }
        data.items.forEach(function (c) { grid.appendChild(capsuleCard(c)); });
        offset += data.items.length;
        moreWrap.innerHTML = '';
        if (offset < data.total) {
          moreWrap.appendChild(el('button', { class: 'btn ghost', text: t('list.more'), onclick: load }));
        }
      }).catch(function (err) { toast(err.message, true); });
    }
    load();
  }

  function pageMine(root) {
    var wrap = el('div', { class: 'wrap section' });
    root.appendChild(wrap);
    wrap.appendChild(sectionHead(t('list.mine'), '', el('a', { class: 'btn sm', href: '/create', 'data-link': true, text: t('hero.cta') })));

    if (!state.user) {
      wrap.appendChild(emptyBlock(t('auth.hint')));
      wrap.appendChild(el('div', { class: 'center' }, [
        el('button', { class: 'btn', text: t('auth.login'), onclick: function () { authModal('login'); } })
      ]));
      return;
    }
    var grid = el('div', { class: 'grid cols-3' });
    wrap.appendChild(grid);
    api('/capsules/mine').then(function (data) {
      if (!data.items.length) { grid.appendChild(emptyBlock(t('list.emptyMine'))); return; }
      data.items.forEach(function (c) { grid.appendChild(capsuleCard(c)); });
    }).catch(function (err) { toast(err.message, true); });
  }

  // --- Страница: мастер создания -------------------------------------------

  function pageCreate(root) {
    var draft = {
      title: '', body: '', owner_name: '', notify_email: '', category: 'predictions',
      image_path: null, image_url: null, privacy: 'public', open_at: null
    };
    var step = 1;

    var wrap = el('div', { class: 'wrap section' });
    root.appendChild(wrap);
    wrap.appendChild(sectionHead(t('create.title'), t('create.sub')));

    var stepsBar = el('div', { class: 'steps' });
    var card = el('div', { class: 'card' });
    var navBar = el('div', { class: 'wizard-nav' });
    wrap.appendChild(stepsBar);
    wrap.appendChild(card);
    wrap.appendChild(navBar);

    function paintSteps() {
      stepsBar.innerHTML = '';
      ['create.step1', 'create.step2', 'create.step3', 'create.step4'].forEach(function (k, i) {
        var n = i + 1;
        stepsBar.appendChild(el('div', {
          class: 'step' + (n === step ? ' active' : '') + (n < step ? ' done' : '')
        }, [el('span', { class: 'n', text: n < step ? '\u2713' : n }), el('span', { text: t(k) })]));
      });
    }

    function field(label, help, control) {
      return el('div', { class: 'field' }, [
        el('label', { text: label }),
        control,
        help ? el('div', { class: 'help', text: help }) : null
      ]);
    }

    // --- Шаг 1: содержание
    function stepContent() {
      card.innerHTML = '';
      var title = el('input', { type: 'text', maxlength: '200', value: draft.title, placeholder: state.lang === 'ru' ? 'Моё предсказание на 2030 год' : 'My prediction for 2030' });
      title.addEventListener('input', function () { draft.title = title.value; });

      var area = el('textarea', { rows: '10', maxlength: '20000' });
      area.value = draft.body;
      area.addEventListener('input', function () { draft.body = area.value; });

      function wrapTag(open, close) {
        var s = area.selectionStart, e = area.selectionEnd;
        var sel = area.value.slice(s, e);
        area.value = area.value.slice(0, s) + open + sel + close + area.value.slice(e);
        draft.body = area.value;
        area.focus();
        area.selectionStart = s + open.length;
        area.selectionEnd = s + open.length + sel.length;
      }

      var toolbar = el('div', { class: 'toolbar' }, [
        el('button', { type: 'button', title: 'Bold', html: '<b>B</b>', onclick: function () { wrapTag('[b]', '[/b]'); } }),
        el('button', { type: 'button', title: 'Italic', html: '<i>I</i>', onclick: function () { wrapTag('[i]', '[/i]'); } }),
        el('button', { type: 'button', title: 'Underline', html: '<u>U</u>', onclick: function () { wrapTag('[u]', '[/u]'); } }),
        el('button', {
          type: 'button', title: 'Link', text: '\ud83d\udd17', onclick: function () {
            var url = prompt('URL', 'https://');
            if (url) wrapTag('[url=' + url + ']', '[/url]');
          }
        })
      ]);

      var tplKeys = [['sports', 'tpl.sports'], ['tech', 'tpl.tech'], ['goal', 'tpl.goal'],
        ['economy', 'tpl.economy'], ['social', 'tpl.social'], ['smart', 'tpl.smart'],
        ['okr', 'tpl.okr'], ['bhag', 'tpl.bhag']];
      var tpls = el('div', { class: 'presets' });
      tplKeys.forEach(function (k) {
        tpls.appendChild(el('button', {
          type: 'button', class: 'preset', text: t(k[1]),
          onclick: function () {
            area.value = window.TEMPLATES[state.lang][k[0]];
            draft.body = area.value;
            area.focus();
          }
        }));
      });

      card.appendChild(field(t('create.capsuleTitle'), t('create.capsuleTitleHelp'), title));
      card.appendChild(field(t('create.content'), t('create.contentHelp'),
        el('div', {}, [toolbar, area])));
      card.appendChild(field(t('create.template'), '', tpls));
    }

    // --- Шаг 2: детали
    function stepDetails() {
      card.innerHTML = '';
      var owner = el('input', { type: 'text', maxlength: '120', value: draft.owner_name });
      owner.addEventListener('input', function () { draft.owner_name = owner.value; });
      var email = el('input', { type: 'email', value: draft.notify_email });
      email.addEventListener('input', function () { draft.notify_email = email.value; });

      var cat = el('select');
      ['predictions', 'personal', 'family', 'sports', 'technology', 'economy', 'society', 'other'].forEach(function (c) {
        cat.appendChild(el('option', { value: c, text: t('cat.' + c), selected: c === draft.category }));
      });
      cat.addEventListener('change', function () { draft.category = cat.value; });

      var fileInput = el('input', { type: 'file', accept: 'image/jpeg,image/png,image/gif,image/webp', class: 'hidden' });
      var zone = el('div', { class: 'dropzone' });

      function paintZone() {
        zone.innerHTML = '';
        if (draft.image_url) {
          zone.appendChild(el('img', { src: draft.image_url, alt: '' }));
          zone.appendChild(el('button', {
            type: 'button', class: 'btn danger sm', text: state.lang === 'ru' ? 'Убрать' : 'Remove',
            onclick: function (ev) {
              ev.stopPropagation();
              draft.image_path = null; draft.image_url = null;
              paintZone();
            }
          }));
        } else {
          zone.appendChild(el('div', { text: '\ud83d\uddbc\ufe0f' }));
          zone.appendChild(el('div', { text: t('create.dropzone') }));
          zone.appendChild(el('div', { class: 'help', text: 'JPG, PNG, GIF, WEBP \u00b7 max 5 MB' }));
        }
      }

      function upload(file) {
        if (!file) return;
        var fd = new FormData();
        fd.append('file', file);
        zone.innerHTML = '';
        zone.appendChild(el('div', { text: '\u2026' }));
        api('/capsules/upload', { method: 'POST', body: fd }).then(function (res) {
          draft.image_path = res.image_path;
          draft.image_url = res.image_url;
          paintZone();
        }).catch(function (err) {
          toast(err.message, true);
          paintZone();
        });
      }

      zone.addEventListener('click', function () { fileInput.click(); });
      zone.addEventListener('dragover', function (ev) { ev.preventDefault(); });
      zone.addEventListener('drop', function (ev) {
        ev.preventDefault();
        upload(ev.dataTransfer.files[0]);
      });
      fileInput.addEventListener('change', function () { upload(fileInput.files[0]); });
      paintZone();

      card.appendChild(field(t('create.ownerName'), t('create.ownerNameHelp'), owner));
      card.appendChild(field(t('create.notify'), t('create.notifyHelp'), email));
      card.appendChild(field(t('create.category'), '', cat));
      card.appendChild(field(t('create.image'), t('create.imageHelp'), el('div', {}, [zone, fileInput])));
    }

    // --- Шаг 3: время и приватность
    function stepTime() {
      card.innerHTML = '';
      var input = el('input', { type: 'datetime-local' });
      if (draft.open_at) input.value = toLocalInput(new Date(draft.open_at));
      input.addEventListener('change', function () {
        draft.open_at = input.value ? new Date(input.value).toISOString() : null;
        paintPresets();
      });

      var presets = el('div', { class: 'presets' });
      var options = [
        [3600, state.lang === 'ru' ? '1 час' : '1 hour'],
        [86400, state.lang === 'ru' ? '1 день' : '1 day'],
        [604800, state.lang === 'ru' ? '1 неделя' : '1 week'],
        [2592000, state.lang === 'ru' ? '1 месяц' : '1 month'],
        [31536000, state.lang === 'ru' ? '1 год' : '1 year'],
        [157680000, state.lang === 'ru' ? '5 лет' : '5 years'],
        [315360000, state.lang === 'ru' ? '10 лет' : '10 years']
      ];
      var activePreset = null;

      function paintPresets() {
        Array.prototype.forEach.call(presets.children, function (b, i) {
          b.classList.toggle('active', activePreset === i);
        });
      }
      options.forEach(function (o, i) {
        presets.appendChild(el('button', {
          type: 'button', class: 'preset', text: o[1],
          onclick: function () {
            var d = new Date(Date.now() + o[0] * 1000);
            draft.open_at = d.toISOString();
            input.value = toLocalInput(d);
            activePreset = i;
            paintPresets();
          }
        }));
      });

      var choices = el('div', { class: 'choice-grid' });
      [['public', 'create.public', 'create.publicText', '\ud83c\udf10'],
       ['private', 'create.private', 'create.privateText', '\ud83d\udd12']].forEach(function (p) {
        var node = el('div', { class: 'choice' + (draft.privacy === p[0] ? ' active' : '') }, [
          el('b', { text: p[3] + ' ' + t(p[1]) }),
          el('span', { text: t(p[2]) })
        ]);
        node.addEventListener('click', function () {
          draft.privacy = p[0];
          Array.prototype.forEach.call(choices.children, function (c) { c.classList.remove('active'); });
          node.classList.add('active');
        });
        choices.appendChild(node);
      });

      card.appendChild(field(t('create.openDate'), t('create.openDateHelp'), input));
      card.appendChild(field(t('create.presets'), '', presets));
      card.appendChild(field(t('create.privacy'), '', choices));
    }

    function toLocalInput(d) {
      var pad = function (n) { return ('0' + n).slice(-2); };
      return d.getFullYear() + '-' + pad(d.getMonth() + 1) + '-' + pad(d.getDate()) +
        'T' + pad(d.getHours()) + ':' + pad(d.getMinutes());
    }

    // --- Шаг 4: проверка
    function stepReview() {
      card.innerHTML = '';
      var rows = [
        [t('create.capsuleTitle'), draft.title],
        [t('create.category'), categoryLabel(draft.category)],
        [t('create.ownerName'), draft.owner_name || t('capsule.anon')],
        [t('create.notify'), draft.notify_email || '—'],
        [t('create.openDate'), fmtDate(draft.open_at, true)],
        [t('create.privacy'), draft.privacy === 'public' ? t('create.public') : t('create.private')],
        [t('create.image'), draft.image_url ? '\u2713' : '—']
      ];
      var list = el('div', { class: 'review-list' });
      rows.forEach(function (r) {
        list.appendChild(el('div', { class: 'review-row' }, [
          el('span', { class: 'k', text: r[0] }), el('span', { class: 'v', text: r[1] })
        ]));
      });
      card.appendChild(el('h3', { text: t('create.review') }));
      card.appendChild(list);
      card.appendChild(el('div', { class: 'capsule-content', html: bbcode(draft.body) }));
    }

    function validate() {
      if (step === 1) {
        if (!draft.title.trim() || !draft.body.trim()) { toast(t('err.required'), true); return false; }
      }
      if (step === 3) {
        if (!draft.open_at) { toast(t('err.required'), true); return false; }
        if (new Date(draft.open_at).getTime() < Date.now() + 55000) {
          toast(state.lang === 'ru' ? 'Дата должна быть минимум на минуту в будущем' : 'Pick a date at least a minute ahead', true);
          return false;
        }
      }
      return true;
    }

    function submit(btn) {
      btn.disabled = true;
      btn.textContent = t('create.sealing');
      var body = {
        title: draft.title.trim(),
        body: draft.body.trim(),
        open_at: draft.open_at,
        privacy: draft.privacy,
        category: draft.category
      };
      if (draft.owner_name.trim()) body.owner_name = draft.owner_name.trim();
      if (draft.notify_email.trim()) body.notify_email = draft.notify_email.trim();
      if (draft.image_path) body.image_path = draft.image_path;

      api('/capsules', { method: 'POST', body: body }).then(function (res) {
        rememberToken(res.slug, res.manage_token);
        showSuccess(res);
      }).catch(function (err) {
        toast(err.message, true);
        btn.disabled = false;
        btn.textContent = t('create.seal');
      });
    }

    function showSuccess(res) {
      stepsBar.remove();
      navBar.remove();
      card.innerHTML = '';
      card.classList.add('center');
      var link = location.origin + '/c/' + res.slug;
      card.appendChild(el('div', { class: 'sealed-icon', text: '\ud83d\udd12' }));
      card.appendChild(el('h2', { text: t('create.done') }));
      card.appendChild(el('p', { class: 'muted', text: t('create.doneText') }));
      card.appendChild(el('div', { class: 'field' }, [el('input', { type: 'text', readonly: true, value: link })]));
      card.appendChild(el('div', { class: 'row' }, [
        el('button', {
          class: 'btn', text: t('create.copyLink'), onclick: function () {
            navigator.clipboard.writeText(link).then(function () { toast(t('capsule.copied')); });
          }
        }),
        el('a', { class: 'btn ghost', href: '/c/' + res.slug, 'data-link': true, text: t('create.openCapsule') })
      ]));
      if (res.manage_token) {
        card.appendChild(el('p', { class: 'help', text: t('create.saveToken') }));
        card.appendChild(el('div', { class: 'mono faint', text: res.manage_token }));
      }
    }

    function paint() {
      paintSteps();
      if (step === 1) stepContent();
      else if (step === 2) stepDetails();
      else if (step === 3) stepTime();
      else stepReview();

      navBar.innerHTML = '';
      navBar.appendChild(step > 1
        ? el('button', { class: 'btn ghost', text: t('create.back'), onclick: function () { step--; paint(); } })
        : el('span'));
      if (step < 4) {
        navBar.appendChild(el('button', {
          class: 'btn', text: t('create.next'),
          onclick: function () { if (validate()) { step++; paint(); } }
        }));
      } else {
        var seal = el('button', { class: 'btn lg', text: t('create.seal') });
        seal.addEventListener('click', function () { submit(seal); });
        navBar.appendChild(seal);
      }
    }

    paint();
  }

  // --- Страница: капсула ---------------------------------------------------

  function pageCapsule(root, slug) {
    var wrap = el('div', { class: 'wrap section' });
    root.appendChild(wrap);
    wrap.appendChild(skeletonGrid(1));

    api('/capsules/' + encodeURIComponent(slug), { headers: tokenHeaders(slug) }).then(function (c) {
      wrap.innerHTML = '';
      var opened = !c.is_sealed;

      wrap.appendChild(el('div', { class: 'capsule-hero' }, [
        el('div', { class: 'capsule-meta' }, [
          el('span', { class: 'chip ' + (opened ? 'open' : 'sealed'), text: opened ? t('capsule.opened') : t('capsule.sealed') }),
          el('span', { class: 'chip', text: categoryLabel(c.category) }),
          c.privacy === 'private' ? el('span', { class: 'chip', text: '\ud83d\udd12 ' + t('create.private') }) : null,
          rankChip(c.rank, c.observer_count)
        ]),
        el('h1', { text: c.title }),
        el('p', { class: 'muted', text: t('capsule.author') + ': ' + (c.owner_name || c.owner_handle || t('capsule.anon')) })
      ]));

      if (opened) {
        if (c.image_url) wrap.appendChild(el('img', { class: 'capsule-img', src: c.image_url, alt: '' }));
        wrap.appendChild(el('div', { class: 'capsule-content', html: bbcode(c.body || '') }));
      } else {
        wrap.appendChild(el('div', { class: 'sealed-box' }, [
          el('div', { class: 'sealed-icon', text: '\ud83d\udd12' }),
          el('h2', { text: t('capsule.sealedTitle') }),
          el('p', { class: 'muted', text: t('capsule.sealedText') }),
          el('div', { class: 'faint', text: t('capsule.opensIn') }),
          countdownNode(c.seconds_remaining)
        ]));
        if (c.can_manage && c.body) {
          wrap.appendChild(el('div', { class: 'card' }, [
            el('div', { class: 'faint', text: state.lang === 'ru' ? 'Видно только вам (автору):' : 'Visible to you as the author:' }),
            el('div', { class: 'capsule-content', html: bbcode(c.body) })
          ]));
        }
      }

      var info = el('div', { class: 'info-grid' });
      [[t('capsule.sealedAt'), fmtDate(c.sealed_at, true)],
       [opened ? t('capsule.openedAt') : t('capsule.openAt'), fmtDate(opened ? c.opened_at : c.open_at, true)],
       [t('capsule.views'), fmtNum(c.views)],
       [t('capsule.observers'), fmtNum(c.observer_count)]].forEach(function (r) {
        info.appendChild(el('div', { class: 'info-cell' }, [
          el('div', { class: 'k', text: r[0] }), el('div', { class: 'v', text: r[1] })
        ]));
      });
      wrap.appendChild(info);

      // Действия
      var actions = el('div', { class: 'row' }, [
        el('button', {
          class: 'btn subtle sm', text: t('create.copyLink'), onclick: function () {
            navigator.clipboard.writeText(location.origin + '/c/' + c.slug).then(function () { toast(t('capsule.copied')); });
          }
        })
      ]);
      if (c.can_manage && !opened) {
        actions.appendChild(el('button', {
          class: 'btn danger sm', text: t('capsule.delete'), onclick: function () {
            if (!confirm(t('capsule.confirmDelete'))) return;
            api('/capsules/' + c.slug, { method: 'DELETE', headers: tokenHeaders(c.slug) }).then(function () {
              forgetToken(c.slug);
              toast(t('capsule.deleted'));
              navigate('/');
            }).catch(function (err) { toast(err.message, true); });
          }
        }));
      }
      wrap.appendChild(actions);

      // Наблюдатели
      if (!opened) {
        var obsForm = el('form', { class: 'row' });
        var obsEmail = el('input', { type: 'email', required: true, placeholder: 'you@example.com' });
        obsForm.appendChild(obsEmail);
        obsForm.appendChild(el('button', { class: 'btn', type: 'submit', text: t('capsule.become') }));
        obsForm.addEventListener('submit', function (ev) {
          ev.preventDefault();
          api('/capsules/' + c.slug + '/observers', { method: 'POST', body: { email: obsEmail.value.trim() } })
            .then(function (res) {
              obsBox.innerHTML = '';
              obsBox.appendChild(el('h3', { text: t('capsule.observers') }));
              obsBox.appendChild(el('p', { class: 'muted', text: t('capsule.observing') }));
              obsBox.appendChild(rankChip(res.rank, res.observer_count));
            })
            .catch(function (err) { toast(err.message, true); });
        });
        var obsBox = el('div', { class: 'card' }, [
          el('h3', { text: t('capsule.become') }),
          el('p', { class: 'muted', text: t('capsule.becomeText') }),
          obsForm
        ]);
        wrap.appendChild(obsBox);
      }

      // Комментарии
      var comments = el('div', { class: 'card' }, [el('h3', { text: t('capsule.comments') })]);
      wrap.appendChild(comments);
      if (!opened) {
        comments.appendChild(el('p', { class: 'muted', text: t('capsule.commentsClosed') }));
      } else {
        var list = el('div');
        var form = el('form', { class: 'stack' });
        var who = el('input', { type: 'text', maxlength: '80', required: true, placeholder: t('capsule.yourName') });
        var text = el('textarea', { rows: '3', required: true, placeholder: t('capsule.commentPlaceholder') });
        form.appendChild(who);
        form.appendChild(text);
        form.appendChild(el('button', { class: 'btn sm', type: 'submit', text: t('capsule.send') }));
        form.addEventListener('submit', function (ev) {
          ev.preventDefault();
          api('/capsules/' + c.slug + '/comments', {
            method: 'POST', body: { author_name: who.value.trim(), body: text.value.trim() }
          }).then(function (cm) {
            text.value = '';
            list.insertBefore(commentNode(cm), list.firstChild);
          }).catch(function (err) { toast(err.message, true); });
        });
        comments.appendChild(form);
        comments.appendChild(list);
        api('/capsules/' + c.slug + '/comments').then(function (rows) {
          rows.forEach(function (cm) { list.appendChild(commentNode(cm)); });
        }).catch(function () {});
      }
    }).catch(function (err) {
      wrap.innerHTML = '';
      wrap.appendChild(emptyBlock(err.status === 404 ? t('capsule.notFound') : err.message));
    });
  }

  function commentNode(cm) {
    return el('div', { class: 'comment' }, [
      el('div', { class: 'who', text: cm.author_name }),
      el('div', { html: bbcode(cm.body) }),
      el('div', { class: 'when', text: fmtDate(cm.created_at, true) })
    ]);
  }

  // --- Страница: блог ------------------------------------------------------

  function blogCard(p) {
    return el('a', { class: 'blog-card', href: '/blog?post=' + p.slug, 'data-link': true }, [
      el('div', {
        class: 'thumb',
        style: p.image_path ? 'background-image:url(' + p.image_path + ')' : '',
        text: p.image_path ? '' : '\ud83d\udcf0'
      }),
      el('div', { class: 'body' }, [
        el('div', { class: 'faint', text: fmtDate(p.published_at) }),
        el('h3', { text: p.title }),
        el('p', { text: p.excerpt }),
        el('span', { class: 'chip accent', text: t('blog.read') })
      ])
    ]);
  }

  function pageBlog(root) {
    var wrap = el('div', { class: 'wrap section' });
    root.appendChild(wrap);
    var postSlug = state.route.query.post;

    if (postSlug) {
      wrap.appendChild(skeletonGrid(1));
      api('/blog/' + encodeURIComponent(postSlug)).then(function (p) {
        wrap.innerHTML = '';
        wrap.appendChild(el('a', { class: 'btn ghost sm', href: '/blog', 'data-link': true, text: '\u2190 ' + t('blog.title') }));
        wrap.appendChild(el('div', { class: 'capsule-hero' }, [
          el('div', { class: 'faint', text: fmtDate(p.published_at) }),
          el('h1', { text: p.title })
        ]));
        if (p.image_path) wrap.appendChild(el('img', { class: 'capsule-img', src: p.image_path, alt: '' }));
        wrap.appendChild(el('div', { class: 'capsule-content', html: bbcode(p.body || p.excerpt) }));
      }).catch(function (err) {
        wrap.innerHTML = '';
        wrap.appendChild(emptyBlock(err.message));
      });
      return;
    }

    wrap.appendChild(sectionHead(t('blog.title'), ''));
    var grid = el('div', { class: 'grid cols-3' });
    wrap.appendChild(grid);
    api('/blog').then(function (posts) {
      if (!posts.length) { grid.appendChild(emptyBlock(t('list.empty'))); return; }
      posts.forEach(function (p) { grid.appendChild(blogCard(p)); });
    }).catch(function (err) { grid.appendChild(emptyBlock(err.message)); });
  }

  // --- Страницы: about / faq / contact -------------------------------------

  function pageAbout(root) {
    var wrap = el('div', { class: 'wrap section' });
    root.appendChild(wrap);
    wrap.appendChild(sectionHead(t('about.title'), ''));
    var card = el('div', { class: 'card' });
    window.ABOUT_TEXT[state.lang].forEach(function (block) {
      card.appendChild(el('h3', { text: block[0] }));
      card.appendChild(el('p', { class: 'muted', text: withBrand(block[1]) }));
    });
    wrap.appendChild(card);

    var grid = el('div', { class: 'grid cols-4' });
    [['67%', state.lang === 'ru' ? 'Прогнозы на 1–2 года' : 'Predictions 1–2 years'],
     ['34%', state.lang === 'ru' ? 'Прогнозы на 5+ лет' : 'Predictions 5+ years'],
     ['78%', state.lang === 'ru' ? 'Спорт' : 'Sports'],
     ['41%', state.lang === 'ru' ? 'Экономика' : 'Economics']].forEach(function (s) {
      grid.appendChild(el('div', { class: 'stat' }, [
        el('div', { class: 'num', text: s[0] }), el('div', { class: 'lbl', text: s[1] })
      ]));
    });
    wrap.appendChild(el('div', { class: 'section' }, [
      sectionHead(state.lang === 'ru' ? 'Точность предсказаний' : 'Prediction accuracy', ''),
      grid
    ]));
  }

  function pageFaq(root) {
    var wrap = el('div', { class: 'wrap section' });
    root.appendChild(wrap);
    wrap.appendChild(sectionHead(t('faq.title'), ''));
    window.FAQ_ITEMS[state.lang].forEach(function (qa) {
      var answer = el('div', { class: 'faq-a hidden', text: withBrand(qa[1]) });
      var mark = el('span', { class: 'mk', text: '+' });
      var question = el('div', { class: 'faq-q' }, [el('span', { text: qa[0] }), mark]);
      question.addEventListener('click', function () {
        var hidden = answer.classList.toggle('hidden');
        mark.textContent = hidden ? '+' : '\u2212';
      });
      wrap.appendChild(el('div', { class: 'faq-item' }, [question, answer]));
    });
  }

  function pageContact(root) {
    var wrap = el('div', { class: 'wrap section' });
    root.appendChild(wrap);
    wrap.appendChild(sectionHead(t('contact.title'), ''));

    var card = el('div', { class: 'card' });
    wrap.appendChild(card);
    var form = el('form', { class: 'stack' });
    var inputs = {};
    [['name', 'contact.name', 'text'], ['email', 'auth.email', 'email'], ['subject', 'contact.subject', 'text']]
      .forEach(function (f) {
        inputs[f[0]] = el('input', { type: f[2], required: true });
        form.appendChild(el('div', { class: 'field' }, [el('label', { text: t(f[1]) }), inputs[f[0]]]));
      });
    inputs.body = el('textarea', { rows: '6', required: true });
    form.appendChild(el('div', { class: 'field' }, [el('label', { text: t('contact.message') }), inputs.body]));

    // Ловушка для ботов: настоящие люди её не заполняют.
    var honeypot = el('input', { type: 'text', name: 'website', autocomplete: 'off', tabindex: '-1', class: 'hidden' });
    form.appendChild(honeypot);

    var captchaId = null;
    var captchaLabel = el('label', { text: t('contact.captcha') });
    inputs.captcha = el('input', { type: 'number', required: true });
    form.appendChild(el('div', { class: 'field' }, [captchaLabel, inputs.captcha]));

    function loadCaptcha() {
      api('/captcha').then(function (c) {
        captchaId = c.captcha_id;
        captchaLabel.textContent = t('contact.captcha') + ': ' + c.question;
      }).catch(function () {});
    }
    loadCaptcha();

    var submitBtn = el('button', { class: 'btn', type: 'submit', text: t('contact.send') });
    form.appendChild(submitBtn);

    form.addEventListener('submit', function (ev) {
      ev.preventDefault();
      if (honeypot.value) return;
      submitBtn.disabled = true;
      api('/contact', {
        method: 'POST',
        body: {
          name: inputs.name.value.trim(),
          email: inputs.email.value.trim(),
          subject: inputs.subject.value.trim(),
          body: inputs.body.value.trim(),
          captcha_id: captchaId,
          captcha_answer: parseInt(inputs.captcha.value, 10)
        }
      }).then(function () {
        form.reset();
        toast(t('contact.sent'));
        loadCaptcha();
      }).catch(function (err) {
        toast(err.message, true);
        loadCaptcha();
      }).then(function () { submitBtn.disabled = false; });
    });

    card.appendChild(form);
  }

  function page404(root) {
    var wrap = el('div', { class: 'wrap section center' });
    root.appendChild(wrap);
    wrap.appendChild(emptyBlock('404 — ' + t('list.empty')));
    wrap.appendChild(el('a', { class: 'btn', href: '/', 'data-link': true, text: t('nav.home') }));
  }

  // --- Рендер --------------------------------------------------------------

  function render() {
    clearTimers();
    state.route = parseLocation();
    renderChrome();

    var root = document.getElementById('app');
    root.innerHTML = '';
    var name = state.route.name;

    if (name === 'home') pageHome(root);
    else if (name === 'create') pageCreate(root);
    else if (name === 'opened') pageList(root, 'opened');
    else if (name === 'upcoming') pageList(root, 'upcoming');
    else if (name === 'blog') pageBlog(root);
    else if (name === 'about') pageAbout(root);
    else if (name === 'faq') pageFaq(root);
    else if (name === 'contact') pageContact(root);
    else if (name === 'mine') pageMine(root);
    else if (name === 'capsule') pageCapsule(root, state.route.param);
    else page404(root);
  }

  // --- Старт ---------------------------------------------------------------

  document.querySelector('.lang-switch').addEventListener('click', function (ev) {
    var btn = ev.target.closest('button[data-lang]');
    if (!btn) return;
    state.lang = btn.dataset.lang;
    localStorage.setItem('tc_lang', state.lang);
    render();
  });

  api('/auth/me')
    .then(function (u) { state.user = u; })
    .catch(function () { state.user = null; })
    .then(render);
})();
