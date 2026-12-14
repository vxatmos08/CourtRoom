const $ = id => document.getElementById(id);
const state = { active: null, busy: false, citation: null, readVersion: 0, nextClaim: 0, reportUrl: null };
let sample = null;
let lastSource = null;
let retryCase = null;
let searchSources = 'OpenAlex and Crossref';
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

function primaryAction() {
  const claims = $('claims').children.length;
  if (claims) return ['review', 'Review ' + claims + (claims === 1 ? ' claim' : ' claims'),
    'Your claims are ready below. Review them, or edit them first.'];
  if ($('query').value.trim()) return ['search', 'Find sources',
    'CourtRoom searches ' + searchSources + ', then you choose a passage to check.'];
  return ['sample', 'Run sample case', 'Leave this blank to run the sample case, or enter a question to find sources.'];
}

function updateButtons() {
  const count = $('claims').children.length;
  const [, label, help] = primaryAction();
  $('play-trial').textContent = label;
  $('query-help').textContent = help;
  $('submit-case').disabled = state.busy || !count;
  $('play-trial').disabled = state.busy;
  $('reset-trial').disabled = state.busy;
  $('reset-trial').hidden = !($('query').value.trim() || count || $('case-body').dataset.case);
  if ($('empty-demo-button')) {
    $('empty-demo-button').disabled = state.busy;
    $('empty-demo-button').hidden = count > 0;
  }
  $('add-claim').disabled = count >= 4;
  $('review-help').textContent = state.busy ? 'A case is running.' : count >= 4 ? 'Limit: four claims per case.' :
    count ? '' : 'Add a claim to start.';
  $('review-help').hidden = !$('review-help').textContent;
  for (const [index, row] of Array.from($('claims').children).entries()) {
    row.querySelector('legend').textContent = 'Claim ' + (index + 1);
    row.querySelector('button').setAttribute('aria-label', 'Remove claim ' + (index + 1));
  }
}
$('query').addEventListener('input', updateButtons);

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

function hostOf(url) {
  try { return new URL(url).hostname.replace(/^www\./, ''); } catch { return url; }
}

function resultEntry(source, credibility) {
  const entry = node('li', undefined, 'result');
  const provider = { exa: 'Exa', openalex: 'OpenAlex', crossref: 'Crossref', tavily: 'Tavily' }[source.provider] || source.provider;
  const where = [hostOf(source.url), source.venue, source.year, 'via ' + provider].filter(Boolean);
  const heading = node('h3', undefined, 'result-title');
  heading.append(safeLink(source.url, source.title));
  entry.append(node('p', where.join(' · '), 'result-host mono'), heading);
  const passages = source.highlights?.length ? source.highlights : source.snippet ? [source.snippet.slice(0, 600)] : [];
  for (const text of passages.slice(0, 3)) {
    const passage = node('div', undefined, 'passage');
    const check = node('button', 'Check this passage', 'text-button');
    check.type = 'button';
    check.addEventListener('click', () => {
      addClaim({ citation: source.url, quote: text.slice(0, 2000) }, true);
      status('editor-status', 'Passage added. Write the claim it is meant to support, then start the review.');
    });
    passage.append(node('blockquote', '“' + text + '”'), check);
    entry.append(passage);
  }
  const read = node('button', 'Read full source', 'button');
  read.type = 'button';
  read.addEventListener('click', () => readSource(source));
  const actions = node('div', undefined, 'row');
  actions.append(read, credibilityDetails(credibility));
  entry.append(actions);
  return entry;
}

$('search-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (state.searching) return;
  state.searching = true;
  $('search-retry').hidden = true;
  $('sources').replaceChildren();
  $('reader').hidden = true;
  ++state.readVersion;
  status('search-status', 'Searching ' + searchSources + '…');
  try {
    const data = await api('/api/search_sources', 'POST', { query: $('query').value.trim(), limit: 5 });
    const unavailable = data.warnings.filter(warning => !warning.includes('not configured'));
    const providerFailed = Object.values(data.provider_status).some(value =>
      value !== 'ok' && !value.includes('not configured'));
    if (!data.sources.length && providerFailed) $('search-retry').hidden = false;
    status('search-status', (data.sources.length ? plural(data.sources.length, 'source', 'sources') + ', ranked by credibility signals.' :
      'No sources found. Try a more specific question.') + (unavailable.length ? ' ' + unavailable.join(' · ') : ''));
    for (const {source, credibility} of data.sources) $('sources').append(resultEntry(source, credibility));
  } catch (error) {
    status('search-status', error.message, true);
    $('search-retry').hidden = false;
  } finally {
    state.searching = false;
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

const QUOTE = {
  'VERIFIED': ['Verified', 'good', 'check'], 'PARAPHRASED': ['Paraphrased', 'warn', 'approx'],
  'NOT FOUND': ['Not found', 'bad', 'cross'], 'SOURCE UNREACHABLE': ['Source unreachable', 'warn', 'question'],
};
const GLYPH = { good: 'check', bad: 'cross', warn: 'question', muted: 'dot' };
const VERDICT = {
  'SUPPORTED': 'Supported', 'PARTIALLY SUPPORTED': 'Partially supported',
  'UNSUPPORTED': 'Unsupported', 'MISCITED': 'Miscited',
};
const GUARDS = {
  NOT_FOUND_LOCK: 'Set by code: the quotation was not found, so the Judge cannot rule it supported.',
  UNREACHABLE_LOCK: 'Set by code: the source could not be read, so support cannot be asserted.',
  RETRACTION_LOCK: 'Set by code: the source is flagged as retracted, so it cannot support the claim.',
  MODEL_FAILURE: 'The debate did not complete, so support was not assessed.',
  FUZZY_LIMIT: 'Capped by code: similar wording is not a verified quotation.',
  LIMITED_CONTEXT: 'Confidence capped at 60%: only the supplied excerpt was assessed.',
};
const guardText = guard => GUARDS[guard.split(':')[0]] || guard;
const quoteLabel = verdict => (QUOTE[verdict] || [verdict])[0];
const verdictLabel = verdict => VERDICT[verdict] || verdict;

// One reading of each trial, shared by the card, the headline and the Judge's rulings.
function reading(trial) {
  const quote = trial.quote_check.verdict;
  const ruling = trial.ruling;
  const stretched = quote === 'VERIFIED' && ['UNSUPPORTED', 'MISCITED'].includes(ruling.verdict) &&
    ['model', 'mock'].includes(ruling.basis);
  const theme = quote === 'SOURCE UNREACHABLE' || ruling.basis === 'unavailable' ? 'warn' :
    ruling.verdict === 'SUPPORTED' ? 'good' : ruling.verdict === 'PARTIALLY SUPPORTED' ? 'warn' : 'bad';
  return { quote, ruling, stretched, theme, missing: quote === 'NOT FOUND',
    unreachable: quote === 'SOURCE UNREACHABLE', locked: ruling.basis === 'code_guard' };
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

function badge(label, theme, glyph = GLYPH[theme]) {
  const chip = node('span', undefined, 'tag ' + theme);
  chip.append(icon(glyph), label);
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

function passageInContext(trial, wide = 65) {
  const check = trial.quote_check;
  const context = Array.from(trial.fetched.text);
  const before = context.slice(Math.max(0, check.start - wide), check.start).join('');
  const after = context.slice(check.end, check.end + wide).join('');
  const passage = node('blockquote', undefined, 'cited');
  passage.append((before ? '…' + before : '“'), node('mark', check.matched_passage), (after ? after + '…' : '”'));
  return passage;
}

// A redline mark that says what it is to assistive tech, not only by colour and line.
function marked(text, kind) {
  const label = { 'rl-del': 'Struck: ', 'rl-ins': 'Inserted: ', 'rl-dots': 'Unreadable source: ' }[kind];
  const span = node('span', undefined, kind);
  span.append(node('span', label, 'visually-hidden'), text);
  return span;
}

function comment(author, ...parts) {
  const box = node('div', undefined, 'comment');
  box.append(node('p', author, 'author'), ...parts);
  return box;
}

function trialCard(trial, index, batchIndex) {
  const check = trial.quote_check;
  const read = reading(trial);
  const ruling = read.ruling;
  const changed = read.missing || read.stretched || read.unreachable || ruling.verdict !== 'SUPPORTED';
  const card = node('li', undefined, 'trial' + (changed ? ' changed' : ''));
  card.style.setProperty('--delay', (batchIndex * 120) + 'ms');
  const text = node('div', undefined, 'trial-text');
  const docket = node('p', undefined, 'trial-docket');
  const source = sourceAddress(trial);
  const sourceLink = safeLink(source.url, source.label);
  if (sourceLink.tagName === 'A') sourceLink.title = trial.source.title;
  docket.append(node('span', 'CR-' + String(index + 1).padStart(2, '0')), sourceLink);
  const title = node('h4', undefined, 'trial-title');
  title.id = 'reviewed-claim-' + (index + 1);
  card.setAttribute('aria-labelledby', title.id);
  if (read.stretched) title.append(marked(trial.claim.claim, 'rl-del'), ' ', marked(check.matched_passage, 'rl-ins'));
  else title.append(trial.claim.claim);
  text.append(docket, title);

  const bundled = trial.evidence_origin === 'sample_snapshot';
  if (read.missing) {
    const quote = node('blockquote', undefined, 'cited');
    quote.append(marked('“' + trial.claim.quote + '”', 'rl-del'));
    text.append(quote);
  } else if (read.unreachable) {
    text.append(node('blockquote', '“' + trial.claim.quote + '”', 'cited'));
    const address = node('p', undefined, 'cited cited-url');
    address.append(marked(trial.claim.citation, 'rl-dots'));
    text.append(address);
  } else if (check.matched_passage !== null) {
    const passage = passageInContext(trial, read.stretched ? 90 : 65);
    if (read.quote === 'PARAPHRASED') passage.querySelector('mark').className = 'rl-wave';
    if (read.stretched) {
      text.append(node('p', 'Inserted: what the source does say. Narrow the claim to this, or find better evidence.', 'meta'));
    } else {
      text.append(passage);
    }
    const where = node('details', undefined, 'details');
    where.append(node('summary', 'Match details'), node('p', check.explanation),
      node('p', 'Characters ' + check.start + '–' + check.end + ' of the fetched text (end excluded).', 'mono'));
    text.append(where);
  }
  text.append(credibilityDetails(trial.credibility));
  const trace = node('details', undefined, 'details');
  trace.append(node('summary', 'Review trace'));
  const steps = node('ol');
  for (const step of [...trial.trace, ...ruling.guardrails]) steps.append(node('li', step));
  trace.append(steps);
  text.append(trace);

  const notes = node('div', undefined, 'trial-comments');
  const [quoteText, quoteTheme, quoteGlyph] = QUOTE[read.quote] || [read.quote, 'warn', 'question'];
  const codeNote = read.missing ? 'These words are not in the checked source text.' + (bundled ? ' Checked against the bundled excerpt.' : '') :
    read.unreachable ? 'No readable text at this address.' : read.quote === 'PARAPHRASED' ? 'Similar wording only. Not counted as a verified quote.' :
    'Exact wording found in the source.';
  notes.append(comment('Code', badge(quoteText, quoteTheme, quoteGlyph), node('p', codeNote)));
  for (const role of [trial.prosecutor, trial.defender]) {
    const argument = role.content?.argument || role.error;
    if (argument && ruling.basis !== 'code_guard') notes.append(comment(role.role, node('p', argument)));
  }
  const verdictText = ruling.basis === 'unavailable' ? 'Not assessed' : verdictLabel(ruling.verdict);
  const judge = comment(read.locked ? 'Judge · set by code' : 'Judge', badge(verdictText, read.theme), node('p', ruling.ruling));
  judge.append(node('p', read.locked ? 'The Judge cannot override this.' : Math.round(ruling.confidence * 100) + '% confidence', 'fine'));
  for (const guard of ruling.guardrails) judge.append(node('p', guardText(guard), 'fine'));
  notes.append(judge);
  card.append(text, notes);
  return card;
}

const plural = (count, one, many) => count + ' ' + (count === 1 ? one : many);

function caseHeadline(caseFile) {
  const reads = caseFile.trials.map(reading);
  const missing = reads.filter(item => item.missing).length;
  const stretched = reads.filter(item => item.stretched).length;
  const unreachable = reads.filter(item => item.unreachable).length;
  const supported = reads.filter(item => item.ruling.verdict === 'SUPPORTED').length;
  const findings = [];
  if (missing) findings.push(missing === 1 ? '1 quotation is not in its source' : missing + ' quotations are not in their sources');
  if (stretched) findings.push(stretched === 1 ? '1 real quotation is stretched too far' : stretched + ' real quotations are stretched too far');
  if (unreachable) findings.push(plural(unreachable, 'source could not be read', 'sources could not be read'));
  if (supported) findings.push(plural(supported, 'claim is supported', 'claims are supported'));
  if (caseFile.status === 'running') return ['Reviewing ' + plural(caseFile.summary.total, 'claim', 'claims') + '…', findings.join(' · ')];
  if (caseFile.status === 'cancelled') return ['Review stopped', findings.join(' · ')];
  if (!reads.length) return ['No claims were reviewed', ''];
  if (findings.length && (missing || stretched)) return [findings[0] + '.', findings.slice(1).join(' · ')];
  if (supported === reads.length) return [reads.length === 1 ? 'The citation holds up.' : 'Every citation holds up.', ''];
  return [findings[0] ? findings[0] + '.' : 'Review complete.', findings.slice(1).join(' · ')];
}

function quoteTally(summary) {
  const list = node('dl', undefined, 'tally');
  list.setAttribute('aria-label', 'Quote checks, run in code');
  for (const [verdict, count] of [
    ['VERIFIED', summary.verified], ['PARAPHRASED', summary.paraphrased],
    ['NOT FOUND', summary.not_found], ['SOURCE UNREACHABLE', summary.source_unreachable],
  ]) {
    const [label, theme, glyph] = QUOTE[verdict];
    const item = node('div', undefined, theme + (count ? '' : ' zero'));
    const term = node('dt');
    term.append(icon(glyph), label);
    item.append(term, node('dd', count));
    list.append(item);
  }
  return list;
}

function renderCase(caseFile) {
  const current = $('case-body');
  const summary = caseFile.summary;
  const ending = caseFile.status !== 'running';
  const evidence = caseFile.evidence_origin === 'sample_snapshot' ? 'Bundled sample evidence' : 'Live source fetch';
  const mode = { mock: 'scripted responses', live: 'live model', degraded: 'model partly unavailable' }[caseFile.mode] || caseFile.mode;
  const progress = summary.completed + ' of ' + summary.total + ' claims reviewed · ' + mode + ' · ' + evidence;
  if ($('case-status').textContent !== progress) status('case-status', progress, caseFile.status === 'error');
  const stage = caseFile.status === 'complete' ? 4 :
    summary.completed > 0 ? (summary.completed >= summary.total / 2 ? 3 : 2) : 1;
  paintProgress(stage, ending);
  $('stop').hidden = ending;
  $('export').hidden = !ending;
  $('json-link').hidden = !ending || !!caseFile.markdown;
  $('json-link').href = '/api/cases/' + caseFile.id;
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
    const headline = node('h3', undefined, 'case-headline');
    headline.tabIndex = -1;
    const summaryBlock = node('div', undefined, 'case-summary');
    summaryBlock.append(headline, node('p', undefined, 'case-sub'), node('p', caseFile.title, 'case-meta'), node('div', undefined, 'bench'));
    current.replaceChildren(summaryBlock, node('div', undefined, 'case-notices'), node('ol', undefined, 'trial-list'));
  }
  const [headlineText, subText] = caseHeadline(caseFile);
  current.querySelector('.case-headline').textContent = headlineText;
  current.querySelector('.case-sub').textContent = subText;
  current.querySelector('.case-sub').hidden = !subText;
  current.querySelector('.bench').replaceChildren(quoteTally(summary));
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
  $('json-link').hidden = true;
  paintProgress(0);
  status('case-status', 'Reading sources and preparing the review…');
  const stacked = matchMedia('(max-width: 959px)').matches;
  $('case-file').scrollIntoView({ block: stacked ? 'start' : 'nearest',
    behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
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
$('empty-demo-button').addEventListener('click', startDemo);
$('play-trial').addEventListener('click', () => {
  const [action] = primaryAction();
  if (action === 'review') $('case-form').requestSubmit();
  else if (action === 'search') {
    if (!$('search-form').reportValidity()) return;
    activateTab('tab-research');
    $('search-form').requestSubmit();
    $('intake').scrollIntoView({ block: 'start' });
  } else startDemo();
});
$('reset-trial').addEventListener('click', () => {
  $('query').value = '';
  $('query').dispatchEvent(new Event('input'));
  document.dispatchEvent(new CustomEvent('courtroom:reset'));
});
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
  $('json-link').hidden = true;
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

const modeNotes = {
  scripted: 'The Prosecutor, Defender and Judge use scripted text. Nothing is sent to a model. Quote checks still run in code.',
  live: 'Claims and source excerpts go to the configured model provider. Quote checks still run in code.',
  none: 'No model key is configured, so scripted responses are the only option. Quote checks still run in code.',
  hosted: 'This hosted demo uses scripted responses. Run CourtRoom locally with a model key for live arguments.',
  offline: 'CourtRoom could not reach its server, so the model status is unknown.',
};

function syncMode(note) {
  const scripted = $('mock').checked;
  if ($('provider').dataset.available === 'true') {
    modelStatus(scripted ? 'Scripted mode' : 'Live model', scripted ? 'scripted' : 'ready');
    $('mode-note').textContent = modeNotes[scripted ? 'scripted' : 'live'];
  } else if (note) $('mode-note').textContent = modeNotes[note];
}

$('mock').addEventListener('change', () => syncMode());

const health = api('/api/health', 'GET', undefined, AbortSignal.timeout(4400)).then(health => {
  if (health.exa_configured) searchSources = 'Exa, OpenAlex and Crossref';
  updateButtons();
  const live = health.courtroom_mode === 'live' && !health.hosted_demo;
  $('provider').dataset.available = String(live);
  $('mock').disabled = !live;
  $('mock').checked = !live;
  if (live) syncMode();
  else {
    modelStatus('Scripted mode', 'scripted');
    syncMode(health.hosted_demo ? 'hosted' : 'none');
  }
}).catch(() => {
  modelStatus('Server unreachable', 'unavailable');
  syncMode('offline');
});
updateButtons();

// Arrivals from the landing page: /app?q=… searches or audits, /app#sample runs the sample case.
const arrival = new URLSearchParams(location.search).get('q')?.trim();
if (arrival) {
  history.replaceState(null, '', location.pathname + location.hash);
  const looksLikeAnswer = /https?:\/\/|\b10\.\d{4,9}\//.test(arrival) && /["“]/.test(arrival);
  if (looksLikeAnswer) {
    activateTab('tab-audit');
    $('answer').value = arrival.slice(0, 16000);
    $('extract').click();
  } else {
    $('query').value = arrival;
    $('query').dispatchEvent(new Event('input'));
    $('search-form').requestSubmit();
  }
} else if (location.hash === '#sample') {
  history.replaceState(null, '', location.pathname + '#trial');
  health.finally(startDemo);
}
