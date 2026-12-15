import { apiRequest, showMessage } from '/shared/components.js';
import { TabulatorFull as Tabulator } from '../vendor/tabulator/tabulator_esm.min.js';

const base = '/api/inventory/v1';
const root = document.getElementById('inventory-page');
const menu = root.querySelector('#inventory-tables');
const grid = root.querySelector('#inventory-grid');
const message = root.querySelector('#inventory-message');
const search = root.querySelector('#inventory-search');
const size = 100;
let tables = [], table = null, editor = null, rows = [];
let offset = 0, total = 0, searchTimer, saveTimer, generation = 0;
let selectedRowId = null;
let saving = Promise.resolve();
const originals = new Map();

function notice(value, error = false) { showMessage(message, value, error); }
function changedRows() {
  if (!editor || !table) return [];
  return editor.getData().flatMap(row => {
    const original = originals.get(row.id);
    if (!original) return [];
    const data = { ...original.data };
    for (const field of table.visible_columns) {
      if (row[field] !== original.data[field]) data[field] = row[field];
    }
    return JSON.stringify(data) === JSON.stringify(original.data) ? [] : [{ id: row.id, revision: original.revision, data }];
  });
}
function saveChanges() {
  clearTimeout(saveTimer);
  saving = saving.catch(() => {}).then(async () => {
    const changes = changedRows();
    if (!changes.length) return;
    try {
      for (const change of changes) {
        const previous = originals.get(change.id).data;
        for (const field of table.visible_columns) {
          const value = change.data[field];
          if (value !== previous[field] && typeof value === 'string' && value.length > table.max_cell_length) {
            throw new Error(`${field} exceeds ${table.max_cell_length} characters; shorten it before leaving this table`);
          }
        }
      }
      const result = await apiRequest(base, `/tables/${table.id}/rows`, {
        method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ rows: changes }),
      });
      for (const row of result.rows) originals.set(row.id, { revision: row.revision, data: row.data });
      notice(`Saved ${result.rows.length} row${result.rows.length === 1 ? '' : 's'}.`);
    } catch (error) { notice(`Changes could not be saved: ${error.message}`, true); throw error; }
  });
  return saving;
}
function scheduleSave() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => { saveChanges().catch(() => {}); }, 50);
}
function renderMenu() {
  menu.replaceChildren();
  for (const item of tables) {
    const button = document.createElement('button');
    button.type = 'button'; button.textContent = item.label;
    button.classList.toggle('active', table?.id === item.id);
    button.addEventListener('click', () => { selectTable(item).catch(() => {}); });
    menu.append(button);
  }
}
function renderGrid() {
  editor?.destroy(); editor = null; grid.replaceChildren();
  selectedRowId = null;
  root.querySelector('#inventory-delete').disabled = true;
  if (table && rows.length) {
    editor = new Tabulator(grid, {
      data: rows.map(row => ({ ...row.data, id: row.id })),
      index: 'id',
      columns: table.visible_columns.map(field => ({
        title: field, field, editor: 'input', headerSort: false, minWidth: 145,
        editorParams: { elementAttributes: { maxlength: String(table.max_cell_length) } },
        validator: `maxLength:${table.max_cell_length}`,
      })),
      height: '65vh', layout: 'fitDataStretch',
      rowHeader: { frozen: true, width: 58, headerSort: false, formatter: cell => offset + cell.getRow().getPosition() },
      selectableRange: 1, selectableRangeRows: true, selectableRangeColumns: true,
      clipboard: true, clipboardCopyRowRange: 'range', clipboardPasteParser: 'range', clipboardPasteAction: 'range',
      clipboardCopyConfig: { rowHeaders: false, columnHeaders: false }, clipboardCopyStyled: false,
      editTriggerEvent: 'dblclick',
    });
    editor.on('cellEdited', scheduleSave);
    editor.on('clipboardPasted', scheduleSave);
    editor.on('rangeEdited', scheduleSave);
    editor.on('rowClick', (_event, row) => {
      grid.querySelector('.inventory-delete-target')?.classList.remove('inventory-delete-target');
      selectedRowId = row.getData().id;
      row.getElement().classList.add('inventory-delete-target');
      root.querySelector('#inventory-delete').disabled = false;
    });
  } else grid.textContent = table ? 'No rows match this table and search.' : 'Select a table.';
  root.querySelector('#inventory-count').textContent = `${total} rows`;
  root.querySelector('#inventory-page-label').textContent = total ? `${offset + 1}–${Math.min(offset + rows.length, total)} of ${total}` : '0 rows';
  root.querySelector('#inventory-prev').disabled = offset === 0;
  root.querySelector('#inventory-next').disabled = offset + size >= total;
}
async function loadRows() {
  if (!table) return;
  await saveChanges();
  const selected = table.id, request = ++generation;
  try {
    const result = await apiRequest(base, `/tables/${selected}/rows?${new URLSearchParams({ q: search.value, limit: size, offset })}`);
    if (request !== generation || table.id !== selected) return;
    rows = result.rows; total = result.total; originals.clear();
    for (const row of rows) originals.set(row.id, { revision: row.revision, data: row.data });
    renderGrid(); notice('');
  } catch (error) { notice(error.message, true); }
}
async function selectTable(item) {
  await saveChanges();
  table = item; offset = 0; search.value = '';
  root.querySelector('#inventory-title').textContent = item.label;
  renderMenu(); await loadRows();
}
search.addEventListener('input', () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(async () => { try { await saveChanges(); offset = 0; await loadRows(); } catch {} }, 250);
});
root.querySelector('#inventory-prev').addEventListener('click', async () => {
  try { await saveChanges(); offset = Math.max(0, offset - size); await loadRows(); } catch {}
});
root.querySelector('#inventory-next').addEventListener('click', async () => {
  try { await saveChanges(); offset += size; await loadRows(); } catch {}
});
root.querySelector('#inventory-add').addEventListener('click', async () => {
  if (!table) return;
  try {
    await saveChanges();
    const created = await apiRequest(base, `/tables/${table.id}/rows`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ data: Object.fromEntries(table.fields.map(field => [field, ''])) }),
    });
    offset = Math.floor(total / size) * size;
    await loadRows(); notice(`Added row ${created.id}.`);
  } catch (error) { notice(error.message, true); }
});
root.querySelector('#inventory-delete').addEventListener('click', async () => {
  if (!table || selectedRowId == null) return;
  const rowId = selectedRowId;
  const position = offset + (editor?.getRow(rowId)?.getPosition() || 0);
  if (!confirm(`Delete row ${position}? This cannot be undone.`)) return;
  const button = root.querySelector('#inventory-delete');
  button.disabled = true;
  try {
    await saveChanges();
    const revision = originals.get(rowId)?.revision;
    if (!revision) throw new Error('Selected row is no longer available');
    await apiRequest(base, `/tables/${table.id}/rows/${rowId}`, {
      method: 'DELETE', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ revision }),
    });
    if (total - 1 <= offset && offset > 0) offset -= size;
    await loadRows(); notice(`Deleted row ${position}.`);
  } catch (error) { notice(error.message, true); button.disabled = false; }
});
root.querySelector('#inventory-export').addEventListener('click', async () => {
  if (!table) return;
  try {
    await saveChanges();
    location.href = `${base}/tables/${table.id}/export?${new URLSearchParams({ format: 'csv', q: search.value })}`;
  } catch {}
});
export async function activate() {
  if (tables.length) return;
  try { tables = await apiRequest(base, '/tables'); renderMenu(); await selectTable(tables[0]); }
  catch (error) { notice(error.message, true); }
}
