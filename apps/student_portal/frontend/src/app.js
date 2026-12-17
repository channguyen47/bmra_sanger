const api = (window.BMRA_STUDENT_PORTAL_API || '/api/student_portal/v1').replace(/\/$/, '');
const standalone = !!document.querySelector('main.student-portal');
const el = id => document.getElementById(`portal-${id}`);
const state = {projects: [], selected: null, panel: 'general', loaded: false};

function node(tag, content = '', className = '') {
  const item = document.createElement(tag);
  item.textContent = content;
  if (className) item.className = className;
  return item;
}
function assetUrl(id, download = false) {
  return `${api}/assets/${id}/file${download ? '?download=true' : ''}`;
}
function message(text) {
  el('message').textContent = text;
  el('message').hidden = !text;
}
async function get(path) {
  const response = await fetch(api + path);
  if (!response.ok) throw new Error(`Could not load projects (HTTP ${response.status}).`);
  return response.json();
}
function year(project) {
  const start = project.start_date?.slice(0, 4);
  const end = project.end_date?.slice(0, 4);
  return start && end && start !== end ? `${start}–${end}` : start || end || '—';
}
function names(project, role) {
  return project.members.filter(member => member.role === role).map(member => member.name).join(', ') || '—';
}
function status(project) {
  return {completed: 'Completed', ongoing: 'In progress', planned: 'Planned'}[project.research_status] || project.research_status;
}
function showGallery() {
  state.selected = null;
  el('detail').hidden = true;
  el('gallery').hidden = false;
  if (standalone && location.hash) location.hash = '';
}
function openProject(project) {
  state.selected = project;
  state.panel = 'general';
  el('gallery').hidden = true;
  el('detail').hidden = false;
  renderDetail();
  if (standalone && location.hash.slice(1) !== encodeURIComponent(project.slug)) location.hash = encodeURIComponent(project.slug);
}
function renderGallery() {
  const body = el('projects');
  body.replaceChildren();
  el('count').textContent = `${state.projects.length} simulated projects`;
  if (!state.projects.length) {
    const row = node('tr');
    const cell = node('td', 'No published projects are available yet.');
    cell.colSpan = 8;
    cell.className = 'portal-empty';
    row.append(cell);
    body.append(row);
    return;
  }
  state.projects.forEach((project, index) => {
    const row = node('tr');
    row.append(node('td', String(index + 1), 'portal-index'));
    const imageCell = node('td');
    if (project.thumbnail_asset_id) {
      const image = node('img');
      image.src = assetUrl(project.thumbnail_asset_id);
      image.alt = '';
      image.className = 'portal-thumbnail';
      imageCell.append(image);
    } else imageCell.append(node('span', '◈', 'portal-thumbnail portal-placeholder'));
    row.append(imageCell);
    const title = node('td');
    const titleButton = node('button', project.title, 'portal-title-button');
    titleButton.type = 'button';
    titleButton.addEventListener('click', () => openProject(project));
    title.append(titleButton);
    row.append(title, node('td', names(project, 'student')), node('td', names(project, 'supervisor')), node('td', year(project)));
    const statusCell = node('td');
    statusCell.append(node('span', status(project), `portal-status portal-status-${project.research_status}`));
    const actionCell = node('td');
    const action = node('button', 'View details →', 'portal-view-button');
    action.type = 'button';
    action.setAttribute('aria-label', `View details for ${project.title}`);
    action.addEventListener('click', () => openProject(project));
    actionCell.append(action);
    row.append(statusCell, actionCell);
    body.append(row);
  });
}
function detailBlock(title, value) {
  const block = node('div', '', 'portal-fact');
  block.append(node('dt', title), node('dd', value || '—'));
  return block;
}
function sectionBlock(section) {
  const block = node('section', '', 'portal-section');
  block.append(node('h3', section.heading));
  const content = section.body_markdown.replace(/^\s*#\s+[^\n]+\n*/, '').trim();
  block.append(node('p', content || 'No details provided.'));
  return block;
}
function renderDetail() {
  const project = state.selected;
  if (!project) return;
  const root = el('detail');
  root.replaceChildren();
  const back = node('button', '← Back to projects', 'portal-back');
  back.type = 'button';
  back.addEventListener('click', showGallery);
  root.append(back);
  const heading = node('div', '', 'portal-detail-heading');
  heading.append(node('div'));
  heading.firstChild.append(node('p', `Project ${state.projects.indexOf(project) + 1} of ${state.projects.length}`, 'portal-eyebrow'), node('h2', project.title));
  heading.append(node('span', status(project), `portal-status portal-status-${project.research_status}`));
  root.append(heading);
  const layout = node('div', '', 'portal-detail-layout');
  const nav = node('nav', '', 'portal-detail-nav');
  nav.setAttribute('aria-label', 'Project details');
  for (const [key, label] of [['general', 'General information'], ['results', 'Results details']]) {
    const button = node('button', label, state.panel === key ? 'active' : '');
    button.type = 'button';
    button.setAttribute('aria-current', state.panel === key ? 'page' : 'false');
    button.addEventListener('click', () => { state.panel = key; renderDetail(); });
    nav.append(button);
  }
  const content = node('article', '', 'portal-detail-content');
  if (state.panel === 'general') {
    content.append(node('h3', 'General information'), node('p', project.abstract || 'No summary provided.', 'portal-abstract'));
    const facts = node('dl', '', 'portal-facts');
    facts.append(detailBlock('Student', names(project, 'student')), detailBlock('Supervisor', names(project, 'supervisor')), detailBlock('Research year', year(project)), detailBlock('Status', status(project)));
    content.append(facts);
    for (const section of project.sections.filter(section => !/result|conclusion|kết quả/i.test(section.heading))) content.append(sectionBlock(section));
  } else {
    content.append(node('h3', 'Results details'));
    const results = project.sections.filter(section => /result|conclusion|kết quả/i.test(section.heading));
    if (results.length) results.forEach(section => content.append(sectionBlock(section)));
    else content.append(node('p', 'Results have not been added yet.', 'portal-empty'));
    if (project.assets.length) {
      const assets = node('section', '', 'portal-section');
      assets.append(node('h3', 'Project files and graphics'));
      const grid = node('div', '', 'portal-assets');
      for (const asset of project.assets) {
        const item = node('div', '', 'portal-asset');
        if (asset.media_type.startsWith('image/')) {
          const image = node('img'); image.src = assetUrl(asset.id); image.alt = asset.label; item.append(image);
        }
        item.append(node('strong', asset.label));
        const link = node('a', `Download ${asset.filename}`); link.href = assetUrl(asset.id, true); item.append(link);
        grid.append(item);
      }
      assets.append(grid); content.append(assets);
    }
    if (project.links.length) {
      const links = node('section', '', 'portal-section'); links.append(node('h3', 'Related links'));
      for (const item of project.links) {
        const link = node('a', item.label); link.href = item.url; link.target = '_blank'; link.rel = 'noopener noreferrer';
        links.append(link);
      }
      content.append(links);
    }
  }
  layout.append(nav, content);
  root.append(layout);
}
async function load() {
  if (state.loaded) return;
  try {
    const listing = await get('/projects?limit=6');
    state.projects = await Promise.all(listing.items.map(item => get(`/projects/${encodeURIComponent(item.slug)}`)));
    state.loaded = true;
    renderGallery();
    if (standalone && location.hash) {
      const slug = decodeURIComponent(location.hash.slice(1));
      const match = state.projects.find(project => project.slug === slug);
      if (match) openProject(match);
    }
    message('');
  } catch (error) { message(error.message); }
}
if (standalone) window.addEventListener('hashchange', () => {
  const slug = decodeURIComponent(location.hash.slice(1));
  const project = state.projects.find(item => item.slug === slug);
  if (project) openProject(project); else showGallery();
});
load();
export function activate() { load(); }
