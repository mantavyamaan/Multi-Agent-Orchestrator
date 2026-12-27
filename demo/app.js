/* ─── SMALL TOOLS FOR THE SCREEN ───────────────────────────── */
const $=(q,el=document)=>el.querySelector(q), all=(q,el=document)=>[...el.querySelectorAll(q)];
const esc=s=>String(s??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const setMetal=(el,text)=>{ el.textContent=text; el.dataset.t=text; };
const range=el=>el.style.setProperty("--p",(el.value-el.min)/(el.max-el.min));
let toastTimer; function toast(text){ const t=$("#toast"); t.textContent=text; t.classList.add("on"); clearTimeout(toastTimer); toastTimer=setTimeout(()=>t.classList.remove("on"),3200); }
/* light on the glass follows the mouse, and words of metal catch it */
if(!matchMedia("(max-width: 1020px), (hover: none) and (pointer: coarse)").matches){
  addEventListener("pointermove",e=>{ const f=e.target.closest?.(".foil"); if(f){ const b=f.getBoundingClientRect(); f.style.setProperty("--mx",e.clientX-b.left+"px"); f.style.setProperty("--my",e.clientY-b.top+"px"); } const h=$("h1.metal"); if(h){ const b=h.getBoundingClientRect(); h.style.setProperty("--sheen",e.clientX-b.left-130+"px"); } },{passive:true});
}
/* tabs: one row of buttons, one pane for each */
function tabs(row,onShow=()=>{}){
  const list=all("[role=tab]",row), show=(id,focus)=>{ row.style.setProperty("--i",Math.max(0,list.findIndex(b=>b.dataset.tab===id))); list.forEach(b=>{ const on=b.dataset.tab===id; b.setAttribute("aria-selected",on); b.tabIndex=on?0:-1; if(on&&focus) b.focus(); $("#p-"+b.dataset.tab).hidden=!on; }); onShow(id); };
  row.addEventListener("click",e=>{ const b=e.target.closest("[role=tab]"); if(b&&!b.disabled) show(b.dataset.tab); });
  row.addEventListener("keydown",e=>{ const by={ArrowRight:1,ArrowLeft:-1}[e.key]; if(!by) return; const on=list.filter(b=>!b.disabled), i=on.findIndex(b=>b.getAttribute("aria-selected")==="true"); show(on[(i+by+on.length)%on.length].dataset.tab,true); e.preventDefault(); });
  return show;
}
/* numbers under the scene: light sweeps over one that changed, and a share gets a bar */
all(".fact b").forEach(b=>{ let was=b.textContent, at=0; const see=()=>{ const t=b.textContent.trim(), f=b.closest(".fact"), of=/([\d.]+)\s*(?:of|\/)\s*([\d.]+)/.exec(t), share=/([\d.]+)\s*%/.exec(t), now=performance.now(); f.style.setProperty("--w",of&&+of[2]?Math.min(1,of[1]/of[2]):share?Math.min(1,share[1]/100):0); if(t!==was&&now-at>1500){ f.classList.remove("hit"); void f.offsetWidth; f.classList.add("hit"); } if(t!==was) at=now; was=t; }; new MutationObserver(see).observe(b,{childList:true,characterData:true,subtree:true}); });
{ const v=$(".verdict"); let at=0; if(v) new MutationObserver(()=>{ const now=performance.now(); if(now-at<400) return; at=now; v.classList.remove("new"); void v.offsetWidth; v.classList.add("new"); }).observe(v,{childList:true,characterData:true,subtree:true}); }
/* the four drawings get depth: the same lines twice more behind them, and a light that runs along the bright ones */
all(".steps4 article > svg").forEach((svg,n)=>{ const art=document.createElement("div"), deck=document.createElement("div"); art.className="art"; deck.className="deck"; svg.before(art); art.append(deck); for(let i=0;i<2;i++){ const c=svg.cloneNode(true); c.classList.add("under"); deck.prepend(c); } deck.append(svg);
  all(".hard",svg).slice(0,3).forEach((line,i)=>{ const p=line.cloneNode(); p.setAttribute("class","pulse"); p.setAttribute("pathLength","1"); p.style.animationDelay=-(n*0.7+i*0.5)+"s"; line.after(p); });
  const card=svg.closest("article"); card.addEventListener("pointermove",e=>{ if(e.pointerType!=="mouse") return; const b=card.getBoundingClientRect(); card.style.setProperty("--tx",((e.clientX-b.left)/b.width-0.5).toFixed(3)); card.style.setProperty("--ty",((e.clientY-b.top)/b.height-0.5).toFixed(3)); },{passive:true}); card.addEventListener("pointerleave",()=>{ card.style.setProperty("--tx",0); card.style.setProperty("--ty",0); }); });
{ const io=new IntersectionObserver(list=>list.forEach(e=>e.target.classList.toggle("live",e.isIntersecting))); all(".steps4 article").forEach(x=>io.observe(x)); }
/* panels further down swing up as they come into view */
if(!matchMedia("(prefers-reduced-motion: reduce)").matches){ const io=new IntersectionObserver(list=>list.forEach(e=>{ if(e.isIntersecting){ e.target.classList.add("in"); io.unobserve(e.target); } }),{rootMargin:"0px 0px -6% 0px"}); all("#how .foil").forEach((x,i)=>{ x.classList.add("wait"); x.style.setProperty("--d",(x.closest(".steps4")?i%4*70:0)+"ms"); io.observe(x); }); }
const copyText=async(text,said="Copied")=>{ try{ await navigator.clipboard.writeText(text); }catch{ const a=document.createElement("textarea"); a.value=text; a.style.cssText="position:fixed;opacity:0"; document.body.append(a); a.select(); document.execCommand("copy"); a.remove(); } toast(said); };

/* ============================================================
   THE SCREEN
   The same for the live demo and for the app on your computer. Engine sends the
   events of a run: planner.js in the demo, api.js next to the real service.
   ============================================================ */
const names = all('[data-task]'), scene = Scene({ host: $('#scene'), box: $('#box'), words: () => $('#words'), tags: { planner: $('#n-planner'), scheduler: $('#n-scheduler'), finish: $('#n-finish'), tasks: names } }).start();
const show = tabs($('.bar [role=tablist]')), still = matchMedia('(prefers-reduced-motion: reduce)').matches, narrow = () => innerWidth <= 1020;
const run = { on: false, stop: null, tasks: {}, order: [], steps: 0, wide: 0, clock: 0, id: null, over: false };
const many = (n, one, more = one + 's') => `${n} ${n === 1 ? one : more}`, open = b => { b.disabled = false; };

/* ─── THE GOAL ─────────────────────────────────────────────── */
const goal = $('#task'), count = () => { const n = goal.value.length; $('#count').textContent = `${n} / 2000`; $('#count').classList.toggle('full', n > 1600); };
goal.addEventListener('input', count);
$('#tries').addEventListener('click', e => { const b = e.target.closest('.chip'); if (b && !run.on) { goal.value = b.dataset.prompt; count(); begin(); } });
goal.addEventListener('keydown', e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) begin(); });
const wrong = task => (!task || task.length < 10 ? 'Please describe your objective in at least 10 characters.' : task.length > 2000 ? 'Objective must be under 2000 characters.' : null);

/* ─── RECENT RUNS ──────────────────────────────────────────── */
const recent = () => { try { return JSON.parse(localStorage.getItem('mao_history') || '[]'); } catch { return []; } };
function past() { const runs = recent(); $('#past').innerHTML = runs.slice(0, 5).map((r, i) => `<div><button type="button" data-i="${i}"><b>${esc(r.task.length > 110 ? r.task.slice(0, 110) + '…' : r.task)}</b><span>${esc(r.date)} · ${esc(String(r.status).replaceAll('_', ' '))}</span></button>${r.id && Engine.saved ? `<button type="button" class="chip" data-open="${esc(r.id)}">Open this run</button>` : ''}</div>`).join('') || '<p class="hint">No runs yet.</p>'; }
function remember(task, status, id = run.id) { try { localStorage.setItem('mao_history', JSON.stringify([{ task, status, ...(id ? { id } : {}), date: new Date().toLocaleString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }) }, ...recent().filter(r => !id || r.id !== id)].slice(0, 10))); } catch { /* private window */ } past(); }
$('#past').addEventListener('click', e => { const b = e.target.closest('button'); if (!b) return; if (b.dataset.open) { reopen(b.dataset.open); return; } goal.value = recent()[b.dataset.i].task; count(); show('goal'); goal.focus(); });
past();

/* ─── A RUN, STEP BY STEP ──────────────────────────────────── */
/* an event comes when a step is done, so it says who works next */
function crew(states) { const say = { on: 'Working…', done: 'Done', '': 'Idle' }; all('[data-agent]').forEach(el => { const s = typeof states === 'string' ? states : states[el.dataset.agent] || '', busy = Object.values(run.tasks).filter(t => t.status === 'running').length; el.className = s; $('i', el).textContent = s === 'on' && el.dataset.agent === 'worker' && busy ? `Working on ${many(busy, 'task')}…` : say[s]; }); }
function next(node) {
  const busy = Object.values(run.tasks).some(t => t.status === 'running'), worked = Object.values(run.tasks).some(t => ['completed', 'failed'].includes(t.status));
  crew(node === 'planner' ? { planner: 'done', scheduler: 'on' } : { planner: 'done', scheduler: node === 'worker' && !busy ? 'on' : 'done', worker: busy ? 'on' : worked ? 'done' : '' });
}
const arrow = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h13m-5-5l5 5-5 5"/></svg>';
function step(name) { $('#path').insertAdjacentHTML('beforeend', `${$('#path').children.length ? arrow : ''}<span class="chip bright">${esc(name)}</span>`); }
const label = { pending: 'Waiting', running: 'Working…', completed: 'Done', failed: 'Failed', skipped: 'Skipped' };
/* how a run can end. Only the first means that all of the work was done */
const ENDS = { finished: ['', 'Workflow completed'], finished_with_errors: ['The run finished, but some tasks failed.', 'Finished, with errors'], failed: ['The run failed. No task was completed.', 'The run failed'], stopped_step_limit: ['The run stopped at its limit for tasks.', 'Stopped at the task limit'], stopped_error_limit: ['The run stopped because too many tasks failed.', 'Stopped after too many errors'], stopped_timeout: ['The run stopped because its time was up.', 'Stopped at the time limit'] };
function draw() {
  const list = run.order.map(id => run.tasks[id]), done = list.filter(t => t.status === 'completed').length; $('#f-tasks').textContent = list.length ? `${done} of ${list.length}` : '–'; $('#f-wide').textContent = run.wide || '–'; $('#f-steps').textContent = run.steps || '–';
  $('#tasks').innerHTML = list.map(t => `<section class="card foil job ${t.status === 'running' ? 'on' : t.status === 'completed' ? 'done' : ['failed', 'skipped'].includes(t.status) ? 'lost' : ''}"><h2><span class="lamp" aria-hidden="true"></span>${esc(t.description)}</h2><div class="chips"><span class="chip"><i>${esc(t.id)}</i> ${label[t.status] || esc(t.status)}</span>${(t.required_capabilities || []).map(c => `<span class="chip"><i>Uses</i> ${esc(c)}</span>`).join('')}${(t.dependencies || []).length ? `<span class="chip"><i>Needs</i> ${t.dependencies.map(esc).join(', ')}</span>` : ''}</div></section>`).join('') || '<p class="note">The planner is still thinking.</p>';
  scene.order().forEach((id, i) => { const t = run.tasks[id]; if (names[i] && t) names[i].innerHTML = `<b>${esc(t.description)}</b>${scene.small ? '' : `<i>${esc((t.required_capabilities || []).join(', '))}</i>`}`; });
}
/* a quick service sends all its events at once. Each one still gets its moment on the stage */
const sleep = ms => new Promise(r => setTimeout(r, ms)); let queue = Promise.resolve(), free = 0;
const paced = (event, signal) => { queue = queue.then(async () => { const wait = free - performance.now(); if (wait > 0 && !still) await sleep(wait); if (signal.aborted) return; take(event); free = performance.now() + ({ planner: 1300, scheduler: 700, worker: 650 }[event.node] || 0); }); };
function take({ node, update, meta, error }) {
  if (node === 'END') return finish(update, meta);
  if (node === 'ERROR') { run.over = true; step('Error'); crew(''); scene.halt(); $('#verdict').innerHTML = `<b>The run stopped with an error.</b> ${esc(error)}`; toast('The run stopped with an error'); remember(run.goal, 'error'); pause(); return; }
  run.steps++; step(node.charAt(0).toUpperCase() + node.slice(1)); const changed = Object.values(update?.tasks || {});
  if (node === 'planner' && !changed.length) $('#verdict').innerHTML = '<b>The planner couldn\'t make a plan.</b>';
  else if (node === 'planner') { changed.forEach(t => { run.tasks[t.id] = t; run.order.push(t.id); }); scene.tasks(changed); $('#verdict').innerHTML = `<b>The planner made ${many(changed.length, 'task')}.</b> ${changed.some(t => t.dependencies?.length) ? 'The pipes show which ones have to wait.' : 'None of them has to wait.'}`; }
  else {
    changed.forEach(t => { run.tasks[t.id] = t; scene.state(t.id, t.status); });
    if (node === 'scheduler') { const off = changed.filter(t => t.status === 'running'); if (off.length) scene.schedule(off.map(t => t.id)); run.wide = Math.max(run.wide, off.length); if (off.length) $('#verdict').innerHTML = `<b>${off.length > 1 ? `${off.length} tasks start together.` : 'The next task starts.'}</b> ${esc(off.map(t => t.description).join(' · '))}`; }
    else if (changed.length) { const t = changed[0], left = run.order.filter(id => !['completed', 'failed', 'skipped'].includes(run.tasks[id].status)).length; $('#verdict').innerHTML = `<b>${t.status === 'failed' ? 'Failed' : 'Done'}: ${esc(t.description)}.</b> ${left ? `${many(left, 'task')} left.` : 'That was the last one.'}`; }
  }
  next(node); draw();
}
const md = text => (typeof marked !== 'undefined' && typeof DOMPurify !== 'undefined' ? DOMPurify.sanitize(marked.parse(text || '')) : `<p style="white-space:pre-wrap">${esc(text)}</p>`);
function finish(state, meta) {
  const how = meta?.status || 'finished', full = how === 'finished', [said, short] = ENDS[how] || [`The run ended: ${how.replaceAll('_', ' ')}.`, 'The run ended early']; run.over = true; step('End'); if (full) crew('done'); else all('[data-agent].on').forEach(el => { el.className = ''; $('i', el).textContent = 'Idle'; }); scene.finish(full); if (meta?.step_count) run.steps = meta.step_count; const errors = state?.errors || [], messages = (state?.messages || []).filter(m => m.role !== 'user' && m.name !== 'user'), tasks = Object.keys(run.tasks).length;
  $('#errors').hidden = !errors.length; $('#error-list').innerHTML = errors.map(e => `<li>${esc(e)}</li>`).join('');
  $('#results').innerHTML = messages.map(m => `<section class="card foil"><h2>${esc(m.name.replace(/^Worker-/, 'Worker '))}</h2><div class="md" style="margin-top:10px">${md(m.content)}</div></section>`).join('') || '<p class="note">No output produced.</p>';
  all('#results a').forEach(a => { a.target = '_blank'; a.rel = 'noopener'; }); all('#results pre').forEach(pre => { const box = document.createElement('div'); box.className = 'code'; pre.replaceWith(box); box.append(pre); box.insertAdjacentHTML('beforeend', '<button type="button">Copy</button>'); });
  clearInterval(run.clock); if (meta?.elapsed_seconds != null) $('#f-time').innerHTML = `${meta.elapsed_seconds} <small>s</small>`; draw(); open($('#t-results'));
  $('#verdict').innerHTML = `<b>${tasks === 1 ? 'The task is' : tasks === 2 ? 'Both tasks are' : `All ${tasks} tasks are`} done.</b> ${run.wide > 1 ? `Up to ${run.wide} ran at the same time.` : run.part ? '' : tasks > 1 ? 'They ran one after another, because each needed the one before.' : ''}`; if (!full) $('#verdict').innerHTML = `<b>${esc(said)}</b> ${errors.length ? 'The Results tab says what went wrong.' : 'The tasks that were finished stay on the map.'}`;
  if (how === 'stopped_timeout') pause(); if (run.shown) return void show('results'); remember(run.goal, how); toast(short); show('results');
}
/* a run that was cut off keeps its finished tasks, and can go on from there */
function pause() { $('#paused').hidden = !(run.id && Engine.resume); }
function clean(task) {
  Object.assign(run, { tasks: {}, order: [], steps: 0, wide: 0, goal: task, over: false, shown: false, part: false }); $('#paused').hidden = true;
  $('#path').innerHTML = ''; $('#results').innerHTML = ''; $('#t-results').disabled = true; open($('#t-run')); draw(); $('#f-time').textContent = '–'; names.forEach(el => { el.innerHTML = ''; });
}
/* puts a saved run back on the map */
function rebuild(state) {
  const list = Object.values(state.tasks || {}); clean((state.messages || []).find(m => m.role === 'user')?.content || ''); run.part = true; run.id = state.task_id || run.id; run.steps = state.step_count || 0;
  if (!list.length) return; list.forEach(t => { run.tasks[t.id] = t; run.order.push(t.id); }); scene.planning(); scene.tasks(list); list.forEach(t => scene.state(t.id, t.status)); draw();
}
async function reopen(id) {
  if (run.on) { toast('Stop the run on the screen first'); return; } let state; try { state = await Engine.saved(id); } catch (e) { toast(e.message === 'Failed to fetch' ? 'The service isn\'t answering' : e.message); return; }
  if (state.status !== 'running') { const list = recent(), kept = list.find(r => r.id === id); if (kept && !(state.status === 'interrupted' && /^(stopped|cut)/.test(kept.status))) { kept.status = state.status; try { localStorage.setItem('mao_history', JSON.stringify(list)); } catch { /* private window */ } past(); } }
  run.id = id; rebuild(state); run.shown = true; crew(''); show('run');
  if (state.status === 'interrupted') { scene.halt(); pause(); $('#verdict').innerHTML = '<b>This run was cut off.</b> Its finished tasks are saved, and it can go on from there.'; }
  else if (state.status === 'running') $('#verdict').innerHTML = '<b>The service is still working on this run.</b> Open it again in a moment.';
  else { finish(state, { status: state.status, step_count: state.step_count }); $('#f-time').textContent = '–'; }
}
function begin() { const task = goal.value.trim(), problem = wrong(task); if (run.on) return; $('#problem').hidden = !problem; $('#problem').textContent = problem || ''; if (problem) { goal.focus(); return; } start(task); }
async function start(task, saved) {
  if (run.on) return;
  goal.blur(); Object.assign(run, { on: true, stop: new AbortController() }); if (!saved) run.id = null; const btn = $('#go'), words = btn.innerHTML, signal = run.stop.signal, from = performance.now(); btn.disabled = true; btn.innerHTML = '<i class="spin"></i> Running…'; $('#abort').hidden = false;
  if (saved) { rebuild(saved); $('#verdict').textContent = 'The run goes on from its last saved step…'; if (run.order.length) next('worker'); else { crew({ planner: 'on' }); scene.planning(); } } else { clean(task); $('#verdict').textContent = 'The planner is reading your goal…'; crew({ planner: 'on' }); scene.planning(); } show('run'); queue = Promise.resolve(); free = performance.now() + 700;
  run.clock = setInterval(() => { $('#f-time').innerHTML = `${((performance.now() - from) / 1000).toFixed(0)} <small>s</small>`; }, 1000); if (narrow()) $('#words').scrollIntoView({ behavior: still ? 'auto' : 'smooth', block: 'start' });
  const watch = { signal, onEvent: e => paced(e, signal), onId: id => { run.id = id || run.id; } };
  try { await (saved ? Engine.resume(run.id, watch) : Engine.run(task, watch)); await queue; if (signal.aborted) throw new DOMException('Aborted', 'AbortError'); if (!run.over) throw new Error('The service stopped answering before the run was over.'); }
  catch (e) {
    scene.halt(); crew(''); const begun = run.order.length > 0; if (run.id) { remember(run.goal, e.name === 'AbortError' ? 'stopped' : 'cut off'); pause(); } if (e.name === 'AbortError') { step('Stopped'); $('#verdict').innerHTML = '<b>You stopped the run.</b> The tasks that were finished stay on the map.'; toast('Workflow stopped'); }
    else { console.error(e); if (!begun) scene.rest(); const title = begun || saved ? 'The run was cut off' : 'The run couldn\'t start'; $('#verdict').innerHTML = `<b>${title}.</b> ${esc(e.message === 'Failed to fetch' || e.message === 'network error' ? 'The service isn\'t answering. Start it with python -m src.api and try again.' : e.message)}`; toast(title); online(); }
  } finally { clearInterval(run.clock); run.on = false; run.stop = null; btn.disabled = false; btn.innerHTML = words; $('#abort').hidden = true; }
}
$('#form').addEventListener('submit', e => { e.preventDefault(); begin(); }); $('#resume').addEventListener('click', async () => { if (run.on) return; try { const state = await Engine.saved(run.id); if (state.status === 'interrupted') start(null, state); else reopen(run.id); } catch (e) { toast(e.message === 'Failed to fetch' ? 'The service isn\'t answering' : e.message); } }); $('#abort').addEventListener('click', () => run.stop?.abort());
$('#results').addEventListener('click', e => { const b = e.target.closest('.code button'); if (b) copyText($('pre', b.parentElement).innerText, 'Code copied'); });
$('#copy-all').addEventListener('click', () => copyText($('#results').innerText, 'Results copied'));

/* ─── ONLY ON YOUR COMPUTER: which models run ──────────────── */
async function online() {
  const el = $('#state'); if (!el) return;
  try { const s = await Engine.status(); el.textContent = s.mode === 'live' ? `Live: ${s.router_model_name} plans, ${s.worker_model_name} works` : 'Mock mode'; el.title = s.mode === 'live' ? '' : 'Set AGENT_MODE=live in your .env file to use real models'; el.classList.remove('off'); } catch { el.textContent = 'Service offline'; el.classList.add('off'); }
}
online();
