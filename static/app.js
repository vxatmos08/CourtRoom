const $ = id => document.getElementById(id);
const state = { active: null, busy: false, citation: null, readVersion: 0, nextClaim: 0, reportUrl: null };
let sample = null;
let lastSource = null;
let retryCase = null;
const initialCaseBody = $('case-body').firstElementChild.cloneNode(true);

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}

function status(id, message, error = false) {
  $(id).textContent = message;
  $(id).classList.toggle('error', error);
}

async function api(path, method = 'GET', data, signal) {
  const options = { method, signal };
  if (data !== undefined) {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify(data);
  }
  let response;
  try {
    response = await fetch(path, options);
  } catch {
    throw new Error('Could not reach CourtRoom. Try again.');
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    if (Array.isArray(body.detail)) {
      const problem = body.detail[0];
      throw new Error(problem.loc.slice(1).join(' · ') + ': ' + problem.msg);
    }
    throw new Error(typeof body.detail === 'string' ? body.detail : 'Request failed (HTTP ' + response.status + ').');
  }
  return response.json();
}

function safeLink(url, label) {
  try {
    const parsed = new URL(url);
    if (['http:', 'https:'].includes(parsed.protocol) && !parsed.username && !parsed.password) {
      const anchor = node('a', label);
      anchor.href = parsed.href;
      anchor.target = '_blank';
      anchor.rel = 'noopener noreferrer';
      return anchor;
    }
  } catch {
    // Some failed citations contain only an identifier or invalid input.
  }
  return node('span', label);
}

const tabs = ['tab-research', 'tab-audit'];
function activateTab(id) {
  for (const tab of tabs) {
    const enabled = id === tab;
    $(tab).setAttribute('aria-selected', enabled);
    $(tab).tabIndex = enabled ? 0 : -1;
    $($(tab).getAttribute('aria-controls')).hidden = !enabled;
  }
}
$('audit-link').addEventListener('click', event => {
  event.preventDefault();
  activateTab('tab-audit');
  $('intake').scrollIntoView({ block: 'start' });
  $('tab-audit').focus({ preventScroll: true });
});
for (const [index, tab] of tabs.entries()) {
  $(tab).addEventListener('click', () => activateTab(tab));
  $(tab).addEventListener('keydown', event => {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return;
    const next = tabs[event.key === 'Home' ? 0 : event.key === 'End' ? 1 : 1 - index];
    event.preventDefault();
    activateTab(next);
    $(next).focus();
  });
}

function updateButtons() {
  const count = $('claims').children.length;
  $('submit-case').disabled = state.busy || !count;
  $('demo-button').disabled = state.busy;
  $('play-trial').disabled = state.busy;
  $('step-trial').disabled = state.busy;
  $('reset-trial').disabled = state.busy;
  if ($('empty-demo-button')) $('empty-demo-button').disabled = state.busy;
  $('add-claim').disabled = count >= 4;
  $('review-help').textContent = state.busy ? 'A case is running.' : count ? '' : 'Add a claim to start.';
  $('review-help').hidden = !$('review-help').textContent;
  for (const [index, row] of Array.from($('claims').children).entries()) {
    row.querySelector('legend').textContent = 'Claim ' + (index + 1);
    row.querySelector('button').setAttribute('aria-label', 'Remove claim ' + (index + 1));
  }
}

function addClaim(values = {}, focus = false) {
  if ($('claims').children.length >= 4) {
    status('editor-status', 'Each case can contain up to four claims.', true);
    return;
  }
  const id = 'claim-' + (++state.nextClaim);
  const row = node('fieldset', undefined, 'claim-fields');
  row.dataset.claim = id;
  row.append(node('legend'));
  for (const [key, label, minimum, maximum] of [
    ['claim', 'Claim', 12, 1500],
    ['citation', 'Source URL or DOI', 4, 2048],
    ['quote', 'Quote to check', 12, 2000],
  ]) {
    const name = id + '-' + key;
    const input = node(key === 'citation' ? 'input' : 'textarea');
    input.id = name;
    input.name = key;
    input.required = true;
    input.minLength = minimum;
    input.maxLength = maximum;
    input.value = values[key] || '';
    if (input.tagName === 'TEXTAREA') input.rows = 2;
    const fieldLabel = node('label', label);
    fieldLabel.htmlFor = name;
    row.append(fieldLabel, input);
  }
  const remove = node('button', 'Remove claim', 'text-button');
  remove.type = 'button';
  remove.addEventListener('click', () => {
    const nextRow = row.nextElementSibling || row.previousElementSibling;
    row.remove();
    updateButtons();
    (nextRow?.querySelector('button') || $('add-claim')).focus();
  });
  row.append(remove);
  $('claims').append(row);
  updateButtons();
  if (focus) $(id + '-claim').focus();
}

function extractClaims(answer) {
  const blocks = answer.split(/\n\s*\n|\n(?=\s*(?:\d+[.)]|[-*])\s)/);
  const claims = [];
  for (const block of blocks) {
    const links = Array.from(block.matchAll(/https?:\/\/[^\s<>"”]+|(?<![\w/])10\.\d{4,9}\/[^\s<>"”]+/gi));
    const quotes = Array.from(block.matchAll(/"([^"\n]+)"|“([^”\n]+)”/g));
    for (const [index, link] of links.entries()) {
      const quote = quotes[index] || (links.length === 1 ? quotes[0] : null);
      const claim = block.split(/\n(?=\s*(?:Sources|References|Citations)\b)/i)[0]
        .replace(/\[[^\]]+\]\([^)]+\)/g, '').replace(/https?:\/\/[^\s]+/gi, '')
        .replace(/^\s*(?:\d+[.)]|[-*])\s+/, '').trim();
      let citation = link[0].replace(/[.,;:\]]+$/, '');
      const openParens = (citation.match(/\(/g) || []).length;
      let closeParens = (citation.match(/\)/g) || []).length;
      while (citation.endsWith(')') && closeParens > openParens) {
        citation = citation.slice(0, -1);
        closeParens--;
      }
      claims.push({ claim: claim.slice(0, 1500),
        citation: citation.slice(0, 2048),
        quote: (quote?.[1] || quote?.[2] || '').slice(0, 2000) });
    }
  }
  return claims;
}

$('add-claim').addEventListener('click', () => addClaim({}, true));
$('extract').addEventListener('click', () => {
  const claims = extractClaims($('answer').value);
  const space = 4 - $('claims').children.length;
  if (!claims.length) {
    status('editor-status', 'No URLs or DOIs found. Add a claim manually or include citation links in your answer.', true);
    return;
  }
  for (const claim of claims.slice(0, space)) addClaim(claim);
  const added = claims.slice(0, space);
  status('editor-status', added.length
    ? 'Added ' + added.length + ' claim(s). Review the pairings and fill in any missing quotes.' +
      (claims.length > space ? ' Additional citations exceed the four-claim limit.' : '')
    : 'The case already has four claims. Remove one to add another citation.', !added.length);
});

$('sample-text').addEventListener('click', async () => {
  try {
    sample ||= await api('/api/demo');
    $('answer').value = sample.answer;
    status('editor-status', 'Sample answer loaded. Run the sample case above to use its bundled evidence.');
    $('answer').focus();
  } catch (error) {
    status('editor-status', error.message, true);
  }
});

function credibilityDetails(credibility) {
  const c = credibility;
  const details = node('details', undefined, 'details meta');
  details.append(node('summary', 'Credibility signals · ' + c.score + '/100'));
  const list = node('ul');
  for (const label of [
    'Domain type: ' + c.domain_type.replaceAll('_', ' '),
    'Publisher: ' + (c.publisher || 'Unknown'),
    'Venue: ' + (c.venue || 'Unknown'),
    'Year: ' + (c.publication_year ?? 'Unknown'),
    'Citations: ' + (c.citation_count ?? 'Unknown'),
    'Peer review: ' + (c.peer_reviewed === null ? 'Unknown' : c.peer_reviewed ? 'Yes' : 'No'),
    'Retraction: ' + (c.retraction_flag === null ? 'Unknown' : c.retraction_flag ? 'Flagged' : 'No flag reported'),
    ...c.reasons, c.caveat,
  ]) list.append(node('li', label));
  details.append(list);
  return details;
}

$('search-form').addEventListener('submit', async event => {
  event.preventDefault();
  $('search-button').disabled = true;
  $('search-retry').hidden = true;
  $('sources').replaceChildren();
  $('reader').hidden = true;
  ++state.readVersion;
  status('search-status', 'Searching scholarly registries…');
  try {
    const data = await api('/api/search_sources', 'POST', { query: $('query').value.trim(), limit: 5 });
    const unavailable = data.warnings.filter(warning => !warning.includes('not configured'));
    const providerFailed = Object.values(data.provider_status).some(value =>
      value !== 'ok' && !value.includes('not configured'));
    if (!data.sources.length && providerFailed) $('search-retry').hidden = false;
    status('search-status', (data.sources.length ? data.sources.length + ' ranked sources.' :
      'No sources found. Try a more specific question.') + (unavailable.length ? ' ' + unavailable.join(' · ') : ''));
    for (const {source, credibility} of data.sources) {
      const card = node('article', undefined, 'source-card');
      const heading = node('h3');
      heading.append(safeLink(source.url, source.title));
      const read = node('button', 'Read source', 'text-button');
      read.type = 'button';
      read.addEventListener('click', () => readSource(source));
      card.append(heading, node('p', source.provider + (source.year ? ' · ' + source.year : ''), 'meta'),
        credibilityDetails(credibility), read);
      $('sources').append(card);
    }
  } catch (error) {
    status('search-status', error.message, true);
    $('search-retry').hidden = false;
  } finally {
    $('search-button').disabled = false;
  }
});
$('search-retry').addEventListener('click', () => $('search-form').requestSubmit());
$('reader-retry').addEventListener('click', () => {
  if (lastSource) readSource(lastSource);
});

async function readSource(source) {
  lastSource = source;
  const version = ++state.readVersion;
  $('reader').hidden = false;
  $('reader-title').textContent = source.title;
  $('reader-text').hidden = true;
  $('reader-text').value = '';
  $('use-passage').hidden = true;
  $('reader-retry').hidden = true;
  status('reader-status', 'Fetching readable source text…');
  $('reader').scrollIntoView({ block: 'nearest' });
  try {
    const result = await api('/api/fetch_source', 'POST', { url_or_doi: source.url });
    if (state.readVersion !== version) return;
    if (result.status !== 'OK') {
      status('reader-status', result.status.replaceAll('_', ' ') + ' · ' + result.detail, true);
      $('reader-retry').hidden = result.status !== 'UNREACHABLE';
      return;
    }
    state.citation = source.url;
    $('reader-text').value = result.text;
    $('reader-text').hidden = false;
    $('use-passage').hidden = false;
    status('reader-status', 'Select a passage below, then add it to a claim.' +
      (result.truncated ? ' Source text was truncated.' : ''));
  } catch (error) {
    if (state.readVersion === version) {
      status('reader-status', error.message, true);
      $('reader-retry').hidden = false;
    }
  }
}

$('use-passage').addEventListener('click', () => {
  const reader = $('reader-text');
  const selection = reader.value.slice(reader.selectionStart, reader.selectionEnd).trim();
  if (selection.length < 12) {
    status('reader-status', 'Select at least 12 characters from the source text first.', true);
    return;
  }
  addClaim({ citation: state.citation, quote: selection.slice(0, 2000) }, true);
});

const signs = { good: '✓', bad: '×', warn: '?' };

function icon(theme) {
  const sign = node('span', signs[theme], 'check-icon ' + theme);
  sign.setAttribute('aria-hidden', 'true');
  return sign;
}

function badge(label, theme) {
  const chip = node('span', undefined, 'badge ' + theme);
  chip.append(icon(theme), label);
  return chip;
}

function sourceAddress(trial) {
  const value = trial.fetched.url || trial.claim.citation;
  try {
    const url = new URL(/^10\.\d+\//.test(value) ? 'https://doi.org/' + value : value);
    return { url: url.href, label: url.hostname || value };
  } catch {
    return { url: '', label: value };
  }
}

function trialCard(trial, index, batchIndex) {
  const check = trial.quote_check;
  const ruling = trial.ruling;
  const missing = check.verdict === 'NOT FOUND';
  const unreachable = check.verdict === 'SOURCE UNREACHABLE';
  const unsure = unreachable || ruling.basis === 'unavailable' ||
    ruling.verdict === 'PARTIALLY SUPPORTED';
  const theme = unsure ? 'warn' : ruling.verdict === 'SUPPORTED' ? 'good' : 'bad';
  const card = node('article', undefined, 'trial' + (missing ? ' invented' : ''));
  card.style.setProperty('--delay', (batchIndex * 150) + 'ms');
  const heading = node('header', undefined, 'trial-heading');
  const title = node('h4', trial.claim.claim, 'trial-title');
  title.id = 'reviewed-claim-' + (index + 1);
  card.setAttribute('aria-labelledby', title.id);
  heading.append(node('p', 'Claim ' + (index + 1), 'claim-number'),
    badge(theme === 'good' ? 'Upheld' : theme === 'bad' ? 'Rejected' : 'Unverifiable', theme), title);
  const evidence = node('section', undefined, 'trial-section');
  const source = sourceAddress(trial);
  const sourceLink = safeLink(source.url, source.label);
  sourceLink.className = 'source-link';
  if (sourceLink.tagName === 'A') sourceLink.title = trial.source.title;
  evidence.append(node('h5', 'Evidence'), sourceLink);
  if (trial.source.title !== source.label) evidence.append(node('p', trial.source.title, 'meta'));
  const citation = node('blockquote', undefined, 'quote');
  citation.setAttribute('aria-label', 'Submitted quote');
  citation.append(trial.claim.quote);
  evidence.append(citation);
  const checks = node('ol', undefined, 'check-line');
  checks.setAttribute('aria-label', 'Evidence checks');
  const bundled = trial.evidence_origin === 'sample_snapshot';
  const quoteFound = check.verdict === 'VERIFIED';
  const fetchStatus = trial.fetched.status;
  const readable = fetchStatus === 'OK';
  const checksData = [
    ['URL loads', bundled ? 'warn' : readable ? 'good' : 'warn',
      bundled ? 'Bundled evidence' : readable ? 'Loaded' : fetchStatus.replaceAll('_', ' ').toLowerCase()],
    ['Quote on page', quoteFound ? 'good' : missing ? 'bad' : 'warn',
      quoteFound ? 'Exact match' : missing ? 'Not found' : unreachable ? 'Could not check' : 'Similar wording'],
    ['Supports claim', theme, theme === 'good' ? 'Supported' : theme === 'bad' ? 'Rejected' :
      ruling.verdict === 'PARTIALLY SUPPORTED' ? 'Partly supported' : 'Could not verify'],
  ];
  for (const [label, color, outcome] of checksData) {
    const step = node('li');
    step.append(icon(color), node('span', label), node('strong', outcome));
    checks.append(step);
  }
  evidence.append(checks);
  if (missing) {
    const reason = node('p', 'Quote not found on the page.', 'quote-reason');
    if (bundled) reason.append(' Checked against the bundled excerpt.');
    evidence.append(reason);
  }
  if (check.matched_passage !== null) {
    const context = Array.from(trial.fetched.text);
    const passage = node('blockquote', undefined, 'quote');
    passage.append(context.slice(Math.max(0, check.start - 65), check.start).join(''),
      node('mark', check.matched_passage), context.slice(check.end, check.end + 65).join(''));
    const match = node('details', undefined, 'details');
    match.append(node('summary', 'Matched passage'), passage, node('p', check.explanation, 'meta'),
      node('p', 'Characters ' + check.start + '–' + check.end + ' (end excluded)', 'meta'));
    evidence.append(match);
  }
  evidence.append(credibilityDetails(trial.credibility));
  const roles = node('details', undefined, 'details trial-section');
  roles.append(node('summary', 'Prosecution and defense'));
  for (const role of [trial.prosecutor, trial.defender]) {
    roles.append(node('h5', role.role === 'Prosecutor' ? 'Prosecution' : 'Defense'),
      node('p', role.content?.argument || role.error || 'Unavailable'));
  }
  const judgment = node('section', undefined, 'trial-section ruling');
  judgment.append(node('h5', 'Ruling'), node('p', ruling.ruling),
    node('p', ruling.verdict + ' · ' + Math.round(ruling.confidence * 100) + '% confidence · ' +
      ruling.basis.replaceAll('_', ' '), 'meta'));
  for (const guard of ruling.guardrails) judgment.append(node('p', guard, 'meta'));
  const trace = node('details', undefined, 'details meta');
  trace.append(node('summary', 'Review trace'));
  const steps = node('ol');
  for (const step of trial.trace) steps.append(node('li', step));
  trace.append(steps);
  card.append(heading, evidence, roles, judgment, trace);
  return card;
}

function renderCase(caseFile) {
  const current = $('case-body');
  const summary = caseFile.summary;
  const ending = caseFile.status !== 'running';
  const evidence = caseFile.evidence_origin === 'sample_snapshot' ? 'Bundled sample evidence' : 'Live source fetch';
  const progress = summary.completed + ' of ' + summary.total + ' claims reviewed · ' +
    caseFile.status + ' · ' + caseFile.mode + ' model · ' + evidence;
  if ($('case-status').textContent !== progress) status('case-status', progress, caseFile.status === 'error');
  const stage = caseFile.status === 'complete' ? 3 :
    summary.completed > 0 ? (summary.completed >= summary.total / 2 ? 2 : 1) : 0;
  paintProgress(stage, ending);
  $('stop').hidden = ending;
  $('export').hidden = !ending;
  const revision = [caseFile.id, caseFile.status, caseFile.mode, summary.completed].join(':');
  if (current.dataset.revision === revision) return;
  if (state.reportUrl) URL.revokeObjectURL(state.reportUrl);
  state.reportUrl = caseFile.markdown
    ? URL.createObjectURL(new Blob([caseFile.markdown], { type: 'text/markdown' })) : null;
  $('export').href = state.reportUrl || '/api/cases/' + caseFile.id + '/export';
  $('export').download = 'courtroom-' + caseFile.id + '.md';
  current.dataset.revision = revision;
  if (current.dataset.case !== caseFile.id) {
    current.dataset.case = caseFile.id;
    current.replaceChildren(node('h3', caseFile.title, 'case-title'), node('div', undefined, 'stats'),
      node('div', undefined, 'case-notices'), node('div', undefined, 'trial-list'));
  }
  const stats = current.querySelector('.stats');
  stats.replaceChildren();
  for (const [label, count] of [
    ['Verified', summary.verified], ['Similar', summary.paraphrased],
    ['Missing', summary.not_found], ['Unreachable', summary.source_unreachable],
  ]) {
    const stat = node('div', undefined, 'stat');
    stat.append(node('strong', count), label);
    stats.append(stat);
  }
  const notices = current.querySelector('.case-notices');
  notices.replaceChildren(...caseFile.warnings.map(warning => node('p', warning, 'meta')));
  if (caseFile.error) notices.append(node('p', caseFile.error, 'status-text error'));
  const trials = current.querySelector('.trial-list');
  const shownCount = trials.children.length;
  for (const [batchIndex, trial] of caseFile.trials.slice(shownCount).entries()) {
    trials.append(trialCard(trial, shownCount + batchIndex, batchIndex));
  }
  document.dispatchEvent(new CustomEvent('courtroom:case', { detail: caseFile }));
}

function paintProgress(stage, ended = false) {
  $('case-progress').hidden = false;
  for (const [index, item] of Array.from($('case-progress').children).entries()) {
    item.classList.toggle('done', index < stage);
    if (index === stage && !ended) item.setAttribute('aria-current', 'step');
    else item.removeAttribute('aria-current');
  }
}

function offerRetry(callback) {
  retryCase = callback;
  $('case-retry').hidden = !callback;
}

async function pollCase(id, restart) {
  let failures = 0;
  while (state.active === id) {
    await new Promise(resolve => setTimeout(resolve, 850));
    if (state.active !== id) return;
    let result;
    try {
      result = await api('/api/cases/' + id);
    } catch {
      if (state.active !== id) return;
      status('case-status', 'Could not read case progress. Retrying…', true);
      if (++failures < 3) continue;
      status('case-status', 'Could not read case progress. Retry to reconnect.', true);
      offerRetry(() => pollCase(id, restart));
      return;
    }
    if (state.active !== id) return;
    renderCase(result);
    failures = 0;
    if (result.status !== 'running') {
      state.active = null;
      state.busy = false;
      updateButtons();
      if (result.status === 'error') offerRetry(restart);
      return result;
    }
  }
}

async function startCase(path, data) {
  if (state.busy) return;
  state.busy = true;
  updateButtons();
  offerRetry(null);
  $('export').hidden = true;
  paintProgress(0);
  status('case-status', 'Reading sources and preparing the review…');
  $('file-title').scrollIntoView({ block: 'nearest' });
  try {
    const created = await api(path, 'POST', data);
    state.active = created.id;
    renderCase(created);
    const restart = () => startCase(path, data);
    if (created.status === 'running') await pollCase(created.id, restart);
    else if (created.status === 'error') offerRetry(restart);
  } catch (error) {
    status('case-status', error.message, true);
    paintProgress(0, true);
    offerRetry(() => startCase(path, data));
  } finally {
    if (!state.active || $('stop').hidden) {
      state.active = null;
      state.busy = false;
      updateButtons();
    }
  }
}

const startDemo = () => startCase('/api/cases/demo', { force_mock: $('mock').checked });
$('demo-button').addEventListener('click', startDemo);
$('empty-demo-button').addEventListener('click', startDemo);
document.addEventListener('courtroom:reset', () => {
  if (state.busy) return;
  const caseBody = $('case-body');
  caseBody.replaceChildren(initialCaseBody.cloneNode(true));
  delete caseBody.dataset.revision;
  delete caseBody.dataset.case;
  if (state.reportUrl) URL.revokeObjectURL(state.reportUrl);
  state.reportUrl = null;
  $('empty-demo-button').addEventListener('click', startDemo);
  $('case-progress').hidden = true;
  $('export').hidden = true;
  $('stop').hidden = true;
  offerRetry(null);
  status('case-status', '');
  updateButtons();
});
$('case-retry').addEventListener('click', () => {
  const retry = retryCase;
  offerRetry(null);
  retry?.();
});
$('case-form').addEventListener('submit', event => {
  event.preventDefault();
  const claims = Array.from($('claims').children, row => ({
    id: row.dataset.claim,
    claim: row.querySelector('[name=claim]').value.trim(),
    citation: row.querySelector('[name=citation]').value.trim(),
    quote: row.querySelector('[name=quote]').value.trim(),
  }));
  if (claims.some(claim => claim.claim.length < 12 || claim.citation.length < 4 || claim.quote.length < 12)) {
    status('editor-status', 'Enter a claim, citation and quote for each row.', true);
    return;
  }
  const title = (!$('research').hidden && $('query').value.trim().slice(0, 150)) || 'Citation review';
  startCase('/api/cases', { title: title.length >= 3 ? title : 'Citation review', claims, force_mock: $('mock').checked });
});
$('stop').addEventListener('click', async () => {
  const id = state.active;
  if (!id) return;
  $('stop').disabled = true;
  try {
    const result = await api('/api/cases/' + id, 'DELETE');
    offerRetry(null);
    renderCase(result);
    state.active = null;
    state.busy = false;
    updateButtons();
  } catch (error) {
    status('case-status', error.message, true);
  } finally {
    $('stop').disabled = false;
  }
});

function modelStatus(label, phase) {
  $('provider-label').textContent = label;
  $('provider').dataset.state = phase;
}

$('mock').addEventListener('change', () => {
  if ($('provider').dataset.available === 'true') {
    modelStatus($('mock').checked ? 'Scripted mode' : 'Model ready', $('mock').checked ? 'scripted' : 'ready');
  }
});

api('/api/health', 'GET', undefined, AbortSignal.timeout(4400)).then(health => {
  const live = health.courtroom_mode === 'live';
  $('provider').dataset.available = String(live);
  modelStatus(live && !$('mock').checked ? 'Model ready' : 'Scripted mode',
    live && !$('mock').checked ? 'ready' : 'scripted');
  if (health.hosted_demo) {
    $('mock').checked = true;
    $('mock').disabled = true;
    document.querySelector('.model-note').textContent =
      'Live mode is available when running CourtRoom locally with a model key.';
  }
}).catch(() => {
  modelStatus('Model unavailable', 'unavailable');
});
