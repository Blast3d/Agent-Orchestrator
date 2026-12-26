"""Coordinator controls for team mix, adaptive routing policy, and route previews."""

HTML = r'''
  <section id="team-mix" class="panel session" aria-labelledby="mix-title">
    <h2 id="mix-title">Team mix</h2>
    <p id="mix-help" class="muted smalltext">
      Set the target share of accepted work for each AI family. Sliders rebalance to 100%.
      Choose a preset for adaptive routing, or pick a model and effort to keep them fixed.
      Worker choices leave the lead unchanged.
    </p>

    <fieldset class="mix-scope">
      <legend>Edit settings for</legend>
      <label><input type="radio" name="mix-scope" value="global" checked> New runs</label>
      <label><input id="mix-run-scope" type="radio" name="mix-scope" value="run" disabled> Selected run</label>
    </fieldset>

    <fieldset id="mix-editor" class="mix-editor" disabled aria-describedby="mix-help mix-note">
      <legend class="sr-only">Team allocation</legend>
      <div class="mix-presets" role="group" aria-label="Allocation presets">
        <button type="button" data-mix-preset="balanced" aria-pressed="false">Balanced</button>
        <button type="button" data-mix-preset="code" aria-pressed="false">Code-heavy</button>
        <button type="button" data-mix-preset="visual" aria-pressed="false">Visual</button>
        <button type="button" data-mix-preset="research" aria-pressed="false">Research</button>
        <span id="mix-custom" hidden>Custom</span>
      </div>

      <div class="mix-bar" id="mix-bar" aria-hidden="true"></div>
      <div id="mix-rows" class="mix-rows"></div>

      <label class="mix-tolerance" for="mix-tolerance">
        Tolerance
        <select id="mix-tolerance">
          <option value="5">±5 points</option>
          <option value="10">±10 points</option>
          <option value="15">±15 points</option>
          <option value="20">±20 points</option>
          <option value="25">±25 points</option>
        </select>
      </label>
      <p class="mix-summary">Total: <strong id="mix-total">100%</strong></p>
    </fieldset>

    <p id="mix-note" class="muted smalltext" role="status" aria-live="polite">
      Loading team mix…
    </p>
    <div class="mix-actions">
      <button id="mix-save" type="button" class="primary" hidden disabled
              aria-describedby="mix-note">Save team mix</button>
      <button id="mix-reload" type="button">Reload saved settings</button>
    </div>

    <section class="routing-panel" aria-labelledby="routing-title">
      <h3 id="routing-title">Adaptive routing</h3>
      <form id="routing-policy-form" aria-describedby="routing-policy-note">
        <fieldset id="routing-policy" class="routing-fields" disabled>
          <legend>Automatic allocation for new runs</legend>
          <label class="routing-check">
            <input id="routing-enabled" type="checkbox">
            Adjust Team mix using project type and reviewed outcomes
          </label>
          <label for="routing-max-shift">Maximum share change per family</label>
          <div class="mix-share routing-shift">
            <input id="routing-max-shift" type="range" min="0" max="15" step="1" value="0">
            <output id="routing-max-shift-value" for="routing-max-shift">0 pts</output>
          </div>
          <div class="mix-actions">
            <button id="routing-policy-save" type="submit" class="primary" disabled>Save routing policy</button>
          </div>
        </fieldset>
        <p id="routing-policy-note" class="muted smalltext" role="status">Loading routing policy…</p>
        <button id="routing-policy-retry" class="small" type="button" hidden>Reload routing policy</button>
      </form>

      <form id="routing-preview-form" aria-describedby="routing-preview-scope">
        <fieldset class="routing-fields">
          <legend>Preview a task</legend>
          <p id="routing-preview-scope" class="muted smalltext">Using saved defaults for new runs.</p>
          <label for="routing-objective">Task description</label>
          <textarea id="routing-objective" rows="3" maxlength="2000" required autocomplete="off"
                    placeholder="Describe the task or project"></textarea>
          <label class="routing-column" for="routing-profile">
            Project type
            <select id="routing-profile"><option value="">Auto-detect</option></select>
          </label>
          <div class="mix-actions">
            <button id="routing-preview" type="submit" class="primary" disabled>Preview routing</button>
          </div>
        </fieldset>
        <p id="routing-preview-note" class="muted smalltext" role="status">Preview a recommendation before assigning work.</p>
      </form>

      <div id="routing-result" class="routing-result" hidden>
        <p><strong id="routing-result-title"></strong></p>
        <p id="routing-result-reason" class="muted smalltext"></p>
        <p id="routing-result-model" class="smalltext" hidden></p>
        <table class="routing-shares" aria-label="Saved and suggested team shares">
          <thead><tr><th scope="col">Family</th><th scope="col">Saved</th><th scope="col">Suggested</th></tr></thead>
          <tbody id="routing-share-rows"></tbody>
        </table>
        <p id="routing-observations" class="muted smalltext" hidden></p>
        <div id="routing-sources" hidden>
          <p class="muted smalltext">Supporting evidence</p>
          <ul id="routing-source-links"></ul>
        </div>
      </div>
    </section>
  </section>
'''

STYLE = r'''
#team-mix .mix-scope,#team-mix .mix-editor{border-radius:12px;padding:12px 16px;background:var(--ws-surface)}
#team-mix .mix-scope{display:flex;gap:8px 18px;align-items:center;flex-wrap:wrap}
#team-mix .mix-scope label{margin:0;display:inline-flex;align-items:center;gap:6px;min-height:30px}
#team-mix .mix-scope input{accent-color:var(--ws-accent)}
#team-mix .mix-rows{margin:10px 0 12px;gap:10px}
#team-mix .mix-tier select,#team-mix .mix-tolerance select{font-size:14px;padding:8px;min-height:38px;background:var(--ws-bg)}
#team-mix .mix-tolerance{display:flex;align-items:center;gap:12px;max-width:290px}
#team-mix .mix-tolerance select{flex:1}
#team-mix .mix-row{padding-bottom:10px}
#team-mix .mix-share output{white-space:nowrap;min-width:4ch;flex:none;font-size:15px;font-weight:650;font-variant-numeric:tabular-nums}
#team-mix .mix-share{grid-template-columns:minmax(0,1fr) 5ch}#team-mix .mix-row input[type=range]{min-width:0;accent-color:var(--mix-hue)}
#team-mix .mix-name label::before{content:'';display:inline-block;border-radius:3px;width:9px;height:9px;margin-right:7px;background:var(--mix-hue)}
#team-mix .mix-bar{display:flex;gap:3px;height:12px;border-radius:5px;overflow:hidden;margin:16px 0 8px}
#team-mix .mix-bar span{background:var(--mix-hue);min-width:0}
#team-mix :is(.mix-row,.mix-bar span):nth-child(1){--mix-hue:var(--ws-kind-episode)}
#team-mix :is(.mix-row,.mix-bar span):nth-child(2){--mix-hue:var(--ws-kind-preference)}
#team-mix :is(.mix-row,.mix-bar span):nth-child(3){--mix-hue:var(--ws-kind-procedure)}
#team-mix :is(.mix-row,.mix-bar span):nth-child(4){--mix-hue:var(--ws-kind-fact)}
#team-mix .mix-presets button{padding:7px 12px;font-size:14px}
@media(max-width:650px){
 #team-mix .mix-presets{display:grid;grid-template-columns:1fr 1fr}
 #team-mix .mix-name{display:flex;align-items:baseline;gap:8px}
 #team-mix .mix-name small{margin-left:auto}
 #team-mix .mix-scope,#team-mix .mix-editor{padding:10px}
 #team-mix .mix-tier select{font-size:13px;max-width:100%}
}

.mix-scope,
.mix-editor {
  min-width: 0;
  margin: 12px 0;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
}
.mix-scope {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}
.mix-scope label {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.mix-presets,
.mix-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.mix-presets button,
.mix-actions button {
  min-height: 40px;
}
.mix-presets button[aria-pressed="true"] {
  background: var(--accent);
  color: var(--accent-ink);
}
.mix-rows {
  display: grid;
  gap: 12px;
  margin: 16px 0;
}
.mix-row {
  display: grid;
  grid-template-columns: minmax(112px, 1fr) minmax(136px, 2fr) minmax(308px, 2.2fr);
  align-items: center;
  gap: 12px;
  padding-bottom: 12px;
  border-bottom: 1px solid var(--line);
}
.mix-name {
  font-weight: 650;
}
.mix-worker {
  display: block;
  color: var(--muted);
  font-size: 12px;
  font-weight: 400;
}
.mix-badge {
  margin-left: 6px;
  padding: 2px 6px;
  border-radius: 6px;
  background: var(--chip);
  font-size: 12px;
}
.mix-share {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 4ch;
  align-items: center;
  gap: 10px;
}
.mix-share input {
  width: 100%;
  min-width: 0;
  min-height: 40px;
  accent-color: var(--accent);
}
.mix-share output {
  text-align: right;
  font-variant-numeric: tabular-nums;
}
.mix-picker {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(106px, 34%);
  gap: 8px;
  min-width: 0;
}
.mix-picker .mix-tier:first-child:only-child,
.mix-picker .mix-tier:has(+ [hidden]) {
  grid-column: 1 / -1;
}
.mix-picker [hidden] { display: none; }
.mix-picker select { width: 100%; }
.mix-tier {
  display: grid;
  min-width: 0;
  gap: 4px;
}
.mix-tier select,
.mix-tolerance select {
  max-width: 100%;
  min-width: 0;
  min-height: 40px;
  background: var(--inset);
  color: var(--text);
  border: 1px solid var(--line);
  border-radius: 6px;
}
.mix-tolerance {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
}
.mix-summary {
  margin-bottom: 0;
}
.mix-error {
  color: var(--bad);
}
.mix-scope input:focus-visible,
.mix-editor input:focus-visible,
.mix-editor select:focus-visible,
.mix-presets button:focus-visible,
.mix-actions button:focus-visible {
  outline: 3px solid var(--accent);
  outline-offset: 3px;
}
.mix-editor:disabled {
  opacity: .65;
}
.routing-panel {
  border-top: 1px solid var(--line);
  margin-top: 24px;
  padding-top: 18px;
}
.routing-panel form {
  margin-top: 12px;
}
.routing-fields {
  display: grid;
  gap: 8px;
  min-width: 0;
  margin: 0 0 8px;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
}
.routing-fields legend {
  padding: 0 4px;
  font-weight: 650;
}
.routing-check {
  display: flex;
  align-items: baseline;
  gap: 8px;
}
.routing-check input {
  accent-color: var(--accent);
  flex: none;
}
.routing-column {
  display: grid;
  gap: 4px;
}
.routing-shift {
  grid-template-columns: minmax(0, 1fr) 6ch;
  max-width: 340px;
}
.routing-fields textarea {
  width: 100%;
  max-width: 650px;
  resize: vertical;
  padding: 9px 12px;
  background: var(--inset);
  color: var(--text);
  font: inherit;
  border: 1px solid var(--line);
  border-radius: 9px;
}
.routing-fields :is(input, textarea):focus-visible {
  outline: 3px solid var(--accent);
  outline-offset: 3px;
}
.routing-result {
  display: grid;
  gap: 8px;
  overflow-wrap: anywhere;
  margin-top: 12px;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--inset);
}
.routing-shares {
  width: 100%;
  max-width: 650px;
  border-collapse: collapse;
  font-variant-numeric: tabular-nums;
  text-align: left;
}
.routing-shares :is(th, td) {
  padding: 7px 6px;
  border-bottom: 1px solid var(--line);
  vertical-align: top;
}
.routing-shares small {
  display: block;
  font-weight: 400;
}
.routing-result ul {
  margin: 4px 0 0;
  padding-left: 20px;
}
@media (max-width: 780px) {
  .mix-row {
    grid-template-columns: minmax(0, 1fr);
    gap: 6px;
  }
  .mix-tier select { width: 100%; }
}
@media (max-width: 420px) {
  .mix-picker { grid-template-columns: minmax(0, 1fr); }
}
'''

JS = r'''
  // Team mix (see team_mix.py for the slider contract).
  const MIX_FAMILIES = ['OpenAI', 'Anthropic', 'xAI', 'Google'];
  const MIX_WORKERS = ['Codex', 'Claude', 'Grok', 'Gemini'];
  const MIX_TIERS = ['best', 'balanced', 'economy'];
  const MIX_PRESETS = {
    balanced: [25, 25, 25, 25],
    code: [30, 40, 15, 15],
    visual: [40, 20, 15, 25],
    research: [25, 20, 20, 35]
  };

  // Named, pure function; does not mutate shares.
  function teamMixRebalance(shares, family, value) {
    if (!MIX_FAMILIES.includes(family) || !Number.isFinite(value)) {
      throw new TypeError('Choose a valid family and finite share.');
    }
    value = Math.max(5, Math.min(85, Math.floor(value + 0.5)));
    const others = MIX_FAMILIES.filter(name => name !== family);
    let weights = others.map(name => shares[name] - 5);
    if (weights.every(weight => weight === 0)) weights = [1, 1, 1];

    const extra = 100 - value - 15;
    const totalWeight = weights.reduce((sum, weight) => sum + weight, 0);
    const splits = weights.map(weight => Math.floor(extra * weight / totalWeight));
    const order = weights.map((weight, index) => ({
      index,
      remainder: (extra * weight) % totalWeight
    })).sort((a, b) => b.remainder - a.remainder || a.index - b.index);

    const remaining = extra - splits.reduce((sum, split) => sum + split, 0);
    for (let index = 0; index < remaining; index++) {
      splits[order[index].index]++;
    }

    const result = {};
    for (const name of MIX_FAMILIES) {
      result[name] = name === family ? value : 5 + splits[others.indexOf(name)];
    }
    return result;
  }

  function mixEditable(mix) {
    return {
      shares: {...mix.shares},
      preset: mix.preset,
      tolerance: mix.tolerance,
      tiers: {...mix.tiers}
    };
  }

  function mixEqual(a, b) {
    return a.preset === b.preset && a.tolerance === b.tolerance &&
      MIX_FAMILIES.every(name =>
        a.shares[name] === b.shares[name] && a.tiers[name] === b.tiers[name]);
  }

  let mixScope = 'global';
  let mixEntry = null;
  let mixLoading = false;
  let mixSaving = false;
  let mixLoadSequence = 0;
  let mixLoadError = '';
  const mixEntries = new Map();
  const mixControls = new Map();

  function mixTarget() {
    const run = mixScope === 'run' ? $('run').value : null;
    return {scope: mixScope, run, key: JSON.stringify([mixScope, run])};
  }

  function mixDirty(entry) {
    return Boolean(entry && !mixEqual(entry.draft, mixEditable(entry.state.mix)));
  }

  const mixTitle = value => value === 'xhigh' ? 'XHigh' :
    value[0].toUpperCase() + value.slice(1);

  function mixSelect(family, title, parent) {
    const label = document.createElement('label');
    label.className = 'mix-tier';
    label.textContent = title;
    const select = document.createElement('select');
    select.setAttribute('aria-label', family + ' ' + title.toLowerCase());
    select.setAttribute('aria-describedby', 'mix-help');
    label.append(select);
    parent.append(label);
    return select;
  }

  function mixGroup(label, options) {
    const group = document.createElement('optgroup');
    group.label = label;
    group.append(...options);
    return group;
  }

  function renderModelPicker(controls, rows, saved) {
    const {model, effort} = controls;
    if (controls.rows === rows && controls.saved === saved) return;
    controls.rows = rows;
    controls.saved = saved;
    const selected = rows.find(row => row.id === saved);
    const presets = [];
    const models = new Map();
    for (const row of rows) {
      if (MIX_TIERS.includes(row.id)) {
        const option = new Option(mixTitle(row.id) + ' · ' + row.name, row.id);
        option.disabled = !row.available;
        presets.push(option);
      } else if (row.available && !models.has(row.model)) {
        models.set(row.model, new Option(row.name, row.model));
      }
    }
    model.replaceChildren(mixGroup('Adaptive presets', presets),
                          mixGroup('Fixed models', [...models.values()]));
    model.setAttribute('aria-invalid', String(!selected?.available));
    model.title = selected?.reason || '';
    if (!selected?.available) {
      const label = selected ? [selected.name, selected.effort].filter(Boolean).join(' · ') : saved;
      model.append(new Option(label + ' (unavailable)', 'unavailable'));
      model.value = 'unavailable';
    } else {
      model.value = MIX_TIERS.includes(saved) ? saved : selected.model;
    }
    const levels = rows.filter(row => row.available && !MIX_TIERS.includes(row.id)
      && row.model === selected?.model && row.effort);
    effort.parentElement.hidden = !selected?.available || !levels.length;
    effort.replaceChildren(...levels.map(row => new Option(mixTitle(row.effort), row.id)));
    effort.value = levels.find(row => row.effort === selected?.effort)?.id || '';
  }

  // Create rows once so slider updates preserve keyboard focus.
  MIX_FAMILIES.forEach((family, index) => {
    const row = document.createElement('div');
    row.className = 'mix-row';

    const name = document.createElement('div');
    name.className = 'mix-name';
    const label = document.createElement('label');
    label.htmlFor = 'mix-share-' + index;
    label.textContent = family;
    const badge = document.createElement('span');
    badge.className = 'mix-badge';
    badge.textContent = 'Lead';
    badge.hidden = true;
    const worker = document.createElement('small');
    worker.className = 'mix-worker';
    worker.textContent = MIX_WORKERS[index];
    name.append(label, badge, worker);

    const share = document.createElement('div');
    share.className = 'mix-share';
    const slider = document.createElement('input');
    slider.id = label.htmlFor;
    slider.type = 'range';
    slider.min = '5';
    slider.max = '85';
    slider.step = '1';
    slider.value = '25';
    const output = document.createElement('output');
    output.setAttribute('for', slider.id);
    output.textContent = '25%';
    share.append(slider, output);

    const picker = document.createElement('div');
    picker.className = 'mix-picker';
    const model = mixSelect(family, 'Worker model', picker);
    const effort = mixSelect(family, 'Effort', picker);
    row.append(name, share, picker);
    $('mix-rows').append(row);
    const segment=document.createElement('span');
    $('mix-bar')?.append(segment);
    mixControls.set(family, {slider, output, badge, model, effort});

    slider.addEventListener('input', () => {
      if (!mixEntry || mixLoading || mixSaving) return;
      mixEntry.draft.shares = teamMixRebalance(
        mixEntry.draft.shares, family, Number(slider.value));
      mixEntry.draft.preset = null;
      mixEntry.error = '';
      renderTeamMix();
    });
    function choose(id) {
      if (!mixEntry || mixLoading || mixSaving || !id) return;
      mixEntry.draft.tiers[family] = id;
      mixEntry.error = '';
      renderTeamMix();
    }
    model.addEventListener('change', () => {
      if (MIX_TIERS.includes(model.value)) return choose(model.value);
      const {rows, saved} = mixControls.get(family);
      const previous = rows.find(row => row.id === saved);
      const choices = rows.filter(row => row.available && row.model === model.value
        && !MIX_TIERS.includes(row.id));
      const next = choices.find(row => row.effort === previous?.effort)
        || choices.find(row => row.effort === 'medium') || choices[0];
      choose(next?.id);
    });
    effort.addEventListener('change', () => choose(effort.value));
  });

  function renderTeamMix() {
    const target = mixTarget();
    const blocked = mixLoading || mixSaving || !mixEntry || (target.scope === 'run' && $('run').disabled);
    $('mix-editor').disabled = blocked;
    for (const radio of document.querySelectorAll('input[name="mix-scope"]')) {
      radio.checked = radio.value === mixScope;
      radio.disabled = mixSaving || (radio.value === 'run' && (!$('run').value || $('run').disabled));
    }

    const changed = mixDirty(mixEntry);
    $('mix-save').hidden = !changed && !mixSaving;
    $('mix-save').disabled = blocked || !changed;
    $('mix-reload').disabled = mixLoading || mixSaving;
    $('mix-save').textContent = target.scope === 'run'
      ? 'Save run team mix' : 'Save new-run defaults';

    if (mixEntry) {
      const {draft, state} = mixEntry;
      for (const family of MIX_FAMILIES) {
        const controls = mixControls.get(family);
        controls.slider.value = draft.shares[family];
        controls.slider.setAttribute('aria-valuetext', draft.shares[family] + ' percent');
        controls.output.textContent = draft.shares[family] + '%';
        controls.badge.hidden = state.lead_family !== family;
        renderModelPicker(controls, state.model_choices[family], draft.tiers[family]);
      }
      // The persisted contract permits any integer tolerance from 5 through 25.
      // Preserve a CLI-set value even when it is outside the five standard choices.
      const tolerance = $('mix-tolerance');
      tolerance.querySelectorAll('[data-mix-extra]').forEach(option => option.remove());
      if (![5, 10, 15, 20, 25].includes(draft.tolerance)) {
        const option = document.createElement('option');
        option.value = draft.tolerance;
        option.textContent = '±' + draft.tolerance + ' points';
        option.dataset.mixExtra = 'true';
        tolerance.append(option);
      }
      tolerance.value = String(draft.tolerance);
      MIX_FAMILIES.forEach((family,index)=>{
        const segment=$('mix-bar')?.children?.[index];
        if(segment?.style){segment.style.flexGrow=String(draft.shares[family]);segment.title=family+' '+draft.shares[family]+'%';}
      });
      $('mix-total').textContent =
        MIX_FAMILIES.reduce((sum, family) => sum + draft.shares[family], 0) + '%';
      $('mix-custom').hidden = draft.preset !== null;
      document.querySelectorAll('[data-mix-preset]').forEach(button => {
        button.setAttribute('aria-pressed',
          String(button.dataset.mixPreset === draft.preset));
      });
    }

    const error = mixLoadError || mixEntry?.error || '';
    $('mix-note').classList.toggle('mix-error', Boolean(error));
    if (mixSaving) {
      $('mix-note').textContent = 'Saving team mix…';
    } else if (mixLoading) {
      $('mix-note').textContent = 'Loading team mix…';
    } else if (!mixEntry) {
      $('mix-note').textContent = error || 'Team mix unavailable. Reload to try again.';
    } else {
      const destination = target.scope === 'run'
        ? 'run ' + target.run : 'new runs';
      const summary = changed
        ? 'Unsaved changes. Save will apply this team mix to ' + destination + '.'
        : 'Showing saved team mix for ' + destination + '.';
      const history = target.scope === 'run'
        ? ' History entries: ' + mixEntry.state.history_count + '.' : '';
      $('mix-note').textContent = [error, summary + history].filter(Boolean).join(' ');
    }
  }

  async function loadTeamMix(discardDraft = false) {
    const target = mixTarget();
    const sequence = ++mixLoadSequence;
    mixLoading = true;
    mixLoadError = '';
    mixEntry = null;
    renderTeamMix();
    try {
      const state = await api('/api/team-mix' +
        (target.scope === 'run' ? '?run=' + encodeURIComponent(target.run) : ''));
      if (sequence !== mixLoadSequence) return;
      if (state.scope !== target.scope ||
          (target.scope === 'run' && state.run_id !== target.run)) {
        throw new Error('The server returned settings for a different scope.');
      }
      const previous = mixEntries.get(target.key);
      const preserve = !discardDraft && mixDirty(previous);
      mixEntry = {
        state,
        draft: preserve ? previous.draft : mixEditable(state.mix),
        error: ''
      };
      mixEntries.set(target.key, mixEntry);
    } catch (error) {
      if (sequence !== mixLoadSequence) return;
      mixLoadError = error.message;
    } finally {
      if (sequence === mixLoadSequence) {
        mixLoading = false;
        renderTeamMix();
      }
    }
  }

  async function saveTeamMix() {
    if (mixSaving || mixLoading || !mixDirty(mixEntry)) return;
    const target = mixTarget();
    if (target.scope === 'run' && $('run').disabled) return;
    const entry = mixEntry;
    const draft = mixEditable(entry.draft);
    const body = {
      scope: target.scope,
      tolerance: draft.tolerance,
      tiers: draft.tiers
    };
    if (target.scope === 'run') body.run = target.run;
    if (draft.preset === null) {
      body.shares = draft.shares;
      body.preset = null;
    } else {
      body.preset = draft.preset;
    }

    mixSaving = true;
    entry.error = '';
    renderTeamMix();
    try {
      const state = await api('/api/team-mix', body);
      if (state.scope !== target.scope ||
          (target.scope === 'run' && state.run_id !== target.run)) {
        throw new Error('Unexpected save response. Reload saved settings to verify.');
      }
      entry.state = state;
      entry.draft = mixEditable(state.mix);
      if (mixTarget().key === target.key) invalidateRoutingPreview();
    } catch (error) {
      entry.error = error.message;
    } finally {
      mixSaving = false;
      // The shared run picker can change while a save is in flight.
      if (mixTarget().key !== target.key) {
        await loadTeamMix();
      } else {
        renderTeamMix();
      }
    }
  }

  document.querySelectorAll('[data-mix-preset]').forEach(button => {
    button.addEventListener('click', () => {
      if (!mixEntry || mixLoading || mixSaving) return;
      const preset = button.dataset.mixPreset;
      mixEntry.draft.preset = preset;
      mixEntry.draft.shares = Object.fromEntries(
        MIX_FAMILIES.map((family, index) => [family, MIX_PRESETS[preset][index]]));
      mixEntry.error = '';
      renderTeamMix();
    });
  });

  $('mix-tolerance').addEventListener('change', () => {
    if (!mixEntry || mixLoading || mixSaving) return;
    mixEntry.draft.tolerance = Number($('mix-tolerance').value);
    mixEntry.error = '';
    renderTeamMix();
  });

  document.querySelectorAll('input[name="mix-scope"]').forEach(radio => {
    radio.addEventListener('change', () => {
      if (!radio.checked || mixSaving) return;
      mixScope = radio.value;
      void loadTeamMix();
    });
  });

  $('run').addEventListener('change', () => {
    if (mixScope === 'run') {
      if (!$('run').value) mixScope = 'global';
      void loadTeamMix();
    } else {
      renderTeamMix();
    }
  });

  $('mix-save').addEventListener('click', saveTeamMix);
  $('mix-reload').addEventListener('click', () => {
    if (mixDirty(mixEntry) &&
        !window.confirm('Discard unsaved changes for this scope and reload saved settings?')) {
      return;
    }
    invalidateRoutingPreview();
    void loadTeamMix(true);
  });

  // Routing uses the same authenticated viewer and exact run picker as Team mix.
  let routingPolicy = null;
  let routingPolicyBusy = false;
  let routingPreviewBusy = false;
  let routingPreviewRevision = 0;

  function routingDraft() {
    return {
      enabled: $('routing-enabled').checked,
      max_shift: Number($('routing-max-shift').value)
    };
  }

  function renderRoutingPolicy() {
    const draft = routingDraft();
    $('routing-max-shift').setAttribute('aria-valuetext', draft.max_shift + ' percentage points');
    $('routing-max-shift-value').textContent = draft.max_shift + ' pts';
    $('routing-policy').disabled = routingPolicyBusy || !routingPolicy;
    $('routing-policy-save').disabled = routingPolicyBusy || !routingPolicy ||
      (draft.enabled === routingPolicy.enabled && draft.max_shift === routingPolicy.max_shift);
  }

  function setRoutingPolicy(state) {
    routingPolicy = state;
    $('routing-enabled').checked = state.enabled;
    $('routing-max-shift').value = state.max_shift;
    const profile = $('routing-profile');
    const selected = profile.value;
    const defaultOption = document.createElement('option');
    defaultOption.value = '';
    defaultOption.textContent = 'Auto-detect';
    profile.replaceChildren(defaultOption);
    for (const item of state.profiles) {
      const option = document.createElement('option');
      option.value = item.id;
      option.textContent = item.label;
      profile.append(option);
    }
    profile.value = state.profiles.some(item => item.id === selected) ? selected : '';
    invalidateRoutingPreview();
  }

  function routingStatus(id, text, error = false) {
    $(id).textContent = text;
    $(id).classList.toggle('mix-error', error);
  }

  async function fetchRoutingPolicy(draft) {
    if (routingPolicyBusy) return;
    routingPolicyBusy = true;
    $('routing-policy-retry').hidden = true;
    renderRoutingPolicy();
    routingStatus('routing-policy-note', draft ? 'Saving routing policy…' : 'Loading routing policy…');
    try {
      setRoutingPolicy(await api('/api/routing/policy', draft));
      routingStatus('routing-policy-note', routingPolicy.enabled
        ? 'Adaptive allocation is on for new runs.'
        : 'New runs use the saved default team mix.');
    } catch (error) {
      $('routing-policy-retry').hidden = false;
      routingStatus('routing-policy-note', error.message, true);
    } finally {
      routingPolicyBusy = false;
      renderRoutingPolicy();
    }
  }

  function renderRoutingPreviewScope() {
    const {run} = mixTarget();
    $('routing-preview-scope').textContent = run
      ? 'Comparing with the saved team mix for ' + run + '.'
      : 'Comparing with saved defaults for new runs.';
    $('routing-preview').disabled = routingPreviewBusy || !$('routing-objective').value.trim();
  }

  function invalidateRoutingPreview() {
    routingPreviewRevision++;
    routingPreviewBusy = false;
    $('routing-result').hidden = true;
    routingStatus('routing-preview-note', 'Preview a recommendation before assigning work.');
    renderRoutingPreviewScope();
  }

  function renderRoutingPreview(data) {
    const description = [data.label || data.profile, data.tier && data.tier + ' tier'].filter(Boolean);
    $('routing-result-title').textContent = description.join(' · ');
    $('routing-result-reason').textContent = data.reason;
    const worker = [data.worker, data.model, data.effort && data.effort + ' effort'].filter(Boolean);
    $('routing-result-model').textContent = worker.length
      ? 'Next small assignment using the saved mix · ' + worker.join(' · ')
      : '';
    $('routing-result-model').hidden = worker.length === 0;

    const shares = $('routing-share-rows');
    shares.replaceChildren();
    const {families: observations, min_runs: minRuns} = data.observations || {};
    let reviewedTasks = 0;
    for (const family of MIX_FAMILIES) {
      const row = document.createElement('tr');
      const name = document.createElement('th');
      name.scope = 'row';
      name.textContent = family;
      const observed = observations?.[family];
      if (observed?.runs > 0) {
        reviewedTasks += observed.accepted + observed.rejected;
        const history = document.createElement('small');
        history.className = 'muted';
        history.textContent = observed.accepted + ' accepted, ' + observed.rejected +
          ' rejected across ' + observed.runs + (observed.runs === 1 ? ' run' : ' runs');
        name.append(history);
      }
      row.append(name);
      const saved = document.createElement('td');
      saved.textContent = data.baseline_shares[family] + '%';
      const proposed = document.createElement('td');
      proposed.textContent = data.shares[family] + '%';
      if (data.pinned_models?.[family] || (data.tiers?.[family] && data.tiers[family] !== data.tier)) {
        const tier = document.createElement('small');
        tier.className = 'muted';
        tier.textContent = data.pinned_models?.[family] || data.tiers[family] + ' tier';
        proposed.append(tier);
      }
      row.append(saved, proposed);
      shares.append(row);
    }
    $('routing-observations').hidden = !observations;
    $('routing-observations').textContent = reviewedTasks
      ? 'Learning uses at least ' + minRuns + ' verified runs per model and compares multiple families.'
      : 'No reviewed model outcomes for this project type yet.';

    const sourceLinks = $('routing-source-links');
    sourceLinks.replaceChildren();
    for (const source of data.evidence || []) {
      let url;
      try { url = new URL(source.url); } catch (_) { continue; }
      if (url.protocol !== 'https:' || url.username || url.password) continue;
      const link = document.createElement('a');
      link.textContent = source.title;
      link.href = url.href;
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      const row = document.createElement('li');
      row.append(link);
      if (source.finding || source.applicable === false) {
        const finding = document.createElement('p');
        finding.className = 'muted smalltext';
        finding.textContent = [source.finding, source.applicable === false
          ? 'Reference only for the currently verified routes.' : ''].filter(Boolean).join(' ');
        row.append(finding);
      }
      sourceLinks.append(row);
    }
    $('routing-sources').hidden = !sourceLinks.childElementCount;
    $('routing-result').hidden = false;
  }

  async function previewRouting(event) {
    event.preventDefault();
    const objective = $('routing-objective').value.trim();
    if (routingPreviewBusy || !objective) return;
    const revision = ++routingPreviewRevision;
    const target = mixTarget();
    const profile = $('routing-profile').value;
    const payload = {objective};
    if (profile) payload.profile = profile;
    if (target.run) payload.run = target.run;
    const isCurrent = () => revision === routingPreviewRevision && target.key === mixTarget().key;
    routingPreviewBusy = true;
    $('routing-result').hidden = true;
    renderRoutingPreviewScope();
    routingStatus('routing-preview-note', 'Calculating proposal…');
    try {
      const data = await api('/api/routing/preview', payload);
      if (!isCurrent()) return;
      renderRoutingPreview(data);
      routingStatus('routing-preview-note', 'Advisory preview ready.');
    } catch (error) {
      if (isCurrent()) routingStatus('routing-preview-note', error.message, true);
    } finally {
      if (revision === routingPreviewRevision) {
        routingPreviewBusy = false;
        renderRoutingPreviewScope();
      }
    }
  }

  $('routing-policy-form').addEventListener('submit', event => {
    event.preventDefault();
    if (!$('routing-policy-save').disabled) void fetchRoutingPolicy(routingDraft());
  });
  $('routing-policy-retry').addEventListener('click', () => { void fetchRoutingPolicy(); });
  $('routing-enabled').addEventListener('change', renderRoutingPolicy);
  $('routing-max-shift').addEventListener('input', renderRoutingPolicy);
  $('routing-preview-form').addEventListener('submit', previewRouting);
  $('routing-objective').addEventListener('input', invalidateRoutingPreview);
  $('routing-profile').addEventListener('change', invalidateRoutingPreview);
  $('run').addEventListener('change', invalidateRoutingPreview);
  document.querySelectorAll('input[name="mix-scope"]').forEach(radio => {
    radio.addEventListener('change', invalidateRoutingPreview);
  });

  void loadTeamMix();
  void fetchRoutingPolicy();
'''
