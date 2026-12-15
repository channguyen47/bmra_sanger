const api = (window.BMRA_STUDENT_PORTAL_API || '/api/student_portal/v1').replace(/\/$/, '');
const $ = id => document.getElementById(id);
const message = text => { $('message').textContent = text; };
async function get(path) { const r = await fetch(api + path); if (!r.ok) throw new Error(`Could not load project (HTTP ${r.status})`); return r.json(); }
function node(tag, text, className) { const element = document.createElement(tag); element.textContent = text; if (className) element.className = className; return element; }
function link(url, text) { const a = node('a', text); a.href = url; return a; }
function assetUrl(id, download=false) { return `${api}/assets/${id}/file${download ? '?download=true' : ''}`; }
async function gallery() {
  $('detail').hidden = true; $('gallery').hidden = false;
  const query = new URLSearchParams(new FormData($('search')));
  const data = await get('/projects?' + query);
  $('cards').replaceChildren();
  if (!data.items.length) $('cards').append(node('p', 'No published projects found.'));
  for (const p of data.items) { const card = node('div', '', 'card'); if (p.thumbnail_asset_id) { const img = document.createElement('img'); img.src = assetUrl(p.thumbnail_asset_id); img.alt = ''; card.append(img); } card.append(node('span', p.research_status, 'tag'), node('h2', p.title), node('p', p.abstract.slice(0,240)), link(`#${encodeURIComponent(p.slug)}`, 'View project')); $('cards').append(card); }
  message(`${data.total} project${data.total === 1 ? '' : 's'}`);
}
async function detail(slug) {
  const p = await get('/projects/' + encodeURIComponent(slug));
  $('gallery').hidden = true; $('detail').hidden = false; const root = $('detail'); root.replaceChildren();
  root.append(link('#', '← All projects'), node('h1', p.title), node('p', p.abstract), node('p', `Research status: ${p.research_status}`, 'tag'));
  const members = node('section', '', 'members'); members.append(node('h2', 'Project team'));
  for (const m of p.members) members.append(node('p', `${m.name}${m.academic_title ? ', ' + m.academic_title : ''} — ${m.role}${m.affiliation ? ' · ' + m.affiliation : ''}`)); root.append(members);
  const sections = node('section', '', 'sections');
  for (const s of p.sections) { sections.append(node('h2', s.heading), node('div', s.body_markdown, 'section-body')); } root.append(sections);
  const graphics = node('section', '', 'assets'); graphics.append(node('h2', 'Documents and graphics'));
  for (const a of p.assets) { const box = node('div', '', 'asset'); box.append(node('h3', a.label));
    if (a.media_type.startsWith('image/')) { const img = document.createElement('img'); img.src = assetUrl(a.id); img.alt = a.label; box.append(img); }
    if (a.media_type === 'application/pdf') { const frame = document.createElement('iframe'); frame.src = assetUrl(a.id); frame.title = a.label; box.append(frame); }
    box.append(link(assetUrl(a.id, true), `Download ${a.filename}`)); graphics.append(box); } root.append(graphics);
  if (p.links.length) { const external = node('section', '', 'panel'); external.append(node('h2','External links')); for (const l of p.links) { const a = link(l.url,l.label); a.rel='noopener noreferrer'; a.target='_blank'; external.append(node('p','')); external.lastChild.append(a); } root.append(external); }
  message('');
}
async function route() { try { const slug = decodeURIComponent(location.hash.slice(1)); if (slug) await detail(slug); else await gallery(); } catch (error) { message(error.message); } }
$('search').addEventListener('submit', e => { e.preventDefault(); gallery().catch(error => message(error.message)); });
window.addEventListener('hashchange', route); route();
