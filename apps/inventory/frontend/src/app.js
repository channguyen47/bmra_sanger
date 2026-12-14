import { apiRequest, showMessage } from '/shared/components.js';

const base = '/api/inventory/v1';
const root = document.getElementById('inventory-page');
const menu = root.querySelector('#inventory-tables');
const grid = root.querySelector('#inventory-grid');
const message = root.querySelector('#inventory-message');
const search = root.querySelector('#inventory-search');
const size = 100;
let tables = [];
let table = null;
let offset = 0;
let total = 0;
let rows = [];
let searchTimer;

function notice(value, error = false) { showMessage(message, value, error); }
function cellValue(value) { return value == null ? '' : typeof value === 'object' ? JSON.stringify(value) : String(value); }
function parseValue(text, original) {
  if (typeof original === 'number' && text.trim() !== '' && Number.isFinite(Number(text))) return Number(text);
  if (typeof original === 'boolean' && ['true', 'false'].includes(text.toLowerCase())) return text.toLowerCase() === 'true';
  return text;
}

function renderMenu() {
  menu.replaceChildren();
  for (const item of tables) {
    const button = document.createElement('button');
    button.type = 'button'; button.textContent = item.label;
    button.classList.toggle('active', table?.id === item.id);
    button.addEventListener('click', () => selectTable(item));
    menu.append(button);
  }
}

function renderGrid() {
  grid.replaceChildren();
  const fields = [...new Set([...(table?.fields || []), ...rows.flatMap(row => Object.keys(row.data))])];
  const tableElement = document.createElement('table');
  const head = document.createElement('thead');
  const header = document.createElement('tr');
  for (const label of ['Row', ...fields, 'Save']) {
    const th = document.createElement('th'); th.textContent = label; header.append(th);
  }
  head.append(header); tableElement.append(head);
  const body = document.createElement('tbody');
  for (const row of rows) {
    const tr = document.createElement('tr');
    const idCell = document.createElement('td'); idCell.textContent = row.source_row ? `${row.source_row} · #${row.id}` : `#${row.id}`; tr.append(idCell);
    const edited = structuredClone(row.data);
    for (const field of fields) {
      const td = document.createElement('td');
      const input = document.createElement('input');
      input.setAttribute('aria-label', `${field}, row ${row.id}`);
      input.value = cellValue(row.data[field]);
      input.addEventListener('input', () => { edited[field] = parseValue(input.value, row.data[field]); input.classList.add('modified'); });
      td.append(input); tr.append(td);
    }
    const action = document.createElement('td'); action.className = 'row-actions';
    const save = document.createElement('button'); save.type = 'button'; save.textContent = 'Save';
    save.addEventListener('click', async () => {
      save.disabled = true;
      try {
        await apiRequest(base, `/tables/${table.id}/rows/${row.id}`, {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({revision: row.revision, data: edited})});
        notice(`Saved row #${row.id}`); await loadRows();
      } catch (error) { notice(error.message, true); save.disabled = false; }
    });
    action.append(save); tr.append(action); body.append(tr);
  }
  tableElement.append(body); grid.append(tableElement);
  if (!rows.length) grid.textContent = table ? 'No rows match this table and search.' : 'Select a table.';
  root.querySelector('#inventory-count').textContent = `${total} rows`;
  root.querySelector('#inventory-page-label').textContent = total ? `${offset + 1}–${Math.min(offset + rows.length, total)} of ${total}` : '0 rows';
  root.querySelector('#inventory-prev').disabled = offset === 0;
  root.querySelector('#inventory-next').disabled = offset + size >= total;
}

async function loadRows() {
  if (!table) return;
  const selected = table.id;
  try {
    const result = await apiRequest(base, `/tables/${selected}/rows?${new URLSearchParams({q: search.value, limit: size, offset})}`);
    if (table.id !== selected) return;
    rows = result.rows; total = result.total; renderGrid(); notice('');
  } catch (error) { rows = []; total = 0; renderGrid(); notice(error.message, true); }
}

function selectTable(item) { table = item; offset = 0; search.value = ''; root.querySelector('#inventory-title').textContent = item.label; renderMenu(); loadRows(); }

search.addEventListener('input', () => { clearTimeout(searchTimer); searchTimer = setTimeout(() => { offset = 0; loadRows(); }, 250); });
root.querySelector('#inventory-prev').addEventListener('click', () => { offset = Math.max(0, offset - size); loadRows(); });
root.querySelector('#inventory-next').addEventListener('click', () => { offset += size; loadRows(); });
root.querySelector('#inventory-add').addEventListener('click', async () => {
  if (!table) return;
  try {
    const created = await apiRequest(base, `/tables/${table.id}/rows`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({data: Object.fromEntries(table.fields.map(field => [field, '']))})});
    offset = Math.floor(total / size) * size;
    await loadRows(); notice(`Added row #${created.id}. Edit its cells and save.`);
  } catch (error) { notice(error.message, true); }
});
root.querySelector('#inventory-export').addEventListener('click', () => {
  if (!table) return;
  location.href = `${base}/tables/${table.id}/export?${new URLSearchParams({format: 'csv', q: search.value})}`;
});

export async function activate() {
  if (tables.length) return;
  try { tables = await apiRequest(base, '/tables'); renderMenu(); selectTable(tables[0]); }
  catch (error) { notice(error.message, true); }
}
