/* Search page behaviour. The supplier cards are already in the HTML (so the page
   works without JavaScript); this script only filters, sorts and decorates them. */
(function () {
  document.documentElement.classList.add('js');
  const $ = id => document.getElementById(id);
  const list = $('results');
  const cards = [...list.querySelectorAll('.card')];
  const S = { q: '', cats: new Set(), state: '', ca: false, sort: 'az', stars: new Set() };

  const esc = s => s.replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  const field = (card, name) => card.querySelector(`[data-f="${name}"]`);
  const text = el => (el ? el.textContent.trim() : '');

  // What we know about each card, read once from the HTML.
  const info = new Map(cards.map(card => {
    const nameEl = card.querySelector('h3 a'), locEl = card.querySelector('.loc');
    return [card, {
      nameEl, locEl,
      name: nameEl.textContent,
      loc: locEl.textContent,
      state: card.dataset.state || '',
      cats: new Set(card.dataset.cats ? card.dataset.cats.split(' ') : []),
      // searchable text: name, location, contact, street and category names
      text: [...card.querySelectorAll('h3, .loc, .tag, .s')].map(e => e.textContent).join(' ').toLowerCase(),
    }];
  }));

  const catInputs = [...document.querySelectorAll('#cats input')];
  const catLabel = Object.fromEntries(catInputs.map(i => [i.value, i.dataset.label]));

  // ---------- search synonyms (from data/synonyms.json) ----------
  // Typing a term ("vanilla") also shows every supplier in the mapped categories.
  const wordRe = t => new RegExp('(^|[^a-z0-9])' + t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + 's?($|[^a-z0-9])');
  const synonyms = JSON.parse(($('synonyms') || {}).textContent || '[]')
    .map(g => ({ cats: g.cats, terms: g.terms.map(t => ({ t, re: wordRe(t) })) }));
  function synonymCats(q) {  // a term counts if it appears as a whole word, or is being typed (4+ letters)
    const cats = new Set();
    if (q) synonyms.forEach(g => {
      if (g.terms.some(({ t, re }) => re.test(q) || (q.length >= 4 && t.startsWith(q)))) g.cats.forEach(c => cats.add(c));
    });
    return cats;
  }
  let ranked = false;  // true while synonym results are mixed in (direct matches are listed first)

  // ---------- decorate cards (only useful with JavaScript) ----------
  cards.forEach(card => {
    const star = document.createElement('button');
    star.type = 'button'; star.className = 'star'; star.textContent = '☆';
    star.setAttribute('aria-label', 'Add to shortlist'); star.setAttribute('aria-pressed', 'false');
    card.prepend(star);

    const email = field(card, 'email');
    if (email) {
      const copy = document.createElement('button');
      copy.type = 'button'; copy.className = 'copy'; copy.textContent = 'Copy';
      copy.dataset.copy = email.textContent;
      email.after(copy);
    }

    const tags = card.querySelector('.tags');
    const extra = tags ? tags.querySelectorAll('a.tag').length - 4 : 0;
    if (extra > 0) {
      const more = document.createElement('button');
      more.type = 'button'; more.className = 'tag more'; more.textContent = `+${extra} more`;
      more.onclick = () => { tags.classList.add('open'); more.remove(); };
      tags.append(more);
    }
  });

  // ---------- filtering ----------
  function highlight(el, original) {
    const i = S.q ? original.toLowerCase().indexOf(S.q) : -1;
    el.innerHTML = i < 0 ? esc(original)
      : esc(original.slice(0, i)) + '<mark>' + esc(original.slice(i, i + S.q.length)) + '</mark>' + esc(original.slice(i + S.q.length));
  }

  function apply() {
    const also = synonymCats(S.q);
    let shown = 0;
    for (const card of cards) {
      const i = info.get(card);
      i.direct = !S.q || i.text.includes(S.q);
      const ok = (i.direct || [...also].some(c => i.cats.has(c)))
        && (!S.cats.size || [...S.cats].some(c => i.cats.has(c)))
        && (!S.state || i.state === S.state)
        && (!S.ca || i.state === 'CA');
      card.hidden = !ok;
      if (ok) { shown++; highlight(i.nameEl, i.name); highlight(i.locEl, i.loc); }
    }
    const chosen = [...S.cats];
    $('count').innerHTML = `<b>${shown}</b> of ${cards.length} suppliers`
      + (chosen.length ? ` in ${chosen.map(c => esc(catLabel[c] || c)).join(', ')}` : '')
      + (chosen.length === 1 ? ` · <a href="categories/${chosen[0]}.html">View this category page →</a>` : '');
    $('noresults').hidden = shown > 0;
    $('also').hidden = also.size === 0;
    $('also').textContent = also.size ? 'Also showing suppliers in: ' + [...also].map(c => catLabel[c] || c).join(', ') : '';
    if (also.size > 0 || ranked) { ranked = also.size > 0; sort(); }
    catInputs.forEach(i => { i.checked = S.cats.has(i.value); });
    document.querySelectorAll('.quick .chip').forEach(b => b.classList.toggle('on', S.cats.size === 1 && S.cats.has(b.dataset.cat)));
  }

  function sort() {
    const by = {
      az: (a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }),
      za: (a, b) => b.name.localeCompare(a.name, undefined, { sensitivity: 'base' }),
      state: (a, b) => (a.state || 'zz').localeCompare(b.state || 'zz') || a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }),
    }[S.sort];
    const order = (a, b) => (ranked ? b.direct - a.direct : 0) || by(a, b);
    [...cards].sort((a, b) => order(info.get(a), info.get(b))).forEach(card => list.append(card));
  }

  // ---------- shortlist ----------
  function shortlist() {
    const n = S.stars.size;
    $('shortbar').hidden = n === 0;
    $('shortn').textContent = `${n} supplier${n === 1 ? '' : 's'} shortlisted`;
    cards.forEach(card => {
      const on = S.stars.has(card), star = card.querySelector('.star');
      star.classList.toggle('on', on); star.textContent = on ? '★' : '☆';
      star.setAttribute('aria-pressed', on);
    });
  }

  function exportCsv() {
    const rows = [['Company', 'Contact', 'Email', 'Website', 'Address', 'City/State/Zip', 'Categories']];
    cards.filter(c => S.stars.has(c)).forEach(card => {
      const i = info.get(card), web = field(card, 'website');
      rows.push([i.name, text(field(card, 'contact')), text(field(card, 'email')), web ? web.getAttribute('href') : '',
        text(field(card, 'street')), card.dataset.noloc ? '' : i.loc,
        [...card.querySelectorAll('a.tag')].map(t => t.textContent).join('; ')]);
    });
    const csv = rows.map(r => r.map(v => '"' + String(v).replace(/"/g, '""') + '"').join(',')).join('\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
    a.download = 'supplier-shortlist.csv';
    a.click();
    toast('Shortlist downloaded');
  }

  function toast(message) {
    const t = $('toast');
    t.textContent = message; t.style.opacity = 1;
    setTimeout(() => { t.style.opacity = 0; }, 1400);
  }

  // ---------- events ----------
  $('q').addEventListener('input', e => { S.q = e.target.value.trim().toLowerCase(); apply(); });
  $('state').addEventListener('change', e => { S.state = e.target.value; apply(); });
  $('ca').addEventListener('change', e => { S.ca = e.target.checked; apply(); });
  $('sort').addEventListener('change', e => { S.sort = e.target.value; sort(); });
  $('fbtn').addEventListener('click', () => $('filters').classList.toggle('open'));
  $('clear').addEventListener('click', () => { S.stars.clear(); shortlist(); });
  $('export').addEventListener('click', exportCsv);
  catInputs.forEach(i => i.addEventListener('change', () => {
    i.checked ? S.cats.add(i.value) : S.cats.delete(i.value);
    apply();
  }));
  document.querySelectorAll('.quick .chip').forEach(chip => chip.addEventListener('click', e => {
    e.preventDefault();  // without JavaScript these are plain links to the category page
    S.cats = S.cats.size === 1 && S.cats.has(chip.dataset.cat) ? new Set() : new Set([chip.dataset.cat]);
    apply();
  }));
  list.addEventListener('click', e => {
    const t = e.target;
    if (t.classList.contains('star')) {
      const card = t.closest('.card');
      S.stars.has(card) ? S.stars.delete(card) : S.stars.add(card);
      shortlist();
    }
    if (t.dataset.copy) {
      if (navigator.clipboard) navigator.clipboard.writeText(t.dataset.copy);
      toast('Email copied');
    }
  });

  // pick up anything the browser restored into the form (e.g. after Back)
  S.q = $('q').value.trim().toLowerCase(); S.state = $('state').value; S.ca = $('ca').checked; S.sort = $('sort').value;
  catInputs.forEach(i => { if (i.checked) S.cats.add(i.value); });
  if (S.sort !== 'az') sort();
  apply();
})();
