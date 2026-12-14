const $ = id => document.getElementById(id);
const make = (tag, text, className) => {
  const el = document.createElement(tag);
  if (text !== undefined) el.textContent = text;
  if (className) el.className = className;
  return el;
};

const pages = ['trial', 'evaluation', 'numbers'];
const loaded = new Set();
let ready = false;
function showPage() {
  const page = pages.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'trial';
  for (const name of pages) {
    $(name + '-view').hidden = page !== name;
    const link = document.querySelector('[data-view="' + name + '"]');
    if (page === name) link.setAttribute('aria-current', 'page');
    else link.removeAttribute('aria-current');
  }
  if (ready && !loaded.has(page)) {
    loaded.add(page);
    if (page === 'evaluation') $('run-eval').click();
    if (page === 'numbers') $('numbers-form').requestSubmit();
  }
}
window.addEventListener('hashchange', showPage);
showPage();

const query = $('query');
function countWords() {
  const count = query.value.trim() ? query.value.trim().split(/\s+/).length : 0;
  $('query-count').textContent = count.toLocaleString() + ' / 2,000 words';
  $('query-count').classList.toggle('over-limit', count > 2000);
  query.setCustomValidity(count > 2000 ? 'Enter no more than 2,000 words.' : '');
}
query.addEventListener('input', countWords);
for (const preset of document.querySelectorAll('[data-question]')) {
  preset.addEventListener('click', () => {
    query.value = preset.dataset.question;
    query.dispatchEvent(new Event('input'));
    query.focus();
  });
}
document.addEventListener('courtroom:reset', countWords);

function outcome(trial) {
  if (trial.quote_check.verdict === 'VERIFIED') return 'verified';
  if (trial.quote_check.verdict === 'NOT FOUND') return 'rejected';
  return 'unverifiable';
}

function sign(tone) {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('class', 'icon ' + tone);
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', '/static/icons.svg#' + (tone === 'good' ? 'check' : 'cross'));
  svg.append(use);
  return svg;
}

function bar(label, measure, value, bare = false) {
  const row = make('div', undefined, 'bar-row');
  const track = make('div', undefined, 'bar-track');
  track.setAttribute('aria-hidden', 'true');
  const fill = make('div', undefined, 'bar-fill' + (bare ? ' bare' : ''));
  fill.style.width = Math.max(0, Math.min(100, measure * 100)) + '%';
  track.append(fill);
  row.append(make('span', label), track, make('strong', value));
  return row;
}

function showComparison(data) {
  const total = data.trials.length;
  const exact = data.trials.filter(trial => outcome(trial) === 'verified').length;
  const misses = data.trials.filter(trial => outcome(trial) === 'rejected').length;
  const percent = number => (number * 100).toFixed(1).replace(/\.0$/, '') + '%';
  const raw = exact + misses > 0 ? exact / (exact + misses) : null;
  const delivered = total ? exact / total : null;
  const verifiedOnly = exact ? 1 : null;
  const sections = [
    ['Raw validity', 'Exact quotes among exact or missing quotes, before filtering.', raw, raw, percent],
    ['Delivered validity', 'Exact quotes divided by delivered citations.', delivered, verifiedOnly, percent],
    ['Yield', 'Exact quotes delivered per reviewed claim.', delivered, delivered, n => n.toFixed(2)],
  ];
  $('eval-bars').replaceChildren(...sections.map(([label, definition, first, second, format]) => {
    const section = make('section', undefined, 'metric');
    const bars = [first, second].map((metric, i) => bar(i ? 'Harnessed' : 'Bare', metric ?? 0,
      metric === null ? 'N/A' : format(metric), !i));
    section.append(make('h3', label), make('p', definition, 'meta'), ...bars);
    return section;
  }));
  $('eval-status').textContent = total + ' sample citations · ' + (total - exact - misses) +
    ' unverifiable or similar · same quote checks for both views';
}

$('run-eval').addEventListener('click', async () => {
  $('run-eval').disabled = true;
  $('eval-status').textContent = 'Checking sample citations…';
  $('eval-bars').replaceChildren();
  try {
    let response = await fetch('/api/cases/demo', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"force_mock":true}',
    });
    if (!response.ok) throw new Error();
    let data = await response.json();
    for (let retry = 0; retry < 15 && data.status === 'running'; retry++) {
      await new Promise(resolve => setTimeout(resolve, 350));
      response = await fetch('/api/cases/' + data.id);
      if (!response.ok) throw new Error();
      data = await response.json();
    }
    if (data.status !== 'complete') throw new Error();
    showComparison(data);
  } catch {
    $('eval-status').textContent = 'Could not finish the comparison. Try again.';
  } finally {
    $('run-eval').disabled = false;
  }
});

$('numbers-form').addEventListener('submit', async event => {
  event.preventDefault();
  const button = event.submitter || $('numbers-form').querySelector('button');
  button.disabled = true;
  $('number-result').hidden = true;
  $('numbers-console').textContent = 'Reading sample-index.csv…';
  try {
    const response = await fetch('/static/sample-index.csv');
    if (!response.ok) throw new Error();
    const [schema, ...rows] = (await response.text()).trim().split(/\r?\n/);
    if (schema !== 'region,year,index') throw new Error();
    const values = new Map(rows.map(row => row.split(','))
      .filter(([region]) => region === 'Region A').map(([, year, value]) => [year, Number(value)]));
    const start = values.get('2015');
    const end = values.get('2023');
    if (!Number.isFinite(start) || !Number.isFinite(end) || start <= 0) throw new Error();
    const claimed = $('claimed-growth').valueAsNumber;
    if (!Number.isFinite(claimed)) throw new Error();
    const change = (end - start) / start * 100;
    const matches = Math.abs(change - claimed) < 0.05;
    const checksAgree = Math.abs(change - ((end / start - 1) * 100)) < 1e-9;
    const percent = number => number.toLocaleString(undefined, { maximumFractionDigits: 2 }) + '%';
    $('claimed-display').textContent = percent(claimed);
    $('computed-display').textContent = percent(change);
    $('computed-display').className = '';
    $('claimed-display').className = matches ? 'good' : 'bad';
    $('number-decision').replaceChildren(sign(matches ? 'good' : 'bad'),
      matches ? 'The claim matches the data within 0.05 percentage points.' : 'The data does not match the claimed growth.');
    $('number-result').classList.toggle('does-not-match', !matches);
    $('number-result').hidden = false;
    $('numbers-console').textContent = 'Region A · sample-index.csv\n2015 = ' + start + ', 2023 = ' + end +
      '\nRESULT: (' + end + ' − ' + start + ') ÷ ' + start + ' × 100 = ' + percent(change);
    const checks = [
      [true, 'Both years were read from the bundled CSV.'],
      [true, 'The start value is numeric and positive.'],
      [checksAgree, checksAgree ? 'The ratio cross-check agrees.' : 'The ratio cross-check does not agree.'],
      [matches, matches ? 'The recomputed value matches the claim.' : 'The recomputed value does not match the claim.'],
    ];
    $('numbers-checks').replaceChildren(...checks.map(([ok, text]) => {
      const item = make('li');
      item.append(sign(ok ? 'good' : 'bad'), text);
      return item;
    }));
    const max = Math.max(Math.abs(claimed), Math.abs(change), 1);
    $('numbers-bars').replaceChildren(bar('Claim', Math.abs(claimed) / max, percent(claimed), true),
      bar('Raw data', Math.abs(change) / max, percent(change)));
    if (claimed < 0) $('numbers-bars').append(make('p', 'Bar lengths show magnitude. Labels show the signed values.', 'meta'));
  } catch {
    $('numbers-console').textContent = 'Could not read a valid sample dataset. Try recomputing.';
    $('numbers-checks').replaceChildren(make('li', 'Calculation unavailable.'));
    $('numbers-bars').replaceChildren(make('p', 'No current calculation.', 'meta'));
  } finally {
    button.disabled = false;
  }
});

ready = true;
showPage();
