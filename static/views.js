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
    countWords();
    query.focus();
  });
}

const runs = new Map();
const board = { current: null, step: 0, timer: null, preference: 'auto', harnessed: true, filter: true };
const stages = ['Prosecution', 'Defense', 'Judge'];

function outcome(trial) {
  if (trial.quote_check.verdict === 'VERIFIED') return 'verified';
  if (trial.quote_check.verdict === 'NOT FOUND') return 'rejected';
  return 'unverifiable';
}

function renderCounts(id, trials) {
  const counts = { verified: 0, rejected: 0, unverifiable: 0 };
  for (const trial of trials) counts[outcome(trial)]++;
  const values = [
    ['verified', '✓', 'good'], ['rejected', '×', 'bad'], ['unverifiable', '?', 'warn'],
  ];
  $(id).replaceChildren(...values.map(([type, sign, tone]) => {
    const cell = make('div');
    cell.append(make('strong', counts[type], tone), make('span', sign + ' ' + type));
    return cell;
  }));
}

function renderArguments(id, trials, role) {
  const list = $(id);
  if (!trials.length) {
    list.replaceChildren(make('p', 'No evidence submitted yet.', 'court-empty'));
    return;
  }
  list.replaceChildren(...trials.map(trial => {
    const card = make('article', undefined, 'panel court-argument');
    const result = trial[role];
    card.append(make('p', trial.claim.claim, 'court-kicker'),
      make('p', result.content?.argument || result.error || 'Argument unavailable.'),
      make('p', 'Quote check: ' + trial.quote_check.verdict +
        (board.harnessed && board.filter && outcome(trial) !== 'verified' ? ' · excluded from verified delivery' : ''), 'meta'));
    return card;
  }));
}

function renderBoard() {
  const trial = board.current;
  const entries = trial?.trials || [];
  const judged = entries.filter((_, i) => (i + 1) * 3 <= board.step);
  const prosecution = entries.filter((_, i) => i * 3 + 1 <= board.step);
  const defense = entries.filter((_, i) => i * 3 + 2 <= board.step);
  renderCounts('prosecution-counts', judged);
  renderCounts('defense-counts', judged);
  renderArguments('prosecution-list', prosecution, 'prosecutor');
  renderArguments('defense-list', defense, 'defender');
  const activity = [];
  for (let step = 0; step < board.step; step++) {
    const index = Math.floor(step / 3);
    const stage = stages[step % 3];
    const entry = entries[index];
    if (!entry) break;
    if (stage === 'Judge') activity.push(...entry.trace.map(event => 'Claim ' + (index + 1) + ' · ' + event));
    else activity.push(stage + ' · Claim ' + (index + 1) + ' · ' + entry[stage === 'Prosecution' ? 'prosecutor' : 'defender'].mode);
  }
  $('trial-activity').replaceChildren(...(activity.length ? activity.reverse().slice(0, 32) :
    ['Evidence and review events will appear here.']).map(event => make('li', event)));
  const latest = judged.at(-1);
  $('judge-console').textContent = latest ? latest.quote_check.verdict + ' → ' + latest.ruling.verdict :
    prosecution.length ? 'Arguments are being heard.' : 'Waiting for the first submission.';
  const done = trial?.status === 'complete' && board.step === entries.length * 3 && entries.length > 0;
  const checked = judged.filter(item => outcome(item) === 'verified').length;
  const delivered = board.harnessed && board.filter ? checked : judged.length;
  const results = Object.entries(trial?.summary?.verdicts || {}).map(([label, count]) => count + ' ' + label.toLowerCase());
  $('verdict-heading').textContent = done ? (entries.length === 1 ? latest.ruling.verdict : 'Review complete') :
    trial?.status === 'cancelled' ? 'Stopped' : 'Pending';
  $('verdict-note').textContent = done ? (entries.length === 1
    ? Math.round(latest.ruling.confidence * 100) + '% confidence · ' + latest.ruling.basis.replaceAll('_', ' ')
    : results.join(' · ')) : 'Run a trial to see the ruling.';
  $('verdict-summary').textContent = judged.length
    ? 'Reviewed: ' + judged.length + '\nExact quotes: ' + checked + '\nDelivered in this view: ' + delivered
    : 'Waiting for evidence.';
  $('trial-playback').textContent = trial ? 'Trial playback: step ' + board.step + ' of ' + (entries.length * 3) +
    (trial.sample_data ? ' · bundled sample' : '') : 'Waiting for the first submission.';
}

function stopPlayback() {
  clearInterval(board.timer);
  board.timer = null;
}

function playFrames() {
  stopPlayback();
  const end = board.current.trials.length * 3;
  if (board.step >= end) board.step = 0;
  const advance = () => {
    if (board.step < end) board.step++;
    renderBoard();
    if (board.step >= end) stopPlayback();
  };
  advance();
  if (board.step < end) board.timer = setInterval(advance, 210);
}

document.addEventListener('courtroom:case', event => {
  const incoming = event.detail;
  if (board.current?.id !== incoming.id) {
    stopPlayback();
    board.step = 0;
  }
  board.current = incoming;
  if (incoming.status === 'complete') {
    if (!runs.has(incoming.id)) {
      runs.set(incoming.id, incoming);
      const option = make('option', incoming.title.slice(0, 45));
      option.value = incoming.id;
      $('run-picker').append(option);
      if (runs.size > 10) {
        const oldest = runs.keys().next().value;
        runs.delete(oldest);
        Array.from($('run-picker').options).find(item => item.value === oldest)?.remove();
      }
    }
    $('run-picker').value = incoming.id;
    if (board.preference === 'step') {
      board.step = Math.min(1, incoming.trials.length * 3);
      renderBoard();
    } else if (incoming.sample_data) playFrames();
    else {
      board.step = incoming.trials.length * 3;
      renderBoard();
    }
  } else {
    board.step = incoming.trials.length * 3;
    renderBoard();
  }
});

function selectSavedRun() {
  const chosen = runs.get($('run-picker').value);
  if (!chosen) return false;
  if (chosen.id !== board.current?.id) {
    board.current = chosen;
    board.step = 0;
  }
  return true;
}

$('play-trial').addEventListener('click', () => {
  if ($('claims').children.length) {
    board.preference = 'auto';
    $('case-form').requestSubmit();
  } else if (query.value.trim()) {
    if (!$('search-form').reportValidity()) return;
    $('tab-research').click();
    $('search-form').requestSubmit();
    $('intake').scrollIntoView({ block: 'start' });
  } else if (selectSavedRun()) {
    playFrames();
  } else {
    board.preference = 'auto';
    $('demo-button').click();
  }
});

$('step-trial').addEventListener('click', () => {
  stopPlayback();
  if (!selectSavedRun()) {
    board.preference = 'step';
    $('demo-button').click();
    return;
  }
  const end = board.current.trials.length * 3;
  board.step = board.step >= end ? 1 : board.step + 1;
  renderBoard();
});

$('reset-trial').addEventListener('click', () => {
  stopPlayback();
  board.current = null;
  board.step = 0;
  board.preference = 'auto';
  $('run-picker').value = 'sample';
  query.value = '';
  countWords();
  renderBoard();
  document.dispatchEvent(new CustomEvent('courtroom:reset'));
});

$('run-picker').addEventListener('change', () => {
  stopPlayback();
  board.step = 0;
  if (!selectSavedRun()) board.current = null;
  renderBoard();
});

function evidenceView() {
  $('show-harness').setAttribute('aria-pressed', String(board.harnessed));
  $('show-bare').setAttribute('aria-pressed', String(!board.harnessed));
  $('rules-toggle').setAttribute('aria-pressed', String(board.filter));
  $('rules-toggle').disabled = !board.harnessed;
  $('rules-toggle').textContent = 'Evidence filter: ' + (board.harnessed && board.filter ? 'On' : 'Off');
  renderBoard();
}
$('show-harness').addEventListener('click', () => { board.harnessed = true; evidenceView(); });
$('show-bare').addEventListener('click', () => { board.harnessed = false; evidenceView(); });
$('rules-toggle').addEventListener('click', () => { board.filter = !board.filter; evidenceView(); });
renderBoard();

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
    $('computed-display').className = matches ? 'good' : 'bad';
    $('number-decision').textContent = matches ? '✓ Matches within 0.05 percentage points' : '× Contradicts the claimed growth';
    $('number-result').classList.toggle('does-not-match', !matches);
    $('number-result').hidden = false;
    $('numbers-console').textContent = 'Region A · sample-index.csv\n2015 = ' + start + ', 2023 = ' + end +
      '\nRESULT: (' + end + ' − ' + start + ') ÷ ' + start + ' × 100 = ' + percent(change);
    const checks = [
      '✓ Both years were read from the bundled CSV',
      '✓ Start value is numeric and positive',
      (checksAgree ? '✓' : '×') + ' The ratio cross-check agrees',
      (matches ? '✓' : '×') + ' Recomputed value matches the claim',
    ];
    $('numbers-checks').replaceChildren(...checks.map(text => make('li', text)));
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
