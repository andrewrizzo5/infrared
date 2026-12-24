(() => {
'use strict';
const $ = id => document.getElementById(id);
const KINDS = {sku:['SKUs','SKU'], model:['Models','model'], collab:['Collaborators','collaborator'], brand:['Brands','brand']};
const RANGES = {'24h':['Today','in the last 24 hours'], '7d':['7 days','in the last 7 days'], '30d':['30 days','in the last 30 days'], '12m':['12 months','in the last 12 months']};
const CHANGE = {'24h':'than the 6 days before', '7d':'than the week before', '30d':'than the 4 weeks before', '12m':'in the last 13 weeks than the 13 before'};
// Once a chart is older than this many hours, it is named by its real date instead of "today" or "last".
const FRESH = {'24h':36, '7d':36, '30d':120, '12m':504};
const DASH = ['', '', '7 4', '2 4'], PAGE = 20, MAX = 4;
const S = {kind:'sku', t:'7d', r:'WW', q:''};
let D, byId, picked = [], focus = null, shown = PAGE, why = '';
const files = {};

const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const svgEl = markup => { const t = document.createElement('template'); t.innerHTML = markup; return t.content.firstChild; };
const plain = s => s.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z0-9\u0080-\uffff]+/g, ' ').trim();
const isMonth = t => /^\d{4}-\d\d$/.test(t);
const monthName = m => new Date(m + '-15T00:00Z').toLocaleDateString('en-US', {month:'long', year:'numeric', timeZone:'UTC'});
const num = v => v >= 10 ? Math.round(v) : v.toFixed(1);
const info = r => r === 'WW' ? {n:'Worldwide', t:'world'} : D.places[r];
const isCountry = r => info(r) && info(r).t === 'country';
const country = r => isCountry(r) ? r : (info(r) || {}).in;
const label = r => { const p = info(r); return !p ? r : p.in && D.places[p.in] ? `${p.n}, ${D.places[p.in].n}` : p.n; };
const sentence = s => s[0].toUpperCase() + s.slice(1);
const inPlace = r => r === 'WW' ? 'worldwide' : 'in ' + label(r);
const TYPE = {country:'country', region:'state or region', dma:'metro area', city:'city', world:''};

function scores(kind = S.kind, t = S.t, r = S.r) {
  const set = isMonth(t) ? (r === 'WW' ? D.months[t] : null) : (D.scores[t] || {})[r];
  return set && set[kind] || null;
}
// When a chart was collected. States and metro areas are collected country by country.
const madeAt = (t = S.t, k = S.kind, r = S.r) => ((D.asof || {})[r !== 'WW' && !isCountry(r) ? country(r) : isMonth(t) ? '12m' : t === '24h' ? '7d' : t] || {})[k];
const old = (t, at) => at && Date.now() / 1000 - at > FRESH[t] * 3600;
const onDay = at => new Date(at * 1000).toLocaleDateString('en-US', {month:'short', day:'numeric'});
const span = (t, at) => old(t, at) ? RANGES[t][1].replace('last ', '') + ' to ' + onDay(at) : RANGES[t][1];
// Below 1 out of 100 the order is rounding noise, so those are not ranked.
// Models are exact shoes, so there are far more of them and their scores run smaller.
const ranked = s => Object.entries(s || {}).filter(([i, v]) => byId[i] && v >= (byId[i].kind === 'model' ? .2 : 1)).sort((a, b) => b[1] - a[1]);

// ---- state, kept in the address so any view can be shared
function readHash() {
  const p = new URLSearchParams(location.hash.slice(1));
  if (!p.has('show')) return false;
  S.kind = KINDS[p.get('show')] ? p.get('show') : 'sku';
  S.r = p.get('in') && D.places[p.get('in')] ? p.get('in') : 'WW';
  S.t = RANGES[p.get('time')] || D.months[p.get('time')] ? p.get('time') : '7d';
  return true;
}
const hash = () => '#' + new URLSearchParams({show:S.kind, time:S.t, in:S.r});
async function go(change, reason = '') {
  const enter = !$('cover').hidden;
  if (change.kind && change.kind !== S.kind) { picked = []; focus = null; S.q = $('find').value = ''; }
  Object.assign(S, change);
  why = reason; shown = PAGE;
  await show();
  if (location.hash !== hash()) history[enter ? 'pushState' : 'replaceState'](null, '', hash());
  if (enter) scrollTo(0, 0);
}
async function loadPlace(r) {
  const c = country(r);
  if (r === 'WW' || isCountry(r) || !c) return;
  files[c] = files[c] || fetch(`data/places/${c}.json`).then(x => x.ok ? x.json() : {}).catch(() => ({}));
  const set = (await files[c])[r];
  if (set) (D.scores['30d'] = D.scores['30d'] || {})[r] = set;
}
// Never guess: if a place or period has no ranking, step to the closest one that does and say so.
function settle() {
  const asked = S.r;
  let notes = why ? [why] : [];
  const first = r => ['7d', '30d', '12m', '24h'].find(t => scores(S.kind, t, r));
  while (S.r !== 'WW' && !first(S.r)) {
    S.r = isCountry(S.r) ? 'WW' : country(S.r) || 'WW';
  }
  if (S.r !== asked) notes = [`We don't have enough ${KINDS[S.kind][1]} searches to rank ${label(asked)} yet. Showing ${S.r === 'WW' ? 'the whole world' : label(S.r)}.`];
  const t = first(S.r);
  if (!scores() && t) {
    if (!notes.length || scores(S.kind, S.t, 'WW')) notes.push(`${isMonth(S.t) ? monthName(S.t) : RANGES[S.t][0]} isn't available ${inPlace(S.r)}. Showing ${RANGES[t][0].toLowerCase()}.`);
    S.t = t;
  }
  $('note').textContent = notes.join(' ');
}

// ---- type any place
async function lookUp(text) {
  const u = 'https://geocoding-api.open-meteo.com/v1/search?' + new URLSearchParams({name:text, count:6, language:'en', format:'json'});
  const r = await fetch(u); if (!r.ok) throw new Error(r.status);
  return ((await r.json()).results || []).filter(x => x.country_code);
}
// The smallest area we hold that contains a looked-up place.
function closest(g) {
  const local = Object.entries(D.places).filter(([, p]) => p.in === g.country_code), name = plain(g.name);
  const region = local.find(([, p]) => p.t === 'region' && g.admin1 && plain(p.n) === plain(g.admin1));
  const abbr = region && region[0].split('-')[1];
  const hit = local.find(([, p]) => p.t === 'city' && plain(p.n) === name && Math.abs(p.lat - g.latitude) < .6 && Math.abs(p.lng - g.longitude) < .6)
    || local.find(([, p]) => p.t === 'dma' && (' ' + plain(p.n) + ' ').includes(' ' + name + ' ') && abbr && new RegExp(`\\b${abbr}\\b`).test(p.n))
    || region;
  return hit ? hit[0] : D.places[g.country_code] ? g.country_code : 'WW';
}
const ALIAS = {us:'united states', usa:'united states', america:'united states', uk:'united kingdom', britain:'united kingdom', uae:'united arab emirates', holland:'netherlands', global:'worldwide', everywhere:'worldwide'};
function known(text, n = 7) {
  const q = ALIAS[plain(text)] || plain(text); if (!q) return [];
  const order = {country:0, region:1, city:2, dma:3};
  return [['WW', {n:'Worldwide', t:'world'}], ...Object.entries(D.places)]
    .map(([id, p]) => { const name = plain(p.n), full = plain(label(id)); return {id, p, s:name === q || full === q ? 0 : name.startsWith(q) ? 1 : (' ' + full).includes(' ' + q) ? 2 : q === 'world' && id === 'WW' ? 0 : 9}; })
    .filter(x => x.s < 9).sort((a, b) => a.s - b.s || (order[a.p.t] ?? -1) - (order[b.p.t] ?? -1) || a.p.n.length - b.p.n.length).slice(0, n);
}
function placeBox(input, pick) {
  const list = el('div', {className:'options', hidden:true, id:input.id + 'List'}); list.setAttribute('role', 'listbox');
  input.after(list);
  for (const [k, v] of Object.entries({role:'combobox', 'aria-autocomplete':'list', 'aria-expanded':'false', 'aria-controls':list.id})) input.setAttribute(k, v);
  let opts = [], at = -1, turn = 0, timer, busy = null;
  const close = () => { list.hidden = true; input.setAttribute('aria-expanded', 'false'); input.removeAttribute('aria-activedescendant'); };
  const mark = n => { at = n; [...list.querySelectorAll('[role=option]')].forEach((o, i) => { o.setAttribute('aria-selected', i === n); if (i === n) { input.setAttribute('aria-activedescendant', o.id); o.scrollIntoView({block:'nearest'}); } }); };
  const draw = (message = '') => {
    list.replaceChildren(...opts.map((o, i) => { const d = el('div', {id:`${list.id}${i}`, onpointerdown:e => { e.preventDefault(); choose(o); }}, el('span', {textContent:o.name}), el('small', {textContent:o.kind})); d.setAttribute('role', 'option'); return d; }), ...(message ? [el('p', {textContent:message})] : []));
    list.hidden = !opts.length && !message; input.setAttribute('aria-expanded', !list.hidden); mark(opts.length ? 0 : -1);
  };
  const choose = o => { turn++; clearTimeout(timer); close(); input.blur(); pick(o.id, o.why || ''); };
  const search = async () => {
    const text = input.value.trim(), mine = ++turn;
    opts = text ? known(text).map(x => ({id:x.id, name:label(x.id), kind:TYPE[x.p.t] || '', sure:!x.s})) : [{id:'WW', name:'Worldwide', kind:''}];
    draw(text.length > 1 && !opts.length ? 'Searching…' : '');
    if (text.length < 2) return;
    clearTimeout(timer);
    await new Promise(r => timer = setTimeout(r, 300));
    if (mine !== turn) return;
    let failed = false;
    const found = await lookUp(text.split(',')[0]).catch(() => { failed = true; return []; });
    if (mine !== turn) return;
    const rest = plain(text.split(',').slice(1).join(' ')), asked = plain(text.split(',')[0]), exactly = [];
    for (const g of found) {
      const name = [g.name, g.admin1, g.country].filter((x, i, a) => x && x !== a[i - 1]).join(', ');
      if (rest && !plain(name).includes(rest)) continue;
      const id = closest(g), exact = id !== 'WW' && plain(info(id).n) === plain(g.name);
      if (opts.some(o => o.name === name || exact && o.id === id) || opts.length >= 10) continue;
      const inside = id !== 'WW' && info(id).t === 'dma' && plain(info(id).n).includes(plain(g.name));
      (plain(g.name) === asked ? exactly : opts).push({id, name, kind:'', why:exact || inside ? '' : `Google doesn't give shoe rankings for ${g.name} on its own. Showing ${id === 'WW' ? 'the whole world' : label(id)}, the closest area we have.`});
    }
    // A city with exactly this name beats a district that merely starts with it.
    opts = [...opts.filter(o => o.sure), ...exactly, ...opts.filter(o => !o.sure)];
    if (!list.hidden || document.activeElement === input) draw(opts.length ? '' : failed ? 'Place search is unavailable right now. Try a country name.' : 'No place by that name. Check the spelling.');
  };
  // Return pressed before the lookup finished: wait for it unless the choice is already certain.
  const settleOn = async () => {
    if (busy && !(opts[at] && opts[at].sure) && at < 1) await busy;
    if (opts[at] && input.value.trim()) choose(opts[at]); else if (!input.value.trim()) pick('WW', '');
  };
  input.oninput = () => { const mine = busy = search().finally(() => { if (busy === mine) busy = null; }); };
  input.onfocus = () => { input.select(); if (!input.value) search(); };
  input.onblur = () => setTimeout(() => { close(); if (input.id === 'place') input.value = label(S.r); }, 120);
  input.onkeydown = e => {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); if (opts.length) mark((at + (e.key === 'ArrowDown' ? 1 : -1) + opts.length) % opts.length); }
    else if (e.key === 'Enter') { e.preventDefault(); settleOn(); }
    else if (e.key === 'Escape') close();
  };
  return settleOn;
}

// ---- charts
function drawControls() {
  $('kinds').replaceChildren(...Object.entries(KINDS).map(([k, [text]]) => { const b = el('button', {textContent:text, onclick:() => go({kind:k})}); b.setAttribute('aria-pressed', k === S.kind); return b; }));
  $('ranges').replaceChildren(...Object.entries(RANGES).map(([t, [text]]) => { const at = madeAt(t), b = el('button', {textContent:t === '24h' && scores(S.kind, t) && old(t, at) ? onDay(at) : text, disabled:!scores(S.kind, t), onclick:() => go({t})}); if (b.disabled) b.title = `Not available ${inPlace(S.r)}`; b.setAttribute('aria-pressed', t === S.t); return b; }));
  $('month').value = isMonth(S.t) ? S.t : '';
  if (document.activeElement !== $('place')) $('place').value = label(S.r);
}
function movement(id) {
  if (S.r !== 'WW') { const n = ranked(scores(S.kind, S.t, 'WW')).findIndex(x => x[0] === id) + 1; return n ? `#${n} in the world` : ''; }
  const p = isMonth(S.t) ? undefined : (D.change[S.t] || {})[id];
  return p === undefined ? '' : p > 4 ? `up ${p.toLocaleString('en-US')}%` : p < -4 ? `down ${-p}%` : 'steady';
}
const under = i => i.kind === 'sku' ? i.codes.join(' / ') : i.kind === 'model' ? i.brand : '';

function drawList() {
  const rows = ranked(scores()).map(([id, v], n) => ({id, v, n:n + 1})), q = plain(S.q);
  const hits = q ? rows.filter(x => { const i = byId[x.id], hay = plain([i.name, i.brand, i.query, ...(i.codes || [])].join(' ')); return q.split(' ').every(w => hay.includes(w)); }) : rows;
  $('list').replaceChildren(...hits.slice(0, shown).map(x => {
    const i = byId[x.id], move = movement(x.id);
    const b = el('button', {className:'row', onclick:() => pick(x.id)},
      el('span', {className:'n', textContent:x.n}), el('span', {className:'w'}, el('b', {textContent:i.name}), ...(under(i) ? [el('small', {textContent:under(i)})] : [])),
      el('span', {className:'s'}, el('strong', {textContent:num(x.v)}), ...(move ? [el('small', {textContent:move})] : [])));
    b.style.setProperty('--v', x.v + '%'); b.setAttribute('aria-pressed', picked.includes(x.id)); b.title = 'Show on the trend chart';
    return el('li', {}, b);
  }));
  $('list').hidden = !hits.length; $('empty').hidden = !!hits.length;
  $('empty').textContent = q ? `Nothing in this chart matches “${S.q}”. It may have too few searches to rank.` : 'This chart has not been collected yet. Check back soon.';
  $('more').hidden = hits.length <= shown; $('more').textContent = `Show all ${hits.length}`;
  $('headline').textContent = `Most searched ${KINDS[S.kind][0] === 'SKUs' ? 'SKUs' : KINDS[S.kind][0].toLowerCase()} ${isMonth(S.t) ? 'in ' + monthName(S.t) : span(S.t, madeAt())}, ${S.r === 'WW' ? 'worldwide' : label(S.r)}`;
}
function pick(id) {
  if (picked.includes(id)) picked = picked.filter(x => x !== id);
  else { if (picked.length >= MAX) picked.shift(); picked.push(id); }
  focus = picked.includes(id) ? id : picked[picked.length - 1] || null;
  const at = document.activeElement && [...$('list').querySelectorAll('button')].indexOf(document.activeElement);
  drawList(); drawTrend(); drawDetail();
  if (at >= 0 && $('list').querySelectorAll('button')[at]) $('list').querySelectorAll('button')[at].focus({preventScroll:true});
}
const stroke = id => { const n = picked.indexOf(id); return `stroke="var(--l${n + 1})" stroke-width="3" stroke-dasharray="${DASH[n]}"`; };

function drawTrend() {
  const key = isMonth(S.t) ? '12m' : S.t === '24h' ? '7d' : S.t;
  const times = (D.times[key] || {})[S.kind] || [], all = D.series[key] || {};
  const ids = picked.filter(i => all[i] && all[i].length === times.length);
  $('trendSub').textContent = `${sentence(span(key, madeAt(key, S.kind, 'WW')))}. Pick up to ${MAX} rows to compare.`;
  $('legend').replaceChildren(...picked.map(id => el('button', {title:'Remove from chart', onclick:() => pick(id)}, svgEl(`<svg width="26" height="6"><line x2="26" y1="3" y2="3" ${stroke(id)}/></svg>`), el('span', {textContent:byId[id].name + (ids.includes(id) ? '' : ' (no trend data)')}))));
  $('chart').replaceChildren();
  if (!ids.length || times.length < 2) return;
  const W = 400, H = 230, L = 28, B = 22, T = 8, top = Math.max(...ids.flatMap(i => all[i])) || 1;
  const x = n => L + (W - L) * n / (times.length - 1), y = v => T + (H - T - B) * (1 - v / top);
  const day = (t, full) => new Date(t * 1000).toLocaleDateString('en-US', key === '12m' && !full ? {month:'short', year:'numeric', timeZone:'UTC'} : {month:'short', day:'numeric', timeZone:'UTC'});
  const svg = svgEl(`<svg viewBox="0 0 ${W} ${H}" role="img">` +
    [0, 50, 100].map(v => { const h = y(v * top / 100); return `<line x1="${L}" x2="${W}" y1="${h}" y2="${h}" stroke="var(--grey)"/><text x="${L - 6}" y="${h + 4}" text-anchor="end">${v}</text>`; }).join('') +
    [0, Math.floor((times.length - 1) / 2), times.length - 1].map((n, k) => `<text x="${x(n)}" y="${H - 4}" text-anchor="${['start', 'middle', 'end'][k]}">${day(times[n])}</text>`).join('') +
    ids.map(i => `<polyline fill="none" ${stroke(i)} points="${all[i].map((v, n) => x(n).toFixed(1) + ',' + y(v).toFixed(1)).join(' ')}"/>`).join('') +
    `<line class="cross" y1="${T}" y2="${H - B}" stroke="var(--ink)" visibility="hidden"/></svg>`);
  svg.setAttribute('aria-label', 'Worldwide search trend for ' + ids.map(i => byId[i].name).join(', '));
  const cross = svg.querySelector('.cross'), tip = $('tip');
  svg.onpointermove = e => {
    const r = svg.getBoundingClientRect(), n = Math.max(0, Math.min(times.length - 1, Math.round(((e.clientX - r.left) / r.width * W - L) / (W - L) * (times.length - 1))));
    for (const [k, v] of [['x1', x(n)], ['x2', x(n)], ['visibility', 'visible']]) cross.setAttribute(k, v);
    tip.replaceChildren(el('span', {textContent:(key === '12m' ? 'Week of ' : '') + day(times[n], true) + (key === '7d' ? ', ' + new Date(times[n] * 1000).toLocaleTimeString('en-US', {hour:'numeric', timeZone:'UTC'}) + ' UTC' : '')}),
      ...ids.slice().sort((a, b) => all[b][n] - all[a][n]).map(i => el('div', {}, el('span', {textContent:byId[i].name}), el('b', {textContent:num(100 * all[i][n] / top)}))));
    tip.hidden = false;
    tip.style.left = Math.max(8, Math.min(innerWidth - tip.offsetWidth - 8, e.clientX + 14)) + 'px'; tip.style.top = Math.max(8, e.clientY - tip.offsetHeight - 12) + 'px';
  };
  svg.onpointerleave = () => { tip.hidden = true; cross.setAttribute('visibility', 'hidden'); };
  $('chart').append(svg);
}

function drawDetail() {
  const box = $('detail'); box.replaceChildren(); if (!focus) return;
  const i = byId[focus], t = isMonth(S.t) ? '12m' : S.t === '24h' ? '7d' : S.t, out = [];
  box.append(el('h3', {textContent:i.name}));
  if (i.kind === 'sku') box.append(el('p', {textContent:`Style code${i.codes.length > 1 ? 's' : ''}: ${i.codes.join(', ')}`}));
  if (i.proof) box.append(el('p', {}, 'Latest reported collab: ', el('a', {href:i.link, target:'_blank', rel:'noopener', textContent:i.proof.replace(/^\S+ /, '')})));
  const said = i.query.split(' '), left = [...new Set(said.filter(w => w[0] === '-').map(w => w.slice(1)))];
  const ways = said.filter(w => w[0] !== '-').join(' ').split(' + ');
  box.append(el('p', {textContent:`Counts searches for ${ways.join(', ')}${left.length ? ', leaving out ones that mention ' + left.join(', ') : ''}.`}));
  for (const [r, kinds] of Object.entries(D.scores[t] || {})) {
    if (!isCountry(r) || !kinds[i.kind]) continue;
    const list = ranked(kinds[i.kind]), n = list.findIndex(x => x[0] === focus); if (n >= 0) out.push({r, n:n + 1, of:list.length});
  }
  out.sort((a, b) => a.n - b.n || b.of - a.of);
  if (out.length) box.append(el('p', {}, el('strong', {textContent:'Ranks highest in'})), el('ol', {className:'places'}, ...out.slice(0, 8).map(o => el('li', {}, el('button', {onclick:() => go({r:o.r})}, el('span', {textContent:label(o.r)}), el('b', {textContent:'#' + o.n}))))));
}

function drawRising() {
  const base = S.r === 'WW' ? 'WW' : country(S.r), has = D.rising[base], r = has || D.rising.WW;
  if (!r) { $('hotSub').textContent = 'Rising searches have not been collected yet.'; $('rising').replaceChildren(); return; }
  $('hotSub').textContent = `The fastest-growing searches ${has ? inPlace(base) : 'worldwide'} over ${r.window === '7d' ? '7' : '30'} days, with every wording of the same shoe pooled. Google calls growth above 5,000% a breakout.`;
  $('rising').replaceChildren(...r.rising.slice(0, 20).map(x => el('li', {}, el('b', {textContent:x.name}), el('strong', {textContent:x.pct === null ? 'Breakout' : '+' + x.pct.toLocaleString('en-US') + '%'}),
    ...(x.q.length > 1 || x.q[0] !== x.name ? [el('small', {textContent:'People typed: ' + x.q.slice(0, 3).join('; ') + (x.q.length > 3 ? `; and ${x.q.length - 3} more` : '')})] : []))));
}
function drawCountries() {
  const t = isMonth(S.t) ? '12m' : S.t === '24h' ? '7d' : S.t;
  $('mapSub').textContent = `${sentence(span(t, D.updated[t]))}. A dash means too few searches to rank.`;
  const codes = Object.keys(D.scores[t] || {}).filter(isCountry).sort((a, b) => label(a).localeCompare(label(b)));
  $('countries').tBodies[0].replaceChildren(...codes.map(c => el('tr', {}, el('td', {}, el('button', {textContent:label(c), onclick:() => { go({r:c}); scrollTo(0, 0); }})),
    ...Object.keys(KINDS).map(k => { const a = ranked(D.scores[t][c][k])[0]; return el('td', {textContent:a ? byId[a[0]].name : '–'}); }))));
}

async function show() {
  $('cover').hidden = true; $('tool').hidden = false;
  await loadPlace(S.r);
  settle(); drawControls();
  const at = madeAt(); $('updated').textContent = at ? `Updated ${ago(at)}` : '';
  if (!picked.length) { picked = ranked(scores()).slice(0, 3).map(x => x[0]); focus = picked[0] || null; }
  drawList(); drawTrend(); drawDetail(); drawRising(); drawCountries();
}
function cover() {
  $('tool').hidden = true; $('cover').hidden = false;
  $('leaders').replaceChildren(...Object.entries(KINDS).map(([k, [, one]]) => { const t = D.scores['7d']?.WW?.[k] ? '7d' : '30d', a = ranked(scores(k, t, 'WW'))[0];
    return el('button', {onclick:() => go({kind:k, t, r:'WW'})}, el('span', {textContent:a ? `Top ${one} ${old(t, madeAt(t, k, 'WW')) ? span(t, madeAt(t, k, 'WW')) : t === '7d' ? 'this week' : 'this month'}` : KINDS[k][0]}), el('b', {textContent:a ? byId[a[0]].name : 'Coming soon'})); }));
}
function csv() {
  const cell = v => { v = String(v); if (/^[=+\-@]/.test(v)) v = "'" + v; return /[",\n]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v; };
  const rows = [['rank', 'name', 'style_codes', 'search_index', 'type', 'period', 'place', 'source'], ...ranked(scores()).map(([id, v], n) => [n + 1, byId[id].name, (byId[id].codes || []).join(' '), v, S.kind, S.t, label(S.r), 'Google Trends via INFRARED'])];
  const a = el('a', {href:URL.createObjectURL(new Blob(['\ufeff' + rows.map(r => r.map(cell).join(',')).join('\n')], {type:'text/csv'})), download:`infrared-${S.kind}-${S.t}-${plain(label(S.r)).replace(/ /g, '-')}.csv`});
  a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
function ago(ts) { const h = (Date.now() / 1000 - ts) / 3600; return h < 1 ? 'less than an hour ago' : h < 36 ? `${Math.round(h)} hour${Math.round(h) === 1 ? '' : 's'} ago` : `${Math.round(h / 24)} days ago`; }

fetch('data/latest.json', {cache:'no-cache'}).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); }).then(async d => {
  D = d; byId = Object.fromEntries(D.items.map(i => [i.id, i]));
  const c = k => D.items.filter(i => i.kind === k).length;
  $('count').textContent = `We follow ${c('sku')} SKUs, ${c('model')} models, ${c('collab')} collaborators and ${c('brand')} brands.`;
  const thisMonth = new Date(D.built * 1000).toISOString().slice(0, 7);
  $('month').append(el('option', {value:'', textContent:'Past months'}), ...Object.keys(D.months).sort().reverse().map(m => el('option', {value:m, textContent:monthName(m) + (m === thisMonth ? ' (so far)' : '')})));
  $('month').onchange = e => go({t:e.target.value || '7d'});
  $('find').oninput = e => { S.q = e.target.value; shown = PAGE; drawList(); };
  $('more').onclick = () => { shown = Infinity; drawList(); };
  $('csv').onclick = csv;
  placeBox($('place'), (r, reason) => go({r}, reason));
  const submit = placeBox($('coverPlace'), (r, reason) => go({r}, reason));
  $('coverForm').onsubmit = e => { e.preventDefault(); submit(); };
  const route = () => { picked = []; why = ''; return readHash() ? show() : cover(); };
  addEventListener('popstate', route);
  await route();
}).catch(e => { $('fail').hidden = false; console.error(e); });
})();
