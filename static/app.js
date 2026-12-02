const $ = id => document.getElementById(id);
const state = { active: null, busy: false, citation: null, readVersion: 0, nextClaim: 0, reportUrl: null };
let sample = null;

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

async function api(path, method = 'GET', data) {
  const options = { method };
  if (data !== undefined) {
    options.headers = { 'Content-Type': 'application/json' };
    options.body = JSON.stringify(data);
  }
  const response = await fetch(path, options);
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
  $('submit-case').disabled = state.busy || !$('claims').children.length;
  $('demo-button').disabled = state.busy;
  $('add-claim').disabled = $('claims').children.length >= 4;
  for (const [index, row] of Array.from($('claims').children).entries()) {
    row.querySelector('legend').textContent = 'Claim ' + (index + 1);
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
    row.remove();
    updateButtons();
    $('add-claim').focus();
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
  $('sources').replaceChildren();
  $('reader').hidden = true;
  ++state.readVersion;
  status('search-status', 'Searching scholarly registries…');
  try {
    const data = await api('/api/search_sources', 'POST', { query: $('query').value.trim(), limit: 5 });
    const unavailable = data.warnings.filter(warning => !warning.includes('not configured'));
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
  } finally {
    $('search-button').disabled = false;
  }
});

async function readSource(source) {
  const version = ++state.readVersion;
  $('reader').hidden = false;
  $('reader-title').textContent = source.title;
  $('reader-text').hidden = true;
  $('reader-text').value = '';
  $('use-passage').hidden = true;
  status('reader-status', 'Fetching readable source text…');
  $('reader').scrollIntoView({ block: 'nearest' });
  try {
    const result = await api('/api/fetch_source', 'POST', { url_or_doi: source.url });
    if (state.readVersion !== version) return;
    if (result.status !== 'OK') {
      status('reader-status', result.status.replaceAll('_', ' ') + ' · ' + result.detail, true);
      return;
    }
    state.citation = source.url;
    $('reader-text').value = result.text;
    $('reader-text').hidden = false;
    $('use-passage').hidden = false;
    status('reader-status', 'Select a passage below, then add it to a claim.' +
      (result.truncated ? ' Source text was truncated.' : ''));
  } catch (error) {
    if (state.readVersion === version) status('reader-status', error.message, true);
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

function badge(verdict) {
  const theme = ['SUPPORTED', 'VERIFIED'].includes(verdict) ? 'good' :
    ['PARAPHRASED', 'PARTIALLY SUPPORTED'].includes(verdict) ? 'warn' : 'bad';
  return node('span', verdict, 'badge ' + theme);
}

function trialCard(trial, index, open) {
  const card = node('details', undefined, 'trial');
  card.dataset.trial = trial.claim.id;
  card.open = open;
  const summary = node('summary');
  summary.append(node('span', 'Claim ' + (index + 1), 'trial-title'), badge(trial.ruling.verdict));
  const claim = node('p', trial.claim.claim);
  const evidence = node('section', undefined, 'trial-section');
  evidence.append(node('h3', 'Source and quote check'),
    safeLink(trial.claim.citation, trial.source.title),
    node('p', 'Fetch status: ' + trial.fetched.status.replaceAll('_', ' '), 'meta'),
    credibilityDetails(trial.credibility), node('p', 'Submitted quote: ' + trial.claim.quote),
    badge(trial.quote_check.verdict), node('p', trial.quote_check.explanation, 'meta'));
  const check = trial.quote_check;
  if (check.matched_passage !== null) {
    // The API uses Python code point offsets. Array.from also counts Unicode code points.
    const context = Array.from(trial.fetched.text);
    const passage = node('blockquote');
    passage.append(context.slice(Math.max(0, check.start - 65), check.start).join(''),
      node('mark', check.matched_passage), context.slice(check.end, check.end + 65).join(''));
    evidence.append(passage, node('p', 'Characters ' + check.start + '–' + check.end + ' (end excluded)', 'meta'));
  }
  const roles = node('section', undefined, 'trial-section');
  roles.append(node('h3', 'Arguments'));
  for (const role of [trial.prosecutor, trial.defender]) {
    const paragraph = node('p');
    paragraph.append(node('strong', role.role + ' · ' + role.mode + ': '),
      role.content?.argument || role.error || 'Unavailable');
    roles.append(paragraph);
  }
  const ruling = node('section', undefined, 'trial-section ruling');
  ruling.append(node('h3', 'Judge’s ruling'), node('p', trial.ruling.ruling),
    node('p', 'Confidence: ' + Math.round(trial.ruling.confidence * 100) + '% · ' +
      trial.ruling.basis.replaceAll('_', ' '), 'meta'));
  for (const guard of trial.ruling.guardrails) ruling.append(node('p', guard, 'meta'));
  const trace = node('details', undefined, 'details meta');
  trace.append(node('summary', 'Review trace'));
  const steps = node('ol');
  for (const step of trial.trace) steps.append(node('li', step));
  trace.append(steps);
  card.append(summary, claim, evidence, roles, ruling, trace);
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
  const open = new Map(Array.from(current.querySelectorAll('.trial'), trial => [trial.dataset.trial, trial.open]));
  current.replaceChildren(node('h3', caseFile.title));
  const stats = node('div', undefined, 'stats');
  for (const [label, count] of [
    ['Verified', summary.verified], ['Similar', summary.paraphrased],
    ['Missing', summary.not_found], ['Unreachable', summary.source_unreachable],
  ]) {
    const stat = node('div', undefined, 'stat');
    stat.append(node('strong', count), label);
    stats.append(stat);
  }
  current.append(stats);
  for (const warning of caseFile.warnings) current.append(node('p', warning, 'meta'));
  if (caseFile.error) current.append(node('p', caseFile.error, 'status-text error'));
  for (const [index, trial] of caseFile.trials.entries()) {
    current.append(trialCard(trial, index, open.get(trial.claim.id) ?? index === 0));
  }
}

async function startCase(path, data) {
  state.busy = true;
  updateButtons();
  $('export').hidden = true;
  status('case-status', 'Opening the case…');
  $('file-title').scrollIntoView({ block: 'nearest' });
  try {
    const created = await api(path, 'POST', data);
    state.active = created.id;
    renderCase(created);
    if (created.status !== 'running') return;
    let failures = 0;
    while (state.active === created.id) {
      await new Promise(resolve => setTimeout(resolve, 850));
      if (state.active !== created.id) break;
      try {
        const result = await api('/api/cases/' + created.id);
        if (state.active !== created.id) break;
        renderCase(result);
        failures = 0;
        if (result.status !== 'running') break;
      } catch (error) {
        status('case-status', 'Could not read case progress. Retrying…', true);
        if (++failures >= 3) throw error;
      }
    }
  } catch (error) {
    status('case-status', error.message, true);
  } finally {
    if (!state.active || $('stop').hidden) {
      state.active = null;
      state.busy = false;
      updateButtons();
    }
  }
}

$('demo-button').addEventListener('click', () =>
  startCase('/api/cases/demo', { force_mock: $('mock').checked }));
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

api('/api/health').then(health => {
  const provider = health.llm_provider === 'openai' ? 'OpenAI' : 'DeepSeek';
  $('provider').textContent = health.courtroom_mode === 'live' ? provider + ' configured' : 'Scripted mode';
  if (health.hosted_demo) {
    $('mock').checked = true;
    $('mock').disabled = true;
    document.querySelector('.model-note').textContent =
      'The public demo uses scripted arguments. Source fetching and quote checks run in code.';
  }
}).catch(() => {
  $('provider').textContent = 'API unreachable';
});
