const base = '/api/student_portal/v1';
const el = id => document.getElementById(`portal-${id}`);
let token = '', current = null, projects = [], people = [];
function message(text) { el('message').textContent = text; el('message').hidden = !text; }
async function api(path, options = {}) {
  const headers = {Authorization: `Bearer ${token}`, ...(options.headers || {})};
  const response = await fetch(base + path, {...options, headers});
  if (!response.ok) { const data = await response.json().catch(() => ({})); throw new Error(data.detail || `HTTP ${response.status}`); }
  return response.status === 204 ? null : response.json();
}
const json = (method, body) => ({method, headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
async function refresh() {
  const [list, persons] = await Promise.all([api('/admin/projects'), api('/admin/people')]);
  projects = list.items; people = persons;
  el('projects').replaceChildren(new Option('Select project', ''), ...projects.map(p => new Option(p.title, p.id)));
  el('member-form').elements.person_id.replaceChildren(new Option('Select person', ''), ...people.map(p => new Option(p.name, p.id)));
  el('new').disabled = false;
  el('empty').hidden = projects.length > 0;
  if (current && !projects.some(p => p.id === current.id)) current = null;
  if (projects.length) {
    const selected = current?.id || projects[0].id;
    el('projects').value = selected;
    await select(selected);
  } else {
    el('project-form').hidden = true;
    el('extras').hidden = true;
  }
}
function row(parent, label, actions) {
  const line = document.createElement('div'); line.className = 'portal-row';
  const name = document.createElement('span'); name.textContent = label; line.append(name);
  for (const [text, callback] of actions) { const button = document.createElement('button'); button.type = 'button'; button.textContent = text; button.addEventListener('click', callback); line.append(button); }
  parent.append(line);
}
async function select(id) {
  current = await api(`/admin/projects/${id}`);
  const form = el('project-form'); form.hidden = false; el('extras').hidden = false;
  for (const key of ['title','slug','abstract','research_status','start_date','end_date']) form.elements[key].value = current[key] || '';
  el('publish').textContent = current.publication_status === 'published' ? 'Unpublish project' : 'Publish project';
  for (const group of ['members','sections','links','assets']) el(group).replaceChildren();
  for (const m of current.members) row(el('members'), `${m.name} — ${m.role}`, [['Remove', () => mutate(`/admin/projects/${id}/members/${m.person_id}/${m.role}`, {method:'DELETE'})]]);
  for (const s of current.sections) row(el('sections'), s.heading, [['Edit', async () => { const body = prompt('Markdown', s.body_markdown); if (body !== null) await mutate(`/admin/projects/${id}/sections/${s.id}`, json('PUT', {heading:s.heading, body_markdown:body, display_order:s.display_order})); }], ['Delete', () => mutate(`/admin/projects/${id}/sections/${s.id}`, {method:'DELETE'})]]);
  for (const l of current.links) row(el('links'), `${l.label}: ${l.url}`, [['Delete', () => mutate(`/admin/projects/${id}/links/${l.id}`, {method:'DELETE'})]]);
  for (const a of current.assets) row(el('assets'), `${a.label} (${a.filename}, ${a.publication_status})`, [['Preview', () => preview(a.id)], [a.publication_status === 'published' ? 'Unpublish' : 'Publish', () => mutate(`/admin/assets/${a.id}/publication`, json('PUT', {published:a.publication_status !== 'published'}))], ['Delete', () => mutate(`/admin/assets/${a.id}`, {method:'DELETE'})]]);
}
async function mutate(path, options) { try { await api(path, options); await refresh(); message('Saved.'); } catch (error) { message(error.message); } }
async function preview(id) { try { const response = await fetch(`${base}/admin/assets/${id}/file`, {headers:{Authorization:`Bearer ${token}`}}); if (!response.ok) throw new Error(`HTTP ${response.status}`); const url = URL.createObjectURL(await response.blob()); window.open(url, '_blank', 'noopener'); setTimeout(() => URL.revokeObjectURL(url), 60000); } catch (error) { message(error.message); } }
function values(form) { return Object.fromEntries(new FormData(form)); }
el('connect').onclick = async () => { token = el('token').value.trim(); try { await refresh(); message(projects.length ? `Connected. ${projects.length} project${projects.length === 1 ? '' : 's'} loaded.` : 'Connected. No projects yet; create one or import the six examples.'); } catch (error) { el('new').disabled = true; message(error.message); } };
el('projects').onchange = event => { if (event.target.value) select(event.target.value).catch(e => message(e.message)); };
el('new').onclick = () => { current = null; el('project-form').reset(); el('project-form').hidden = false; el('extras').hidden = true; };
el('project-form').onsubmit = async event => { event.preventDefault(); const body = values(event.target); for (const key of ['start_date','end_date']) if (!body[key]) body[key] = null; try { const result = await api(current ? `/admin/projects/${current.id}` : '/admin/projects', json(current ? 'PATCH' : 'POST', body)); current = result; await refresh(); message('Project saved.'); } catch (error) { message(error.message); } };
el('publish').onclick = () => current && mutate(`/admin/projects/${current.id}/publication`, json('PUT', {published:current.publication_status !== 'published'}));
el('delete').onclick = async () => { if (!current || !confirm(`Delete ${current.title} and its files?`)) return; try { await api(`/admin/projects/${current.id}`, {method:'DELETE'}); current = null; await refresh(); message('Project deleted.'); } catch (error) { message(error.message); } };
for (const [name, path, body] of [['person','/admin/people', f => values(f)], ['member',() => `/admin/projects/${current.id}/members`,f => ({...values(f),person_id:Number(f.elements.person_id.value)})], ['section',() => `/admin/projects/${current.id}/sections`,f => values(f)], ['link',() => `/admin/projects/${current.id}/links`,f => values(f)]]) {
  el(`${name}-form`).onsubmit = async event => { event.preventDefault(); if (name !== 'person' && !current) return; const target = typeof path === 'function' ? path() : path; await mutate(target, json('POST', body(event.target))); event.target.reset(); };
}
el('asset-form').onsubmit = async event => { event.preventDefault(); if (!current) return; await mutate(`/admin/projects/${current.id}/assets`, {method:'POST', body:new FormData(event.target)}); event.target.reset(); };
export function activate() {}
