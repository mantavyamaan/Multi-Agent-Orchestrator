/* ============================================================
   THE STAND-IN PLANNER
   The demo has no language model. Simple word rules split the goal into tasks, and
   the scheduler below follows the same steps as src/nodes/scheduler.py. The workers
   only pretend: they wait a moment and say what a real one would do.
   ============================================================ */
const Engine = (() => {
  const KINDS = { Search: 'research find search compare investigate explore analyze analyse study learn review look check summarize summarise identify list collect gather read evaluate explain describe', FileSystem: 'write implement build create make generate code develop draft design produce test document prepare script plot program convert set', Memory: 'remember recall store memorize save' };
  const kindOf = word => Object.keys(KINDS).find(k => KINDS[k].split(' ').includes((word || '').toLowerCase())), VERB = Object.values(KINDS).join(' ').split(' ').join('|');
  const tidy = s => { const t = s.trim().replace(/[.\s]+$/, ''); return t.charAt(0).toUpperCase() + t.slice(1); };

  function plan(goal) {
    const tasks = [], add = (description, tool, dependencies) => { const id = 't' + (tasks.length + 1); tasks.push({ id, description: tidy(description), required_capabilities: [tool], dependencies, status: 'pending', result: null, worker_name: null }); return id; };
    const parts = goal.replace(/\s+/g, ' ').trim().split(new RegExp(`(?:[.;]\\s+|,?\\s+(?:and\\s+then|then|and|after that)\\s+|,\\s+)(?=(?:${VERB})\\b)`, 'i')).filter(p => p.trim().length > 2).slice(0, 4); let before = [], last = null;
    for (const part of parts) {
      const kind = kindOf(part.trim().split(/\s+/)[0]) || 'Search', needs = kind === 'Search' && last === 'Search' ? [] : before, both = /^compare\s+(.+?)\s+(?:and|with|to|vs\.?|versus)\s+([^,]+)$/i.exec(part.trim());
      if (both) { const a = add(`Research ${both[1]}`, 'Search', needs), b = add(`Research ${both[2]}`, 'Search', needs); before = [add(part, 'Search', [a, b])]; }
      else { const id = add(part, kind, needs); before = kind === 'Search' && last === 'Search' ? [...before, id] : [id]; }
      last = kind;
    }
    if (/\b(script|code|python|javascript|app|wrapper|function|program|implement|benchmark|api|website|tool)\b/i.test(goal) && last === 'FileSystem' && tasks.length < 7) { add('Test it and fix what breaks', 'FileSystem', before); add('Write a short guide for it', 'FileSystem', before); }
    else if (tasks.length === 1) { const id = tasks[0].id, check = add('Check the facts', 'Search', [id]); add('Write the answer', 'FileSystem', [id, check]); }
    return tasks;
  }
  const DOES = { Search: 'A real worker searches the web and Wikipedia for this, and writes down what it finds.', FileSystem: 'A real worker writes this into files on your computer, and reports what it made.', Memory: 'A real worker keeps this in the long-term memory, so that later tasks and later runs can use it.' };

  /* like the service, the page saves every run after each step, but only until you reload it */
  const runs = new Map();
  async function run(goal, { signal, onEvent, onId }, saved) {
    const id = saved?.task_id || 'demo' + Math.random().toString(16).slice(2, 10), planned = Object.keys(saved?.tasks || {}).length > 0; onId?.(id);
    const from = performance.now(), wait = ms => new Promise((done, fail) => { if (signal.aborted) return fail(new DOMException('Aborted', 'AbortError')); const t = setTimeout(done, ms); signal.addEventListener('abort', () => { clearTimeout(t); fail(new DOMException('Aborted', 'AbortError')); }, { once: true }); });
    const messages = saved ? [...saved.messages] : [{ role: 'user', name: 'user', content: goal }], save = more => runs.set(id, { ...runs.get(id), task_id: id, messages, errors: [], step_count: steps, ...more });
    const say = (name, content) => { const m = { role: 'system', name, content }; messages.push(m); return [m]; }; let steps = saved?.step_count || 0;
    /* a task that was cut off starts again, and one that is done stays done */
    if (!planned) { save({ tasks: {}, status: 'interrupted' }); await wait(1100); }
    const tasks = Object.fromEntries((planned ? Object.values(saved.tasks).map(t => (t.status === 'running' ? { ...t, status: 'pending' } : t)) : plan(messages[0].content)).map(t => [t.id, t]));
    if (!planned) { steps++; onEvent({ node: 'planner', update: { tasks: { ...tasks }, status: 'planned', messages: say('Planner', `Generated DAG of ${Object.keys(tasks).length} tasks.`) } }); save({ tasks }); }
    for (;;) {
      await wait(500); steps++; save({ tasks }); const all = Object.values(tasks); if (all.every(t => t.status === 'completed')) { onEvent({ node: 'scheduler', update: { status: 'finished' } }); break; }
      const ready = all.filter(t => t.status === 'pending' && t.dependencies.every(d => tasks[d].status === 'completed')); ready.forEach(t => { tasks[t.id] = { ...t, status: 'running' }; });
      onEvent({ node: 'scheduler', update: { tasks: Object.fromEntries(ready.map(t => [t.id, tasks[t.id]])), status: 'scheduling' } });
      await Promise.all(ready.map(async (t, i) => { await wait(1300 + 450 * i + 60 * (t.description.length % 9)); steps++; const result = DOES[t.required_capabilities[0]]; tasks[t.id] = { ...tasks[t.id], status: 'completed', result, worker_name: 'DynamicWorker' }; save({ tasks }); onEvent({ node: 'worker', update: { tasks: { [t.id]: tasks[t.id] }, messages: say(`Worker-${t.id}`, `**${t.description}**\n\n${result}`) } }); }));
    }
    await wait(300); say('Finish', 'To run real goals with live models, get the code from [GitHub](https://github.com/mantavyamaan/Multi-Agent-Orchestrator), follow the Quick Start, and add your API key.');
    save({ tasks, status: 'finished' });
    onEvent({ node: 'END', update: { messages, tasks, errors: [], status: 'finished', step_count: steps }, meta: { step_count: steps, elapsed_seconds: +((performance.now() - from) / 1000).toFixed(1), status: 'finished' } });
  }
  const saved = async id => { const r = runs.get(id); if (!r) throw new Error('This page forgets its runs when you reload it.'); return JSON.parse(JSON.stringify(r)); };
  return { demo: true, run, plan, saved, resume: async (id, watch) => run('', watch, await saved(id)) };
})();
