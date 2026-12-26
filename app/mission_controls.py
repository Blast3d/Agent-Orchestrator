"""Focused view of the existing viewer forms inside Mission Control."""

STYLE = r'''
.mission-controls .workspace-navigation, .mission-controls .topline h1, .mission-controls footer,
.mission-controls .run-overview .session-grid > :has(#run),
.mission-controls .metric:has(#owner, #run-status), .mission-controls .run-links,
.mission-controls .checkpoint > section:has(#objective, #next-steps, #completed) {display:none}
.mission-controls .shell{max-width:none;padding:0 2px 12px;overflow-wrap:anywhere}
.mission-controls .topline{justify-content:flex-end;margin:0 4px 6px}
.mission-controls .layout,.mission-controls .checkpoint{display:block}
.mission-controls .checkpoint section{margin:0;padding:0;border:0}
.mission-controls .run-overview .session-grid{grid-template-columns:minmax(0,1fr)}
.mission-controls .run-overview .attach-area{padding:0;display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px}
.mission-controls .attach-area p{margin:0;flex:1 1 200px}
.mission-controls .attach-area p:empty{display:none}
.mission-controls .run-overview .attach-area button{width:auto}
.mission-controls :is(#lead,#team-mix){scroll-margin-top:96px}
.mission-controls .run-overview .metrics{grid-template-columns:repeat(auto-fit,minmax(min(144px,100%),1fr));margin:12px 0;padding:10px 0}
.mission-controls .run-actions{justify-content:flex-start}
.mission-controls .scope{min-width:0;max-width:100%}
.mission-controls .scope select{max-width:100%;min-width:0}
.mission-controls .run-actions a{color:var(--accent);font-size:13px}
.mission-controls .conversation{height:clamp(260px,65vh,850px)}
.controls-nav{position:sticky;top:0;z-index:2;display:flex;flex-wrap:wrap;gap:4px;
  margin:0 0 12px;padding:4px 0;background:var(--bg);border-bottom:1px solid var(--line)}
.controls-nav button{border:0;background:transparent;min-height:34px;padding:6px 10px;
  font-size:14px;color:var(--muted);font-weight:600}
.controls-nav button:is(:hover,[aria-current]){background:var(--ws-nav-current);color:var(--accent)}
.controls-nav button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
@media(max-width:480px){.controls-nav button{flex:1 1 auto;font-size:13px;padding:6px}}
'''

JS = r'''
  // Reuse the original nodes, listeners and drafts across section switches.
  if (inMission) {
    document.documentElement.classList.add('mission-controls');
    $('run').disabled = true;
    const shell = document.querySelector('main.shell');
    const nav = document.createElement('nav');
    nav.className = 'controls-nav';
    nav.setAttribute('aria-label', 'Run controls');
    const groups = [
      ['conversation', 'Conversation', '.run-overview, .history'],
      ['review', 'Review', '.run-operations'],
      ['workers', 'Worker details', '.workers, .checkpoint'],
      ['readiness', 'Readiness', '.run-readiness'],
      ['settings', 'Settings', '#run-settings'],
    ].map(([key, label, selector]) => {
      const panels = Array.from(shell.querySelectorAll(selector));
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = label;
      panels.forEach((panel, i) => { if (!panel.id) panel.id = 'controls-' + key + '-' + i; });
      button.setAttribute('aria-controls', panels.map(panel => panel.id).join(' '));
      button.addEventListener('click', () => {
        show(key);
        window.scrollTo(0, 0);
      });
      nav.append(button);
      return {key, panels, button};
    });
    shell.querySelector('.topline').after(nav);
    function show(key) {
      const active = groups.find(group => group.key === key) || groups[0];
      for (const group of groups) {
        if (group === active) group.button.setAttribute('aria-current', 'page');
        else group.button.removeAttribute('aria-current');
        for (const panel of group.panels) {
          panel.hidden = group !== active;
          if (!panel.hidden && panel.tagName === 'DETAILS') panel.open = true;
        }
      }
    }
    show(viewParams.get('section'));
    const memory = document.createElement('a');
    memory.id = 'controls-memory';
    memory.textContent = 'Open project memory';
    shell.querySelector('.run-actions').append(memory);
    function reveal() {
      if (!['#lead', '#team-mix'].includes(location.hash)) return;
      show('settings');
      revealSettings();
    }
    reveal();
    window.addEventListener('hashchange', reveal);
  }
'''
