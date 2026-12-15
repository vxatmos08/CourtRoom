const $ = id => document.getElementById(id);
const MAX_CHARS = 64000;
const MAX_FILE = 3 * 1024 * 1024;
const state = { report: null, filter: 'attention', busy: false, reviewAvailable: false, live: false, exportUrl: null, run: 0, argued: {} };

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined && text !== null) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function icon(name, className = '') {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
  svg.setAttribute('class', ('icon ' + className).trim());
  svg.setAttribute('aria-hidden', 'true');
  const use = document.createElementNS('http://www.w3.org/2000/svg', 'use');
  use.setAttribute('href', '/static/icons.svg#' + name);
  svg.append(use);
  return svg;
}

const GLYPH = { good: 'check', bad: 'cross', warn: 'question', muted: 'dot' };
function badge(label, theme, glyph = GLYPH[theme]) {
  const chip = node('span', undefined, 'tag ' + theme);
  chip.append(icon(glyph), label);
  return chip;
}

// A redline mark that says what it is to assistive tech, not only by colour and line.
const SPOKEN = { 'rl-del': 'Struck: ', 'rl-ins': 'Inserted: ', 'rl-wave': 'Unconfirmed: ', 'rl-kept': 'Found in the opinion: ', 'rl-dots': 'Not checked: ' };
function marked(text, kind) {
  const span = node('span', undefined, kind);
  span.append(node('span', SPOKEN[kind], 'visually-hidden'), text);
  return span;
}

function status(message, error = false) {
  $('brief-status').textContent = message;
  $('brief-status').classList.toggle('error', error);
}

async function api(path, method = 'GET', data) {
  const options = { method };
  if (data !== undefined) {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify(data);
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    const error = new Error('Could not reach CourtRoom. Check your connection and try again.');
    error.status = 0;
    throw error;
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const fallback = response.status === 504 ? 'CourtListener took too long to answer.' : 'Request failed (HTTP ' + response.status + ').';
    const error = new Error(Array.isArray(body.detail) ? body.detail[0].msg : typeof body.detail === 'string' ? body.detail : fallback);
    error.status = response.status;
    error.retryAfter = Number(response.headers.get('retry-after')) || 0;
    throw error;
  }
  return response.json();
}

function externalLink(url, label, name) {
  const anchor = node('a');
  if (name) anchor.setAttribute('aria-label', name);
  try {
    const parsed = new URL(url);
    if (parsed.protocol !== 'https:' || parsed.hostname !== 'www.courtlistener.com') return node('span', label);
    anchor.href = parsed.href;
  } catch {
    return node('span', label);
  }
  anchor.target = '_blank';
  anchor.rel = 'noopener noreferrer';
  anchor.append(label, icon('external'));
  return anchor;
}

const plural = (count, word, many = word + 's') => count + ' ' + (count === 1 ? word : many);

/* Intake */

function updateCount() {
  const length = $('brief-text').value.length;
  $('brief-count').textContent = length.toLocaleString() + ' / 64,000';
  $('brief-count').classList.toggle('over-limit', length >= MAX_CHARS);
}

function setBusy(busy, label) {
  state.busy = busy;
  $('check-brief').disabled = busy;
  $('check-brief').textContent = busy ? label : 'Check citations';
  $('brief-file').disabled = busy;
  $('run-sample').disabled = busy;
}

function readFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',', 2)[1] || '');
    reader.onerror = () => reject(new Error('That file could not be read.'));
    reader.readAsDataURL(file);
  });
}

async function takeFile(file) {
  if (!file || state.busy) return;
  if (!/\.(pdf|docx|txt)$/i.test(file.name)) return status('Upload a .pdf, .docx or .txt file. Save older .doc files as .docx first.', true);
  if (file.size > MAX_FILE) return status('Files can be up to 3 MB. Paste the text instead, or split the file.', true);
  setBusy(true, 'Reading file…');
  status('Reading ' + file.name + '…');
  try {
    const extracted = await api('/api/briefs/extract', 'POST', { filename: file.name, content_base64: await readFile(file) });
    $('brief-text').value = extracted.text;
    updateCount();
    const pages = extracted.pages ? ' (' + plural(extracted.pages, 'page') + ')' : '';
    status(['Read ' + extracted.filename + pages + '. Check the text, then choose Check citations.', ...extracted.warnings].join(' '));
    $('brief-text').focus();
  } catch (error) {
    status(error.message, true);
  } finally {
    setBusy(false);
    $('brief-file').value = '';
  }
}

async function checkBrief(event) {
  event.preventDefault();
  if (state.busy) return;
  const text = $('brief-text').value.trim();
  if (text.length < 10) {
    status(text ? 'A brief needs at least 10 characters.' : 'Paste a brief or upload a file first.', true);
    return $('brief-text').focus();
  }
  if (!state.live) return status('Live checks are off on this server: it has no CourtListener token. Open the sample brief instead.', true);
  setBusy(true, 'Checking…');
  state.run += 1;  // stop checking the previous report's quotations
  $('report').classList.add('is-stale');
  $('report').setAttribute('aria-busy', 'true');
  status('Finding citations and looking them up in CourtListener. Long briefs take up to a minute.');
  try {
    showReport(await api('/api/briefs/check', 'POST', { text, defer_quotes: true }));
    status('');
    checkPendingQuotes();
  } catch (error) {
    status(error.message, true);
  } finally {
    setBusy(false);
    $('report').classList.remove('is-stale');
    $('report').removeAttribute('aria-busy');
  }
}

async function openSample() {
  if (state.busy) return;
  setBusy(true, 'Opening…');
  status('Opening the sample brief…');
  try {
    const report = await api('/api/briefs/sample');
    $('brief-text').value = report.text;
    updateCount();
    showReport(report);
    status('');
  } catch (error) {
    status(error.message, true);
  } finally {
    setBusy(false);
  }
}

/* Report */

const VERDICT = {
  'CHECKS OUT': ['Checks out', 'good'], 'PROBLEM': ['Problem', 'bad'],
  'NOT FOUND': ['Case not found', 'bad'], 'NEEDS REVIEW': ['Check by hand', 'warn'],
  'CHECKING': ['Checking quotes', 'muted'],
};
const QUOTE_MARK = { 'VERIFIED': 'rl-kept', 'NOT FOUND': 'rl-del', 'PARAPHRASED': 'rl-wave', 'SOURCE UNREACHABLE': 'rl-dots' };
const attention = citation => citation.verdict !== 'CHECKS OUT';

function excerpt(citation) {
  let text = citation.proposition.replace(/\s+/g, ' ').trim();
  if (text.length > 360) {
    const cut = text.indexOf(' ', text.length - 340);
    text = '…' + text.slice(cut + 1);
  }
  return text;
}

// The brief's words, with each checked quotation marked where it sits.
function propositionLine(citation) {
  const text = excerpt(citation);
  const fragment = document.createDocumentFragment();
  const spots = citation.quotes
    .map(check => ({ check, at: text.indexOf(check.quote) }))
    .filter(spot => spot.at >= 0)
    .sort((a, b) => a.at - b.at);
  let cursor = 0;
  for (const { check, at } of spots) {
    if (at < cursor) continue;
    fragment.append(text.slice(cursor, at), marked(check.quote, QUOTE_MARK[check.result.verdict] || 'rl-wave'));
    cursor = at + check.quote.length;
  }
  fragment.append(text.slice(cursor));
  return fragment;
}

function citationLine(citation, parallels) {
  const line = document.createDocumentFragment();
  const name = citation.name_check;
  const cite = [citation.citation, ...parallels.map(item => item.citation)].join(', ');
  const year = citation.year_check;
  if (citation.verdict === 'NOT FOUND') {
    line.append(marked([name.cited_name, cite].filter(Boolean).join(', '), 'rl-del'));
  } else {
    if (name.verdict === 'MISMATCH') line.append(marked(name.cited_name, 'rl-del'), ' ', marked(citation.case.case_name, 'rl-ins'), ', ');
    else if (name.cited_name) line.append(node('em', name.cited_name), ', ');
    line.append(citation.verdict === 'NEEDS REVIEW' && !citation.case ? marked(cite, 'rl-wave') : cite);
  }
  if (year.verdict === 'MISMATCH') {
    line.append(' (', marked(String(year.cited_year), 'rl-del'), ' ', marked(String(year.case_year), 'rl-ins'), ')');
  } else if (year.cited_year) {
    line.append(' (' + year.cited_year + ')');
  }
  return line;
}

// The icon shows the result; the hidden word says it, so a screen reader never hears 'Name matches' on a cross.
const SAID = { yes: 'yes', no: 'no', unknown: 'not confirmed', skip: 'not checked' };
function checkRow(label, outcome, detail) {
  const row = node('li', undefined, 'check-row');
  const theme = { yes: 'good', no: 'bad', unknown: 'warn', skip: 'muted' }[outcome];
  const name = node('span', label);
  name.append(node('span', ': ' + SAID[outcome] + (detail ? ', ' : ''), 'visually-hidden'));
  row.append(icon({ good: 'check', bad: 'cross', warn: 'question', muted: 'dot' }[theme], theme), name);
  if (detail) row.append(node('span', detail, 'check-detail'));
  return row;
}

function codeComment(citation) {
  const box = node('div', undefined, 'comment');
  const [label, theme] = VERDICT[citation.verdict];
  box.append(node('p', 'Code', 'author'), badge(label, theme));
  const checks = node('ul', undefined, 'checks');
  const exists = { FOUND: 'yes', AMBIGUOUS: citation.case ? 'yes' : 'unknown', 'NOT FOUND': citation.verdict === 'NOT FOUND' ? 'no' : 'unknown' }[citation.lookup] || 'unknown';
  checks.append(checkRow('Case exists', exists));
  const outcome = { MATCH: 'yes', MISMATCH: 'no', 'NO NAME': 'skip', 'NOT CHECKED': 'skip', 'NO YEAR': 'skip' };
  checks.append(checkRow('Name matches', outcome[citation.name_check.verdict]));
  checks.append(checkRow('Year matches', outcome[citation.year_check.verdict]));
  if (citation.pending_quotes.length) {
    checks.append(checkRow('Quotes', 'skip', 'checking…'));
  } else if (citation.quotes.length) {
    const found = citation.quotes.filter(check => check.result.verdict === 'VERIFIED').length;
    const missing = citation.quotes.some(check => check.result.verdict === 'NOT FOUND');
    checks.append(checkRow('Quotes found', found === citation.quotes.length ? 'yes' : missing ? 'no' : 'unknown',
      found + ' of ' + citation.quotes.length));
  } else if (citation.unchecked_quotes.length) {
    checks.append(checkRow('Quotes', 'skip', 'not checked: the citation is for a different case'));
  } else {
    checks.append(checkRow('Quotes', 'skip', 'none quoted'));
  }
  box.append(checks);
  if (citation.verdict !== 'CHECKS OUT') for (const reason of citation.reasons) box.append(node('p', reason));
  if (citation.case) box.append(externalLink(citation.case.url, 'Read the opinion on CourtListener',
    'Read ' + citation.case.case_name + ' on CourtListener (opens in a new tab)'));
  return box;
}

const RULING = { 'SUPPORTED': ['Supported', 'good'], 'PARTIALLY SUPPORTED': ['Partly supported', 'warn'],
  'UNSUPPORTED': ['Unsupported', 'bad'], 'MISCITED': ['Miscited', 'bad'] };
const GUARDS = {
  NOT_FOUND_LOCK: 'Set by code: a quotation is not in the opinion, so the Judge cannot rule it supported.',
  MODEL_FAILURE: 'The review did not complete, so support was not assessed.',
  FUZZY_LIMIT: 'Capped by code: a near-quotation is not an exact one.',
  LIMITED_CONTEXT: 'Confidence capped at 60%: only excerpts of a long opinion were read.',
};

function roleComment(role) {
  const box = node('div', undefined, 'comment');
  box.append(node('p', role.role, 'author'));
  if (role.error) box.append(node('p', role.error, 'fine'));
  else if (role.content) box.append(node('p', role.content.argument || role.content.ruling));
  return box;
}

function argument(result) {
  const judge = node('div', undefined, 'comment');
  const [label, theme] = RULING[result.ruling.verdict];
  judge.append(node('p', 'Judge', 'author'), badge(label, theme), node('p', result.ruling.ruling),
    node('p', 'Confidence ' + Math.round(result.ruling.confidence * 100) + '%. ' + result.context_note, 'fine'));
  for (const guard of result.ruling.guardrails) judge.append(node('p', GUARDS[guard.split(':')[0]] || guard, 'fine'));
  return [roleComment(result.prosecutor), roleComment(result.defender), judge];
}

async function argue(citation, slot, button) {
  button.disabled = true;
  button.textContent = 'Arguing…';
  try {
    const result = await api('/api/briefs/argue', 'POST', {
      proposition: citation.proposition.slice(-4000), citation: citation.citation, cluster_id: citation.case.cluster_id,
      quote_verdicts: citation.quotes.map(check => check.result.verdict),
    });
    state.argued[citation.id] = result;
    slot.replaceChildren(...argument(result));
  } catch (error) {
    button.disabled = false;
    button.textContent = 'Try the argument again';
    slot.append(node('p', error.message, 'fine error'));
  }
}

function findingCard(citation, parallels) {
  const changed = citation.verdict !== 'CHECKS OUT';
  const card = node('li', undefined, 'trial' + (changed ? ' changed' : ''));
  card.id = 'finding-' + citation.id;
  const text = node('div', undefined, 'trial-text');
  const docket = node('p', undefined, 'trial-docket');
  docket.append(node('span', citation.id), node('span', citation.normalized[0] || citation.citation));
  const title = node('h3', undefined, 'trial-title');
  title.append(propositionLine(citation), ' ', citationLine(citation, parallels));
  text.append(docket, title);
  if (citation.matches.length > 1 && !citation.case) {
    const list = node('ul', undefined, 'candidates');
    for (const match of citation.matches) list.append(externalListItem(match));
    text.append(node('p', 'Cases at this citation:', 'meta'), list);
  }
  const comments = node('div', undefined, 'trial-comments');
  comments.append(codeComment(citation));
  if (citation.case && citation.verdict !== 'NOT FOUND' && citation.proposition.length >= 12) {
    const slot = node('div', undefined, 'argue-slot');
    if (state.argued[citation.id]) {
      slot.append(...argument(state.argued[citation.id]));
    } else if (state.reviewAvailable && !citation.pending_quotes.length) {
      const button = node('button', 'Argue whether it supports the sentence', 'text-button');
      button.type = 'button';
      button.addEventListener('click', () => argue(citation, slot, button));
      slot.append(button);
    }
    comments.append(slot);
  }
  card.append(text, comments);
  return card;
}

function externalListItem(match) {
  const item = node('li');
  item.append(externalLink(match.url, match.case_name), node('span', ' ' + (match.date_filed || '').slice(0, 4), 'meta'));
  return item;
}

function tally(summary) {
  const rows = [['Check out', summary.checks_out, 'good', 'check'], ['Problems', summary.problem, 'bad', 'cross'],
    ['Not found', summary.not_found, 'bad', 'cross'], ['Check by hand', summary.needs_review, 'warn', 'question']];
  if (summary.checking) rows.push(['Checking quotes', summary.checking, 'muted', 'dot']);
  const list = $('tally');
  list.replaceChildren();
  for (const [label, count, theme, glyph] of rows) {
    const row = node('div', undefined, count ? theme : 'zero');
    const term = node('dt');
    term.append(icon(glyph), label);
    row.append(term, node('dd', String(count)));
    list.append(row);
  }
}

function headline(summary) {
  if (!summary.total) return 'No case citations found.';
  const wrong = summary.problem + summary.not_found;
  if (!wrong && !summary.needs_review && !summary.checking) return 'All ' + plural(summary.total, 'citation') + ' check out.';
  if (!wrong && !summary.needs_review) return 'No problems so far. Checking ' + plural(summary.checking, 'quotation set') + '.';
  const parts = [];
  if (wrong) parts.push(plural(wrong, 'citation') + ' to fix');
  if (summary.needs_review) parts.push(summary.needs_review + ' to check by hand');
  const pending = summary.checking ? ' Still checking quotations for ' + summary.checking + '.' : '';
  return parts.join(', ') + ', out of ' + summary.total + '.' + pending;
}

function renderFindings() {
  const report = state.report;
  const primary = report.citations.filter(citation => !citation.parallel_of);
  const shown = state.filter === 'all' ? primary : primary.filter(attention);
  $('findings').replaceChildren(...shown.map(citation =>
    findingCard(citation, report.citations.filter(item => item.parallel_of === citation.id))));
  $('findings-empty').hidden = shown.length > 0 || !primary.length;
  $('show-attention').setAttribute('aria-pressed', String(state.filter === 'attention'));
  $('show-all').setAttribute('aria-pressed', String(state.filter === 'all'));
  $('show-attention').textContent = 'Needs attention (' + primary.filter(attention).length + ')';
  $('show-all').textContent = 'All citations (' + primary.length + ')';
}

function markdown(report) {
  const lines = ['# CourtRoom citation report', '', 'Checked ' + report.checked_at + ' against CourtListener.', '',
    headline(report.summary), ''];
  if (report.note) lines.push('> ' + report.note, '');
  for (const citation of report.citations.filter(item => !item.parallel_of)) {
    lines.push('## ' + citation.id + ' · ' + citation.citation + ' · ' + VERDICT[citation.verdict][0], '');
    if (citation.name_check.cited_name) lines.push('Cited as: ' + citation.name_check.cited_name);
    if (citation.case) lines.push('Case at this citation: ' + citation.case.case_name + ' (' + citation.case.url + ')');
    for (const reason of citation.reasons) lines.push('- ' + reason);
    for (const check of citation.quotes) {
      if (!citation.reasons.some(reason => reason.includes(check.quote))) lines.push('- Quote ' + check.result.verdict.toLowerCase() + ': “' + check.quote + '”');
    }
    for (const quote of citation.unchecked_quotes) lines.push('- Quote not checked (different case): “' + quote + '”');
    lines.push('');
  }
  lines.push('Not legal advice. CourtListener holds most published US opinions but not all; confirm anything flagged before filing.');
  return lines.join('\n');
}

function summarize(citations) {
  const primary = citations.filter(citation => !citation.parallel_of);
  const count = verdict => primary.filter(citation => citation.verdict === verdict).length;
  return { total: primary.length, checks_out: count('CHECKS OUT'), problem: count('PROBLEM'),
    not_found: count('NOT FOUND'), needs_review: count('NEEDS REVIEW'), checking: count('CHECKING') };
}

// Quotations are checked one citation at a time: CourtListener allows 5 opinion requests a minute.
const RETRY_STATUSES = [0, 429, 502, 503, 504];
const pause = seconds => new Promise(resolve => setTimeout(resolve, seconds * 1000));

async function checkPendingQuotes() {
  const run = ++state.run;
  const waiting = () => state.report.citations.filter(citation => citation.pending_quotes.length);
  const progress = $('quote-progress');
  let failures = 0;
  while (state.report && run === state.run && waiting().length) {
    const citation = waiting()[0];
    const left = waiting().length;
    progress.hidden = false;
    progress.textContent = 'Checking quotations against the opinions: ' + plural(left, 'citation') + ' left. ' +
      'CourtListener allows five requests a minute, so this can take a while.';
    const slow = setTimeout(() => {
      if (run === state.run) progress.textContent = 'Waiting for CourtListener’s rate limit: ' + plural(left, 'citation') + ' left.';
    }, 8000);
    try {
      const checked = await api('/api/briefs/quotes', 'POST', { citation });
      if (run !== state.run) return;
      failures = 0;
      state.report.citations = state.report.citations.map(item => item.id === checked.id ? checked : item);
    } catch (error) {
      if (run !== state.run) return;
      if (RETRY_STATUSES.includes(error.status) && failures < 3) {
        failures += 1;  // CourtListener is busy: wait, then carry on by ourselves
        for (let seconds = Math.min(Math.max(error.retryAfter || 60, 15), 90); seconds > 0; seconds -= 1) {
          if (run !== state.run) return;
          progress.textContent = error.message + ' Trying again in ' + seconds + ' s.';
          await pause(1);
        }
        continue;
      }
      progress.textContent = error.message + ' Quotations still marked “checking” were not checked.';
      const retry = node('button', 'Check the rest again', 'text-button');
      retry.type = 'button';
      retry.addEventListener('click', checkPendingQuotes);
      progress.append(' ', retry);
      return;
    } finally {
      clearTimeout(slow);
    }
    state.report.summary = summarize(state.report.citations);
    paintReport();
  }
  if (run === state.run) progress.hidden = true;
}

function showReport(report, scroll = true) {
  state.report = report;
  state.argued = {};
  state.filter = report.summary.total && report.citations.some(attention) ? 'attention' : 'all';
  $('intro').hidden = true;
  $('report').hidden = false;
  $('quote-progress').hidden = true;
  paintReport();
  if (!scroll) return;
  $('report').scrollIntoView({ behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth', block: 'start' });
  $('report-title').focus({ preventScroll: true });
}

function paintReport() {
  const report = state.report;
  $('report-headline').textContent = headline(report.summary);
  const when = new Date(report.checked_at);
  $('report-meta').textContent = (report.origin === 'sample' ? 'Sample brief, recorded from CourtListener on ' : 'Checked against CourtListener on ') +
    when.toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' }) + '.';
  tally(report.summary);
  const notices = [report.note, ...report.warnings].filter(Boolean).map(text => node('p', text, 'notice'));
  if (!state.reviewAvailable && report.summary.total) {
    notices.push(node('p', 'Argued review (Prosecutor, Defender, Judge) is off on this server: it needs a model key. The four code checks above do not.', 'meta'));
  }
  $('notices').replaceChildren(...notices);
  renderFindings();
  if (state.exportUrl) URL.revokeObjectURL(state.exportUrl);
  state.exportUrl = URL.createObjectURL(new Blob([markdown(report)], { type: 'text/markdown' }));
  $('export').href = state.exportUrl;
  $('export').download = 'courtroom-report-' + report.checked_at.slice(0, 10) + '.md';
  const empty = !report.summary.total;
  $('tally').hidden = empty;
  document.querySelector('.filters').hidden = empty;
  $('export').hidden = empty;
  remember(report);
}

// The last report survives a reload or Back in this tab only (sessionStorage). Nothing leaves the browser.
const SAVED = 'courtroom-last-report';
function remember(report) {
  try {
    if (report.origin === 'live') sessionStorage.setItem(SAVED, JSON.stringify(report));
  } catch { /* storage full or blocked: keep working without it */ }
}

function restore() {
  try {
    const report = JSON.parse(sessionStorage.getItem(SAVED) || 'null');
    if (!report || !Array.isArray(report.citations)) return false;
    if (!$('brief-text').value) $('brief-text').value = report.text;
    updateCount();
    showReport(report, false);
    return true;
  } catch {
    return false;
  }
}

function reset() {
  const checking = state.report && state.report.citations.some(citation => citation.pending_quotes.length);
  if (checking && !confirm('Quotations are still being checked. Start a new check and drop this report?')) return;
  state.report = null;
  state.run += 1;
  try { sessionStorage.removeItem(SAVED); } catch { /* ignore */ }
  $('report').hidden = true;
  $('intro').hidden = false;
  updateCount();
  status('');
  history.replaceState(null, '', '/app');
  $('brief-text').focus();
  $('brief-text').select();  // the old brief stays until you paste over it
}

/* Wiring */

$('brief-text').addEventListener('input', () => {
  updateCount();
  if ($('brief-status').classList.contains('error')) status('');
});
$('brief-text').addEventListener('paste', () => setTimeout(() => {
  if ($('brief-text').value.length >= MAX_CHARS) {
    status('The text stops at 64,000 characters (about 50 pages); anything past that was not pasted. Check the rest separately.');
  }
}));
$('brief-form').addEventListener('submit', checkBrief);
$('brief-file').addEventListener('change', event => takeFile(event.target.files[0]));
$('run-sample').addEventListener('click', openSample);
$('new-check').addEventListener('click', reset);
$('show-attention').addEventListener('click', () => { state.filter = 'attention'; renderFindings(); });
$('show-all').addEventListener('click', () => { state.filter = 'all'; renderFindings(); });
const ask = $('brief-form');
ask.addEventListener('dragover', event => { event.preventDefault(); ask.classList.add('dropping'); });
ask.addEventListener('dragleave', () => ask.classList.remove('dropping'));
ask.addEventListener('drop', event => {
  event.preventDefault();
  ask.classList.remove('dropping');
  takeFile(event.dataTransfer.files[0]);
});
updateCount();

const health = api('/api/health').then(info => {
  state.live = info.courtlistener_configured;
  state.reviewAvailable = info.review_available;
  $('service').dataset.state = state.live ? 'ready' : 'unavailable';
  $('service-label').textContent = state.live ? 'CourtListener connected' : 'Live checks off';
  if (!state.live) status('Live checks are off on this server: it has no CourtListener token. The sample brief still works.');
}).catch(() => {
  $('service').dataset.state = 'unavailable';
  $('service-label').textContent = 'Offline';
});

if (location.hash === '#sample') {
  health.finally(openSample);
} else if (restore()) {
  health.then(() => { if (state.live && state.report) checkPendingQuotes(); });
}
