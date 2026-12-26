"""Session inbox and read-only curator panels for the Memory dashboard."""
SCRIPT = r"""
let inboxRequest = 0, curatorRequest = 0;

async function loadInbox(silent = true) {
  const req = ++inboxRequest;
  try {
    const scopeParam = state.inboxScope === 'project' ? '&project_id=' + encodeURIComponent(state.project) : '';
    const data = await api('/api/inbox?status=pending' + scopeParam);
    if (req !== inboxRequest) return;
    state.inbox = data;
    const badge = $('nav-inbox');
    if (badge) {
      const total = data.pending_total ?? (data.candidates || []).length;
      renderNavCount(badge, total);
    }
    if (state.view === 'inbox') render();
  } catch (error) {
    if (req === inboxRequest && !silent) notice(error.message, true);
  }
}

async function scanCodexInbox() {
  if (state.inboxScanning) return;
  state.inboxScanning = true;
  if (state.view === 'inbox') render();
  try {
    const res = await api('/api/inbox/scan-codex', {hours: 24});
    const captured = (res.counts?.captured || 0) + (res.counts?.refreshed || 0);
    await loadInbox(true);
    notice(res.status === 'skipped'
      ? 'Codex scan skipped (' + (res.reason || 'no sessions found') + ').'
      : 'Scanned ' + (res.scanned || 0) + ' idle Codex session(s); ' + captured + ' captured or refreshed.');
  } catch (error) {
    notice(error.message, true);
  } finally {
    state.inboxScanning = false;
    if (state.view === 'inbox') render();
  }
}

function inboxPanel() {
  const result = panel('Session summaries', 'These summaries are prepared locally. Accepting one makes it available for recall.');
  const scanBtn = button(state.inboxScanning ? 'Scanning Codex…' : 'Scan Codex sessions (24h)', scanCodexInbox);
  scanBtn.disabled = Boolean(state.inboxScanning);
  result.header.append(scanBtn);
  const body = el('div', 'panel-body');
  const filters = el('div', 'filters');
  [['all', 'All projects'], ['project', 'Current project (' + state.project + ')']].forEach(([value, label]) => {
    filters.append(button(label, () => {
      state.inboxScope = value;
      loadInbox(false);
    }, (state.inboxScope || 'all') === value ? 'active' : ''));
  });
  body.append(filters);
  const rows = state.inbox?.candidates || [];
  if (!state.inbox) {
    body.append(el('p', 'muted', 'Loading session inbox…'));
    loadInbox(false);
  } else if (!rows.length) {
    body.append(empty('No sessions to review', 'Claude Code adds summaries when sessions finish. Scan Codex to check for recent idle sessions.', '✓'));
  } else {
    body.append(el('div', 'review-info', rows.length + ' pending candidate' + (rows.length === 1 ? '' : 's') + '. Inspect the evidence quotes before accepting into Brain or rejecting permanently.'));
    const list = el('div', 'memory-list');
    rows.forEach(item => {
      const card = button('', () => showInboxCandidate(item.id), 'memory-card');
      const top = el('div', 'card-top');
      top.append(el('span', 'kind', (item.agent || 'session') + ' · ' + (item.project_id || 'unknown')), el('span', 'pill pending', item.warnings ? item.warnings + ' warning' + (item.warnings === 1 ? '' : 's') : 'pending'));
      card.append(top, el('h3', '', item.title || 'Untitled session'));
      const bottom = el('div', 'card-bottom');
      bottom.append(el('span', '', 'ID ' + String(item.id || '').slice(0, 12)), el('span', '', date(item.ended_at)));
      card.append(bottom);
      list.append(card);
    });
    body.append(list);
  }
  result.node.append(body);
  return result.node;
}

async function showInboxCandidate(id) {
  try {
    const record = await api('/api/inbox/' + encodeURIComponent(id));
    state.inboxDetail = record;
    const candidate = record.candidate || {};
    $('detail-title').textContent = candidate.title || 'Session candidate';
    const body = $('detail-body');
    body.replaceChildren();
    const top = el('div', 'card-top');
    top.append(el('span', 'kind', (record.agent || 'session') + ' · ' + (record.project_id || candidate.project_id || '')), el('span', 'pill ' + (record.status || 'pending'), record.status || 'pending'));
    body.append(top, el('div', 'detail-content', candidate.content || ''));
    const tags = el('div');
    (candidate.tags || []).forEach(tag => tags.append(el('span', 'tag', tag)));
    body.append(tags);
    if (Array.isArray(record.warnings) && record.warnings.length) {
      const warn = section('Capture warnings');
      record.warnings.forEach(w => warn.append(el('div', 'review-info', w)));
      body.append(warn);
    }
    if (candidate.episode && Object.values(candidate.episode).some(Boolean)) {
      const ep = section('Captured episode');
      Object.entries(candidate.episode).forEach(([k, v]) => {
        if (v) ep.append(el('strong', '', k[0].toUpperCase() + k.slice(1)), el('p', 'detail-content', v));
      });
      body.append(ep);
    }
    if (Array.isArray(record.evidence) && record.evidence.length) {
      const ev = section('Transcript evidence');
      const dl = el('dl', 'metadata');
      record.evidence.forEach(row => dl.append(el('dt', '', String(row.kind || 'quote').replaceAll('_', ' ')), el('dd', '', row.quote || '')));
      ev.append(dl);
      body.append(ev);
    }
    const meta = section('Session metadata');
    const dl = el('dl', 'metadata');
    [['Candidate ID', record.id], ['Agent', record.agent], ['Project', record.project_id], ['Requests', String(record.request_count ?? '')], ['Ended', date(record.ended_at)], ['Captured', date(record.captured_at)]].forEach(([k, v]) => dl.append(el('dt', '', k), el('dd', '', v || 'Not recorded')));
    meta.append(dl);
    body.append(meta);
    const actions = el('div', 'modal-actions');
    if (record.status === 'pending') {
      actions.append(
        button('Accept into Brain', () => openInboxAction('inbox-accept', record), 'primary'),
        button('Reject candidate', () => openInboxAction('inbox-reject', record), 'danger')
      );
    }
    body.append(actions);
    if (!$('detail').open) $('detail').showModal();
  } catch (error) {
    notice(error.message, true);
  }
}

function openInboxAction(action, record) {
  state.action = action;
  state.inboxDetail = record;
  const accepting = action === 'inbox-accept';
  $('action-title').textContent = accepting ? 'Accept session into Brain' : 'Reject session candidate';
  $('action-submit').textContent = accepting ? 'Accept and approve' : 'Reject permanently';
  $('action-submit').className = accepting ? 'primary' : 'danger';
  $('action-error').hidden = true;
  const target = $('action-fields');
  target.replaceChildren();
  target.append(el('p', 'action-help', accepting
    ? 'Approves this rule-based summary into the selected Brain project as a reviewed episode. A review note of at least 20 characters is required.'
    : 'Removes this candidate and remembers its session fingerprint so it will not be offered again. A reason of at least 10 characters is required.'));
  const fields = el('div', 'form-grid');
  if (accepting) {
    fields.append(field('Target project', 'action-project', 'input', record.project_id || state.project).wrap);
    fields.append(field('Title', 'action-title-input', 'input', record.candidate?.title || '').wrap);
  }
  fields.append(field('Reviewer name', 'action-actor', 'input', 'Local user').wrap);
  const note = field(accepting ? 'What did you verify? (min 20 chars)' : 'Why reject this candidate? (min 10 chars)', 'action-note', 'textarea');
  note.input.minLength = accepting ? 20 : 10;
  fields.append(note.wrap);
  target.append(fields);
  $('action').showModal();
}

async function submitInboxAction() {
  const accepting = state.action === 'inbox-accept';
  const payload = {
    candidate_id: state.inboxDetail.id,
    reviewer: $('action-actor').value
  };
  if (accepting) {
    payload.note = $('action-note').value;
    const proj = $('action-project').value.trim();
    const title = $('action-title-input').value.trim();
    if (proj) payload.project_id = proj;
    if (title) payload.title = title;
  } else {
    payload.reason = $('action-note').value;
  }
  await api(accepting ? '/api/inbox/accept' : '/api/inbox/reject', payload);
  $('action').close();
  $('detail').close();
  await Promise.all([refresh(true), loadInbox(true)]);
  notice(accepting ? 'Session candidate accepted and approved into Brain.' : 'Session candidate rejected and fingerprinted.');
}

async function runCurator() {
  const project = state.project;
  const req = ++curatorRequest;
  state.curatorBusy = true;
  if (state.view === 'curator') render();
  try {
    const report = await api('/api/curator?project_id=' + encodeURIComponent(project));
    if (req !== curatorRequest || project !== state.project) return;
    state.curator = report;
    notice('Curator health check finished for ' + project + ' (read-only, zero model calls).');
  } catch (error) {
    if (req === curatorRequest) notice(error.message, true);
  } finally {
    if (req === curatorRequest) {
      state.curatorBusy = false;
      if (state.view === 'curator') render();
    }
  }
}

function curatorPanel() {
  const result = panel('Memory health check', 'This check runs locally and leaves your memories unchanged.');
  const runBtn = button(state.curatorBusy ? 'Checking…' : 'Run health check', runCurator, 'primary');
  runBtn.disabled = Boolean(state.curatorBusy);
  result.header.append(runBtn);
  const body = el('div', 'panel-body');
  const report = state.curator && state.curator.project_id === state.project ? state.curator : null;
  if (!report) {
    body.append(empty('Ready to check ' + state.project, 'Run a health check to find conflicting advice, near-duplicates and proposals that may need a second look.', '✦'));
    result.node.append(body);
    return result.node;
  }
  const counts = report.counts || {}, findings = report.findings || {};
  const summary = el('div', 'list-info',
    'Scanned ' + (report.current_memories ?? 0) + ' current memories · ' +
    (counts.contradictions || 0) + ' contradictions · ' +
    (counts.near_duplicates || 0) + ' near-duplicates · ' +
    (counts.open_ended_environment || 0) + ' open-ended environment rules · ' +
    (counts.harmful_rated || 0) + ' harmful-rated · ' +
    (counts.stale_pending || 0) + ' stale pending · ' +
    (report.not_recently_recalled_total ?? counts.not_recently_recalled ?? 0) + ' not recently recalled.');
  body.append(summary);

  const addGroup = (heading, items, renderItem) => {
    if (!items.length) return;
    const sec = el('details','detail-section');
    sec.open = !body.querySelector('details');
    sec.append(el('summary','',heading+' · '+items.length));
    const list = el('div', 'memory-list');
    items.forEach(item => list.append(renderItem(item)));
    sec.append(list);
    body.append(sec);
  };

  addGroup('Contradictions', findings.contradictions || [], item => {
    const card = el('div', 'memory-card');
    card.append(el('p', '', item.suggestion || 'Review contradiction'));
    card.append(button('Source: ' + (item.source_title || item.source_id), () => showDetail(item.source_id), 'related-button'));
    card.append(button('Target: ' + (item.target_title || item.target_id), () => showDetail(item.target_id), 'related-button'));
    return card;
  });

  addGroup('Near-duplicates', findings.near_duplicates || [], item => {
    const card = el('div', 'memory-card');
    card.append(el('span', 'pill pending', Math.round((item.similarity || 0) * 100) + '% overlap'));
    card.append(button(item.a_title || item.a_id, () => showDetail(item.a_id), 'related-button'));
    card.append(button(item.b_title || item.b_id, () => showDetail(item.b_id), 'related-button'));
    return card;
  });

  addGroup('Open-ended environment facts', findings.open_ended_environment || [], item => {
    const card = button('', () => showDetail(item.id), 'memory-card');
    card.append(el('span', 'pill pending', 'Matched: ' + (item.match || '')), el('h3', '', item.title || item.id), el('p', '', item.suggestion || ''));
    return card;
  });

  addGroup('Harmful-rated task memories', findings.harmful_rated || [], item => {
    const card = el('div', 'memory-card');
    card.append(el('h3', '', 'Task ' + String(item.job_id || '').slice(0, 12)), el('p', '', item.note || ''));
    (item.current_memory_ids || []).forEach(id => card.append(button('Inspect memory ' + id.slice(0, 12), () => showDetail(id), 'related-button')));
    return card;
  });

  addGroup('Stale pending proposals', findings.stale_pending || [], item => {
    const card = button('', () => showDetail(item.id), 'memory-card');
    card.append(el('h3', '', item.title || item.id), el('div', 'card-bottom', 'Proposed ' + date(item.created_at)));
    return card;
  });

  addGroup('Not recently recalled', findings.not_recently_recalled || [], item => {
    const card = button('', () => showDetail(item.id), 'memory-card');
    card.append(el('span', 'kind', kinds[item.kind] || item.kind || 'memory'), el('h3', '', item.title || item.id), el('div', 'card-bottom', 'Created ' + date(item.created_at)));
    return card;
  });

  result.node.append(body);
  return result.node;
}
"""
