/* Draws the dashboard from dashboard.json.
   Drop this at the end of <body>. It replaces the demo content and wires the
   interactions itself, so it does not depend on any other script in the page. */
(function () {
  var ARROW = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M19 14v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5"/></svg>';
  var EXT = '<svg class="ext" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M19 14v5a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h5"/></svg>';

  function lamp(state) { return state && state !== 'ok' ? ' bad' : ''; }
  function esc(s) { return String(s || '').replace(/[&<>"]/g, function (c) { return ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]; }); }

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

    var st = d.status || {};
    var val = document.querySelector('.statusval');
    if (val) { val.textContent = st.label || ''; val.className = 'statusval' + (st.state && st.state !== 'ok' ? ' bad' : ''); }

    var brief = document.getElementById('briefline');
    if (brief && st.open_incidents) brief.innerHTML = '<b>' + (d.greeting || '') + '</b> ' + st.open_incidents + ' open incident.';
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
        card.innerHTML = '<button class="srcmain" data-src="' + esc(s.key) + '"><span class="lamp' + lamp(s.state) + '"></span><span class="snm">' + esc(s.name) + '</span></button>'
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
        return '<button class="cat" data-cat="' + esc(c.key) + '" role="tab"><span class="ct">' + esc(c.label) + '</span><b>' + (c.count || 0) + '</b></button>';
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

    /* history */
    var days = d.history && d.history.days ? d.history.days : [];
    var head = document.querySelectorAll('.statushead .secrange')[0];
    if (head) head.textContent = d.history.window + ' \u00b7 ' + d.history.summary;
    var hk = document.querySelector('.histband .kpis');
    var hb = document.querySelector('.histband');
    if (hk && hb) {
      hk.innerHTML = days.map(function (day, i) {
        return '<button class="cat hcat' + (i === 0 ? ' on' : '') + '" data-cat="h' + esc(day.date.replace(/\s+/g, '')) + '" role="tab"><span class="ct">' + esc(day.date) + '</span><b>' + day.items.length + '</b></button>';
      }).join('');
      hb.querySelectorAll('.catpanel').forEach(function (p) { p.remove(); });
      days.forEach(function (day, i) {
        var p = document.createElement('div');
        p.className = 'catpanel'; p.setAttribute('data-cat', 'h' + day.date.replace(/\s+/g, '')); p.hidden = i !== 0;
        p.innerHTML = day.items.map(function (it) {
          return '<div class="item"><span class="when">' + esc(day.date) + '</span><h2>' + esc(it.title) + '</h2>'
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

  fetch('dashboard.json', { cache: 'no-store' })
    .then(function (r) { return r.json(); })
    .then(render)
    .catch(function (e) { console.warn('dashboard.json not loaded:', e); });
})();
