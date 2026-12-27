/* ============================================================
   THE ORCHESTRATOR'S OWN SERVICE
   Runs go to the FastAPI service that this page came from. It answers with a
   stream of events, one for every step of the graph.
   ============================================================ */
const Engine = {
  demo: false,
  status: async () => { const r = await fetch('/api/status'); if (!r.ok) throw new Error(r.status); return r.json(); },
  run: (task, watch) => Engine.follow('/api/run', watch, { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ task }) }),
  /* every run is saved after each step, so one that was cut off can go on */
  saved: async id => { const r = await fetch('/api/runs/' + encodeURIComponent(id)); if (!r.ok) throw new Error(await Engine.problem(r)); return r.json(); },
  resume: (id, watch) => Engine.follow(`/api/runs/${encodeURIComponent(id)}/resume`, watch),
  problem: async response => { const e = await response.json().catch(() => ({})), d = Array.isArray(e.detail) ? e.detail.map(x => x.msg).join('. ') : e.detail || e.error; return d || response.statusText || 'Server error'; },
  async follow(path, { signal, onEvent, onId }, more = {}) {
    const response = await fetch(path, { method: 'POST', signal, ...more });
    if (!response.ok) throw new Error(await Engine.problem(response));
    onId?.(response.headers.get('X-Run-ID')); const reader = response.body.getReader(), decoder = new TextDecoder(); let buffer = '';
    for (;;) {
      const { value, done } = await reader.read(); if (done) return;
      buffer += decoder.decode(value, { stream: true }); const lines = buffer.split('\n'); buffer = lines.pop();
      for (const line of lines) { if (!line.startsWith('data: ')) continue; let event; try { event = JSON.parse(line.slice(6)); } catch { continue; } onEvent(event); }
    }
  }
};
