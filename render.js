/* Draws the dashboard from dashboard.json.
   Drop this at the end of <body>. It replaces the demo content and wires the
   interactions itself, so it does not depend on any other script in the page. */
(function () {
  var ARROW = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M19 14v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5"/></svg>';
  var EXT = '<svg class="ext" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M19 14v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5"/></svg>';

  var ICON = {
    agency: '<svg class="cardicon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M3 21h18"/><path d="M5 21V6l7-3 7 3v15"/><path d="M9 10h1M14 10h1M9 14h1M14 14h1M9 18h1M14 18h1"/></svg>',
    client: '<svg class="cardicon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="3.5"/><path d="M4.5 20a7.5 7.5 0 0 1 15 0"/></svg>',
    'new': '<svg class="cardicon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6"/><path d="M10 21h4"/><path d="M12 3a6 6 0 0 0-3.5 10.9c.5.4.8 1 .8 1.6V16h5.4v-.5c0-.6.3-1.2.8-1.6A6 6 0 0 0 12 3z"/></svg>',
    calendar: '<svg class="cardicon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3.5" y="5" width="17" height="15.5" rx="2.5"/><path d="M8 3v4M16 3v4M3.5 10h17"/></svg>'
  };

  function lamp(state) { return state && state !== 'ok' ? ' bad' : ''; }
  function esc(s) { return String(s || '').replace(/[&<>"]/g, function (c) { return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]; }); }

  var LS_KEY = 'ab-snapshot';

  /* When something was collected, in the reader's own timezone. */
  function localTime(iso) {
    try {
      var t = new Date(iso);
      if (isNaN(t.getTime())) return '';
      var day = t.toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
      var clock = t.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', timeZoneName: 'short' });
      return day + ' at ' + clock;
    } catch (e) { return ''; }
  }

  function showBar(msg) {
    var b = document.getElementById('stalebar');
    if (!b) return;
    b.hidden = !msg;
    b.textContent = msg || '';
  }

  function row(item, cls) {
    var link = item.status_url
      ? '<a class="extlink" href="' + esc(item.status_url) + '" target="_blank" rel="noopener" aria-label="Open ' + esc(item.name) + '">' + ARROW + '</a>'
      : '';
    var children = item.children || [];
    if (!children.length) {
      return '<div class="growrow' + (cls ? ' ' + cls : '') + '"><i class="lamp' + lamp(item.state) + '"></i><span class="gn">' + esc(item.name) + '</span>' + link + '</div>';
    }
    var inner = children.map(function (c) { return row(c, ''); }).join('');
    if (cls === 'part') {
      var lis = children.map(function (c) {
        return '<li><i class="lamp' + lamp(c.state) + '"></i><span>' + esc(c.name) + '</span></li>';
      }).join('');
      return '<details class="grow part"><summary><i class="lamp' + lamp(item.state) + '"></i><span class="gn">' + esc(item.name) + '</span><span class="chev"></span></summary><ul class="glist">' + lis + '</ul></details>';
    }
    return '<details class="grow"><summary><i class="lamp' + lamp(item.state) + '"></i><span class="gn">' + esc(item.name) + '</span><span class="chev"></span></summary><div class="nested">' + inner + '</div></details>';
  }

  function render(d) {
    document.getElementById('today').textContent = d.date_label || '';
    var upd = document.getElementById('updated');
    if (upd) upd.textContent = d.generated_at ? 'Updated ' + localTime(d.generated_at) : '';
    try { localStorage.setItem(LS_KEY, JSON.stringify(d)); } catch (e) {}

    var st = d.status || {};
    var val = document.querySelector('.statusval');
    if (val) { val.textContent = st.label || ''; val.className = 'statusval' + (st.state && st.state !== 'ok' ? ' bad' : ''); }

    var brief = document.getElementById('briefline');
    var newToday = ((d.today && d.today.cards) || []).reduce(function (n, c) { return n + (c.count || 0); }, 0);
    if (brief && st.open_incidents) brief.innerHTML = '<b>' + (d.greeting || '') + '</b> ' + st.open_incidents + ' open incident' + (st.open_incidents === 1 ? '' : 's') + '.';
    else if (brief && newToday > 0) brief.innerHTML = '<b>' + (d.greeting || '') + '</b> ' + newToday + ' new today.';
    else if (brief) brief.innerHTML = '<b>' + (d.greeting || '') + '</b> Nothing new today.';

    /* stack */
    var grid = document.querySelector('.srcgrid');
    var band = document.querySelector('.pulseband');
    if (grid && band) {
      grid.innerHTML = '';
      band.querySelectorAll('.srcpanel').forEach(function (p) { p.remove(); });
      (d.sources || []).forEach(function (s) {
        var card = document.createElement('div');
        card.className = 'src';
        card.innerHTML = '<button class="srcmain" data-src="' + esc(s.key) + '">'
          + (s.logo ? '<img class="slogo" src="' + esc(s.logo) + '" alt="">' : '<span class="lamp' + lamp(s.state) + '"></span>')
          + '<span class="snm">' + esc(s.name) + '</span>'
          + (s.logo ? '<span class="lamp' + lamp(s.state) + ' slamp"></span>' : '')
          + '</button>'
          + '<a class="srclink" href="' + esc(s.status_url) + '" target="_blank" rel="noopener" aria-label="Open ' + esc(s.name) + '">' + ARROW + '</a>';
        grid.appendChild(card);

        var panel = document.createElement('div');
        panel.className = 'srcpanel';
        panel.setAttribute('data-src', s.key);
        panel.hidden = true;
        panel.innerHTML = row({ name: s.self || s.name, state: s.state, status_url: s.status_url }, '')
          + (s.children || []).map(function (c) { return row(c, c.kind || (c.external ? '' : 'part')); }).join('');
        band.appendChild(panel);
      });
    }

    /* today */
    var todayCards = d.today && d.today.cards ? d.today.cards : [];
    var kpis = document.querySelector('.col-main .kpis');
    var colMain = document.querySelector('.col-main');
    if (kpis && colMain) {
      kpis.innerHTML = todayCards.map(function (c) {
        return '<button class="cat" data-cat="' + esc(c.key) + '" role="tab">'
          + '<span class="ct">' + (ICON[c.key] || '') + esc(c.label) + '</span><b>' + (c.count || 0) + '</b></button>';
      }).join('');
      colMain.querySelectorAll('.catpanel').forEach(function (p) { p.remove(); });
      todayCards.forEach(function (c) {
        var p = document.createElement('div');
        p.className = 'catpanel'; p.setAttribute('data-cat', c.key); p.hidden = true;
        p.innerHTML = (c.items && c.items.length)
          ? c.items.map(itemHtml).join('')
          : '<p class="empty">Nothing new today.</p>';
        colMain.appendChild(p);
      });
    }


    /* AI news: one card per vendor, same pattern as history */
    var news = d.news && d.news.items ? d.news.items : [];
    var nb = document.getElementById('newsband');
    var nw = document.getElementById('newswin');
    if (nw && d.news) {
      var total = news.length;
      nw.textContent = (d.news.window || 'Last 7 days') + ' \u00b7 ' + total
        + (total === 1 ? ' release' : ' releases');
    }
    if (nb) {
      var vendors = (d.news && d.news.vendors) ? d.news.vendors.slice() : [];
      news.forEach(function (n) {
        if (!vendors.some(function (v) { return v.key === n.vendor; })) {
          vendors.push({ key: n.vendor, label: n.vendor, lab: "" });
        }
      });

      nb.innerHTML = '<div class="kpis hkpis">' + vendors.map(function (v) {
        var n = news.filter(function (x) { return x.vendor === v.key; }).length;
        return '<button class="cat hcat news" data-cat="nv' + esc(v.key) + '" role="tab">'
          + '<b>' + n + '</b>'
          + '<span class="nrow"><img class="vlogo" src="logos/' + esc(v.key) + '.png" alt="" loading="lazy">'
          + '<span class="nstack"><span class="ct">' + esc(v.label) + '</span>'
          + (v.lab ? '<span class="cl">' + esc(v.lab) + '</span>' : '')
          + '</span></span></button>';
      }).join('') + '</div>';

      vendors.forEach(function (v) {
        var rows = news.filter(function (x) { return x.vendor === v.key; });
        var p = document.createElement('div');
        p.className = 'catpanel';
        p.setAttribute('data-cat', 'nv' + v.key);
        p.hidden = true;
        p.innerHTML = rows.length ? rows.map(function (n) {
          return '<div class="item">'
            + (n.date ? '<span class="when">' + esc(n.date) + '</span>' : '')
            + '<h2>' + esc(n.title) + '</h2>'
            + (n.what ? '<p class="preview">' + esc(n.what) + '</p>' : '')
            + '<a class="srcdoc" href="' + esc(n.url) + '" target="_blank" rel="noopener"><span>Read more</span>' + EXT + '</a></div>';
        }).join('') : '<p class="empty">Nothing from ' + esc(v.label) + ' in the ' + esc((d.news.window || 'Last 7 days').toLowerCase()) + '.</p>';
        nb.appendChild(p);
      });
    }

    /* history */
    var days = d.history && d.history.days ? d.history.days : [];
    var head = document.getElementById('histwin');
    if (head) head.textContent = d.history.window + ' \u00b7 ' + d.history.summary;
    var hb = document.getElementById('histband');
    var hk = hb ? hb.querySelector('.kpis') : null;
    if (hk && hb) {
      hk.innerHTML = days.map(function (day, i) {
        return '<button class="cat hcat" data-cat="h' + esc(day.date.replace(/\s+/g, '')) + '" role="tab">'
          + '<span class="ct">' + ICON.calendar + esc(day.date) + '</span><b>' + day.items.length + '</b></button>';
      }).join('');
      hb.querySelectorAll('.catpanel').forEach(function (p) { p.remove(); });
      days.forEach(function (day, i) {
        var p = document.createElement('div');
        p.className = 'catpanel'; p.setAttribute('data-cat', 'h' + day.date.replace(/\s+/g, '')); p.hidden = true;
        p.innerHTML = day.items.map(function (it) {
          return '<div class="item"><span class="when">' + esc(day.date) + ' \u00b7 HighLevel</span><h2>' + esc(it.title) + '</h2>'
            + (it.what ? '<p>' + esc(it.what) + '</p>' : '')
            + (it.why ? '<p class="benefit">' + esc(it.why) + '</p>' : '')
            + '<a class="srcdoc" href="' + esc(it.source) + '" target="_blank" rel="noopener"><span>Read more</span>' + EXT + '</a></div>';
        }).join('');
        hb.appendChild(p);
      });
    }

    bind();
  }

  function itemHtml(it) {
    return '<div class="item"><span class="when">' + esc(it.date || '') + '</span><h2>' + esc(it.title) + '</h2>'
      + (it.what ? '<p>' + esc(it.what) + '</p>' : '')
      + (it.why ? '<p class="benefit">' + esc(it.why) + '</p>' : '')
      + '<a class="srcdoc" href="' + esc(it.source) + '" target="_blank" rel="noopener"><span>Read more</span>' + EXT + '</a></div>';
  }

  function bind() {
    document.querySelectorAll('.srcmain[data-src]').forEach(function (b) {
      b.addEventListener('click', function () {
        var panel = document.querySelector('.srcpanel[data-src="' + b.dataset.src + '"]');
        var open = panel && !panel.hidden;
        document.querySelectorAll('.srcpanel').forEach(function (p) { p.hidden = true; });
        document.querySelectorAll('.srcmain').forEach(function (x) { x.parentElement.classList.remove('on'); });
        if (!open && panel) { panel.hidden = false; b.parentElement.classList.add('on'); }
      });
    });
    [['.col-main .cat', '.col-main .catpanel'], ['.histband .hcat', '.histband .catpanel']].forEach(function (pair) {
      var cards = document.querySelectorAll(pair[0]);
      var panels = document.querySelectorAll(pair[1]);
      cards.forEach(function (c) {
        c.addEventListener('click', function () {
          var wasOpen = c.classList.contains('on');
          cards.forEach(function (x) { x.classList.remove('on'); });
          panels.forEach(function (p) { p.hidden = true; });
          if (!wasOpen) {
            c.classList.add('on');
            panels.forEach(function (p) { p.hidden = p.dataset.cat !== c.dataset.cat; });
          }
        });
      });
    });
    document.querySelectorAll('.extlink').forEach(function (a) {
      a.addEventListener('click', function (e) { e.stopPropagation(); });
    });
  }

  fetch('dashboard.json?t=' + Date.now(), { cache: 'no-store' })
    .then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    })
    .then(function (d) {
      render(d);
      showBar('');
      /* generated_at only moves when the content changes, so an old timestamp on
         a quiet day is normal. What matters is whether this is today's snapshot. */
      var nowD = new Date();
      var todayLabel = nowD.toLocaleDateString('en-US', { weekday: 'short' })
        + ' ' + nowD.getDate() + ' ' + nowD.toLocaleDateString('en-US', { month: 'short' });
      var age = (Date.now() - new Date(d.generated_at).getTime()) / 36e5;
      if (d.date_label && d.date_label !== todayLabel) {
        showBar('This is the snapshot from ' + d.date_label + '. Today has not been collected yet.');
      } else if (isFinite(age) && age > 26) {
        showBar('This snapshot is more than a day old. Last updated ' + localTime(d.generated_at) + '.');
      }
    })
    .catch(function (e) {
      console.warn('dashboard.json not loaded:', e);
      var cached = null;
      try { cached = JSON.parse(localStorage.getItem(LS_KEY) || 'null'); } catch (err) {}
      if (cached && cached.generated_at) {
        render(cached);
        showBar('Live data is unavailable right now. This is the last snapshot, from '
                + localTime(cached.generated_at) + '.');
        return;
      }
      var sv = document.querySelector('.statusval');
      if (sv) { sv.textContent = 'Unavailable'; sv.className = 'statusval bad'; }
      var brief = document.getElementById('briefline');
      if (brief) brief.innerHTML = '<b>Heads up.</b> Live status cannot be loaded right now.';
      ['.col-main', '.pulseband', '#histband', '#newsband'].forEach(function (sel) {
        var el = document.querySelector(sel);
        if (el) el.hidden = true;
      });
      /* their headings carry a summary line that would otherwise look current */
      ['histwin', 'newswin'].forEach(function (id) {
        var el = document.getElementById(id);
        if (el && el.parentElement) {
          el.parentElement.hidden = true;
          el.parentElement.style.display = 'none'; /* [hidden] loses to display:flex */
        }
      });
      showBar('Dashboard data could not be loaded, so nothing here is current.');
    });
})();
