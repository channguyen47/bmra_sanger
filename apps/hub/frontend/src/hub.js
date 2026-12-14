import { apiGet, showMessage } from '/shared/components.js';

const modules = window.BMRA_MODULES || {};
const host = document.getElementById('module-host');
const navigation = document.getElementById('module-navigation');
const cards = document.getElementById('module-cards');
const pages = new Map();

for (const [id, module] of Object.entries(modules)) {
  const button = document.createElement('button');
  button.className = 'nav-item';
  button.dataset.page = id;
  button.textContent = module.name;
  navigation.append(button);
  const card = document.createElement('button');
  card.className = 'module-card';
  if (module.logo) {
    const logo = document.createElement('img');
    logo.className = 'module-logo';
    logo.src = module.logo;
    logo.alt = '';
    card.append(logo);
  }
  const name = document.createElement('strong');
  name.textContent = module.name;
  card.append(name);
  const description = document.createElement('span');
  description.className = 'module-description';
  description.textContent = module.description || '';
  card.append(description);
  card.addEventListener('click', () => navigate(id));
  cards.append(card);
  button.addEventListener('click', () => navigate(id));
}

document.querySelector('[data-page="home"]').addEventListener('click', () => navigate('home'));
document.querySelector('.brand').addEventListener('click', event => { event.preventDefault(); navigate('home'); });

const shell = document.querySelector('.shell');
const railButton = document.getElementById('toggle-menu');
const mobileButton = document.getElementById('mobile-menu-toggle');
function updateMenuControls() {
  const mobile = window.matchMedia('(max-width: 850px)').matches;
  if (mobile) shell.classList.remove('menu-collapsed');
  const expanded = mobile ? shell.classList.contains('mobile-menu-open') : !shell.classList.contains('menu-collapsed');
  railButton.textContent = mobile ? '×' : expanded ? '‹' : '›';
  railButton.setAttribute('aria-expanded', String(expanded));
  railButton.setAttribute('aria-label', mobile ? 'Close menu' : expanded ? 'Collapse menu' : 'Expand menu');
  mobileButton.setAttribute('aria-expanded', String(mobile && expanded));
  mobileButton.setAttribute('aria-label', mobile && expanded ? 'Close menu' : 'Open menu');
}
railButton.addEventListener('click', () => { shell.classList.toggle('menu-collapsed'); updateMenuControls(); });
mobileButton.addEventListener('click', () => { shell.classList.toggle('mobile-menu-open'); updateMenuControls(); });
window.matchMedia('(max-width: 850px)').addEventListener('change', updateMenuControls);
updateMenuControls();

async function navigate(id) {
  if (id !== 'home' && !modules[id]) return;
  if (id !== 'home' && !pages.has(id)) {
    const module = modules[id];
    try {
      const stylesheet = document.createElement('link');
      stylesheet.rel = 'stylesheet';
      stylesheet.href = module.ui_prefix + 'style.css';
      document.head.append(stylesheet);
      const markup = await apiGet(module.ui_prefix + 'module.html', 'text');
      const wrapper = document.createElement('div');
      wrapper.innerHTML = markup;
      host.append(wrapper);
      const frontend = await import(module.ui_prefix + 'src/app.js');
      pages.set(id, frontend);
    } catch (error) {
      showMessage(document.getElementById('hub-message'), `Could not load ${module.name}: ${error.message}`, true);
      return;
    }
  }
  document.querySelectorAll('.page').forEach(node => node.classList.toggle('active', node.id === `${id}-page`));
  document.querySelectorAll('.nav-item').forEach(node => node.classList.toggle('active', node.dataset.page === id));
  document.getElementById('breadcrumb').textContent = id === 'home' ? 'Overview' : `Modules / ${modules[id].name}`;
  shell.classList.remove('mobile-menu-open');
  updateMenuControls();
  location.hash = id === 'home' ? '' : id;
  if (id !== 'home') pages.get(id)?.activate?.();
}

navigate(location.hash.slice(1) || 'home');
