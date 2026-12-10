const state = { records: [], selected: -1, reference: -1, tab: 'editor', expanded: new Map() };
const $ = (id) => document.getElementById(id);
const baseWidth = 8.4;
let lastAlignment = null;
let resizeTimer;

function columnsFor(container) {
  return Math.max(8, Math.floor((container.clientWidth - 208) / baseWidth));
}

function featureColor(feature) {
  return /^#[0-9a-fA-F]{6}$/.test(feature.color || '') ? feature.color : '#65b69a';
}

function appendBases(container, sequence, positions, features, other = null) {
  const bases = element('span', 'bases');
  [...sequence].forEach((base, index) => {
    const cell = element('span', 'base', base);
    const overlapping = features.filter(feature => positions[index] >= feature.start && positions[index] <= feature.end);
    if (overlapping.length) {
      cell.classList.add('annotated');
      cell.style.backgroundColor = featureColor(overlapping[0]) + '55';
      cell.title = overlapping.map(feature => `${feature.label} (${feature.start}–${feature.end})`).join('\n');
    }
    if (other && base !== '-' && other[index] !== '-' && base !== other[index]) cell.classList.add('difference');
    if (base === '-') cell.classList.add('gap');
    bases.append(cell);
  });
  container.append(bases);
}

function trackLine(label, left, right, content) {
  const line = element('div', 'sequence-line');
  line.append(element('span', 'position', left), element('span', 'track-name', label), content, element('span', 'position', right));
  return line;
}

function renderSequence() {
  const record = state.records[state.selected];
  const area = $('sequence-view'); area.replaceChildren();
  if (!record || area.clientWidth === 0) return;
  const columns = columnsFor(area);
  for (let offset = 0; offset < record.sequence.length; offset += columns) {
    const part = record.sequence.slice(offset, offset + columns);
    const positions = [...part].map((_, index) => offset + index + 1);
    const cells = element('span', 'track-cells');
    appendBases(cells, part, positions, record.features);
    area.append(trackLine('', String(offset + 1), String(offset + part.length), cells));
  }
}

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function message(text, isError = false) {
  const box = $('message');
  box.textContent = text;
  box.classList.toggle('error', isError);
  box.hidden = !text;
}

async function api(path, options) {
  const base = (window.BMRA_SANGER_API_BASE_URL || '/api/sanger/v1').replace(/\/$/, '');
  const response = await fetch(`${base}${path}`, options);
  let body;
  try { body = await response.json(); } catch { body = null; }
  if (!response.ok) {
    const detail = body?.error?.message || body?.detail;
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${response.status})`);
  }
  return body;
}

function showPage(page) {
  document.querySelectorAll('.page').forEach(node => node.classList.toggle('active', node.id === `${page}-page`));
  document.querySelectorAll('.nav-item').forEach(node => node.classList.toggle('active', node.dataset.page === page));
  $('breadcrumb').textContent = page === 'home' ? 'Overview' : 'Modules / Sanger editor';
  location.hash = page;
  if (page === 'sanger') requestAnimationFrame(() => { renderSequence(); if (lastAlignment) renderAlignment(lastAlignment); });
}

function showTab(tab) {
  state.tab = tab;
  document.querySelectorAll('.tab').forEach(node => node.classList.toggle('active', node.dataset.tab === tab));
  document.querySelectorAll('.tab-page').forEach(node => node.classList.toggle('active', node.id === `${tab}-tab`));
  if (tab === 'align') renderAlignControls();
  if (tab === 'editor') renderSequence();
  if (tab === 'align' && lastAlignment) renderAlignment(lastAlignment);
}

function renderRecords() {
  const list = $('record-list');
  list.replaceChildren();
  $('record-count').textContent = state.records.length;
  if (!state.records.length) {
    list.append(element('p', 'empty', 'Import a sequence file to begin.'));
    return;
  }
  const projects = new Map();
  state.records.forEach((record, index) => {
    const project = record.project || 'Unassigned';
    const folder = record.entry_id || 'Unsaved';
    if (!projects.has(project)) projects.set(project, new Map());
    const folders = projects.get(project);
    if (!folders.has(folder)) folders.set(folder, []);
    folders.get(folder).push({ record, index });
  });

  function folderNode(name, key, count) {
    const details = element('details', 'tree-folder');
    details.open = state.expanded.get(key) ?? true;
    details.addEventListener('toggle', () => state.expanded.set(key, details.open));
    const summary = element('summary', 'tree-folder-label');
    summary.append(element('span', 'tree-folder-name', name), element('span', 'tree-count', String(count)));
    const children = element('div', 'tree-children');
    details.append(summary, children);
    return { details, children };
  }

  for (const [project, folders] of [...projects].sort(([left], [right]) => left.localeCompare(right))) {
    const total = [...folders.values()].reduce((count, records) => count + records.length, 0);
    const projectNode = folderNode(project, `project:${project}`, total);
    projectNode.details.classList.add('project-folder');
    for (const [folder, records] of [...folders].sort(([left], [right]) => left.localeCompare(right))) {
      const entryNode = folderNode(folder, `entry:${project}\0${folder}`, records.length);
      entryNode.details.classList.add('entry-folder');
      for (const { record, index } of records.sort((left, right) => (left.record.record_index ?? 0) - (right.record.record_index ?? 0))) {
        const button = element('button', `record-item tree-file${index === state.selected ? ' active' : ''}`);
        button.type = 'button';
        button.title = `${project}/${folder}/${record.name}`;
        button.setAttribute('aria-label', `Open ${record.name} in ${project}/${folder}`);
        const info = element('span', 'file-info');
        info.append(element('strong', '', record.name), element('small', '', `${record.source_format.toUpperCase()} · ${record.sequence.length.toLocaleString()} bp`));
        button.append(element('span', 'tree-file-icon', '▤'), info);
        if (index === state.reference) button.append(element('span', 'record-ref', 'REF'));
        button.addEventListener('click', () => { state.selected = index; renderRecords(); renderEditor(); });
        entryNode.children.append(button);
      }
      projectNode.children.append(entryNode.details);
    }
    list.append(projectNode.details);
  }
}

function renderEditor() {
  const record = state.records[state.selected];
  $('editor-empty').hidden = !!record;
  $('editor-content').hidden = !record;
  if (!record) return;
  $('record-name').textContent = record.name;
  $('record-meta').textContent = `${record.sequence.length.toLocaleString()} bases · ${record.source_format.toUpperCase()}`;
  $('reference-badge').hidden = state.selected !== state.reference;
  $('sequence-text').value = record.sequence;
  renderSequence();
  $('feature-count').textContent = record.features.length;
  const list = $('feature-list');
  list.replaceChildren();
  if (!record.features.length) list.append(element('p', 'empty', 'No annotations in this record.'));
  [...record.features].sort((a, b) => a.start - b.start).forEach(feature => {
    const row = element('div', 'feature-row');
    const dot = element('span', 'feature-color');
    if (/^#[0-9a-fA-F]{6}$/.test(feature.color || '')) dot.style.backgroundColor = feature.color;
    row.append(dot, element('span', 'feature-name', feature.label), element('span', 'feature-position', feature.start === feature.end ? `${feature.start}` : `${feature.start}–${feature.end}`));
    list.append(row);
  });
  $('feature-form').elements.start.max = record.sequence.length;
  $('feature-form').elements.end.max = record.sequence.length;
}

function renderAlignControls() {
  const existing = [...document.querySelectorAll('#query-options input:checked')].map(input => Number(input.value));
  const select = $('reference-select');
  const previous = select.value;
  select.replaceChildren();
  state.records.forEach((record, index) => {
    const option = element('option', '', `${record.name} (${record.source_format})`);
    option.value = index;
    select.append(option);
  });
  if (state.reference >= 0) select.value = state.reference;
  else if (previous) select.value = previous;
  const options = $('query-options');
  options.replaceChildren();
  state.records.forEach((record, index) => {
    if (index === state.reference) return;
    const label = element('label');
    const input = element('input');
    input.type = 'checkbox'; input.value = index;
    input.checked = existing.includes(index);
    label.append(input, document.createTextNode(` ${record.name}`));
    options.append(label);
  });
  if (!options.children.length) options.append(element('span', 'empty', 'Import another record first.'));
}

async function importFiles(event) {
  event.preventDefault();
  const file = $('file-input').files[0];
  if (!file) return;
  const data = new FormData();
  data.append('file', file);
  data.append('project', $('import-project').value.trim());
  data.append('name', $('import-name').value.trim());
  let loaded = 0;
  try {
    const records = await api('/records/import', { method: 'POST', body: data });
    for (const record of records) {
      const index = state.records.push(record) - 1;
      if (state.reference < 0 || (record.source_format === 'ape' && state.records[state.reference].source_format !== 'ape')) state.reference = index;
      state.expanded.set(`project:${record.project}`, true);
      state.expanded.set(`entry:${record.project}\0${record.entry_id}`, true);
      state.selected = index;
      loaded++;
    }
    $('file-input').value = '';
    $('import-name').value = '';
  } catch (error) { return message(`${file.name}: ${error.message}`, true); }
  renderRecords(); renderEditor(); renderAlignControls();
  if (loaded) message(`Imported and saved ${loaded} sequence record${loaded === 1 ? '' : 's'}.`);
}

async function addFeature(event) {
  event.preventDefault();
  const record = state.records[state.selected];
  if (!record) return;
  const form = event.currentTarget;
  const feature = { label: form.elements.label.value.trim(), start: Number(form.elements.start.value), end: Number(form.elements.end.value), type: 'misc_feature' };
  try {
    const updated = await api('/records/features', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ record, feature }) });
    state.records[state.selected] = await api('/records', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(updated) });
    form.reset(); renderEditor(); message('Annotation saved.');
  } catch (error) { message(error.message, true); }
}

async function saveSequence() {
  const record = state.records[state.selected];
  if (!record) return;
  const sequence = $('sequence-text').value.replace(/\s/g, '').toUpperCase();
  if (!/^[ACGTRYSWKMBDHVN]+$/.test(sequence)) return message('Use DNA IUPAC letters only.', true);
  if (sequence.length !== record.sequence.length) return message('For now, edits must keep the same length so annotations stay at the correct positions.', true);
  try {
    const updated = { ...record, sequence };
    state.records[state.selected] = await api('/records', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(updated) });
    lastAlignment = null; $('alignment-results').replaceChildren(element('div', 'empty-state', 'Sequence changed. Run alignment again.'));
    renderRecords(); renderEditor(); message('Sequence substitutions saved.');
  } catch (error) { message(error.message, true); }
}

function renderAlignment(result) {
  lastAlignment = result;
  const area = $('alignment-results'); area.replaceChildren();
  result.rows.forEach(row => {
    const card = element('article', 'result-card');
    const head = element('div', 'result-head');
    head.append(element('strong', '', row.name), element('span', '', row.orientation === 'reverse_complement' ? 'Reverse complement' : 'Forward'));
    card.append(head, element('div', 'result-stats', `Reference ${row.reference_start}–${row.reference_end} · ${row.matches} matches · ${row.mismatches} mismatches · ${row.insertions} insertions · ${row.deletions} deletions`));
    const lines = element('div', 'aligned-lines');
    card.append(lines);
    area.append(card);
    const columns = columnsFor(lines);
    const referencePositions = [], queryPositions = [];
    let referencePosition = 0, queryPosition = 0;
    for (let index = 0; index < row.aligned_reference.length; index++) {
      referencePositions.push(row.aligned_reference[index] === '-' ? 0 : ++referencePosition);
      queryPositions.push(row.aligned_query[index] === '-' ? 0 : ++queryPosition);
    }
    for (let offset = 0; offset < row.aligned_reference.length; offset += columns) {
      const ref = row.aligned_reference.slice(offset, offset + columns);
      const read = row.aligned_query.slice(offset, offset + columns);
      const refPos = referencePositions.slice(offset, offset + columns);
      const readPos = queryPositions.slice(offset, offset + columns);
      const block = element('div', 'alignment-block');
      const visibleFeatures = result.reference.features.filter(feature => refPos.some(position => position >= feature.start && position <= feature.end));
      visibleFeatures.forEach(feature => {
        const indices = refPos.flatMap((position, index) => position >= feature.start && position <= feature.end ? [index] : []);
        const start = indices[0], end = indices[indices.length - 1];
        const width = end - start + 1;
        const label = element('span', 'feature-band');
        const labelWidth = Math.min(ref.length, Math.max(width, feature.label.length + 2));
        label.style.marginLeft = `${Math.min(start, ref.length - labelWidth)}ch`;
        label.style.width = `${labelWidth}ch`;
        label.style.backgroundColor = featureColor(feature) + '55';
        label.textContent = feature.label;
        label.title = `${feature.label} · ${feature.start}–${feature.end}`;
        const band = element('span', 'track-cells'); band.append(label);
        block.append(trackLine('Feature', '', '', band));
        const arrow = element('span', 'feature-arrow', feature.strand === -1 ? '←' : '→');
        arrow.style.marginLeft = `${start}ch`; arrow.style.width = `${width}ch`;
        arrow.style.borderColor = featureColor(feature);
        arrow.style.color = featureColor(feature);
        arrow.style.textAlign = feature.strand === -1 ? 'left' : 'right';
        const direction = element('span', 'track-cells'); direction.append(arrow);
        block.append(trackLine('Direction', '', '', direction));
      });
      const refCells = element('span', 'track-cells');
      appendBases(refCells, ref, refPos, result.reference.features);
      const readCells = element('span', 'track-cells');
      appendBases(readCells, read, readPos, [] , ref);
      const matching = element('span', 'track-cells match-cells');
      [...ref].forEach((base, index) => {
        const mismatch = base !== '-' && read[index] !== '-' && base !== read[index];
        const symbol = base === '-' || read[index] === '-' ? ' ' : mismatch ? '×' : '│';
        matching.append(element('span', mismatch ? 'match-cell mismatch-mark' : 'match-cell', symbol));
      });
      const bounds = positions => { const used = positions.filter(Boolean); return used.length ? [String(used[0]), String(used[used.length - 1])] : ['', '']; };
      const [refFirst, refLast] = bounds(refPos), [readFirst, readLast] = bounds(readPos);
      block.append(trackLine('REF', refFirst, refLast, refCells));
      block.append(trackLine('', '', '', matching));
      block.append(trackLine('READ', readFirst, readLast, readCells));
      lines.append(block);
    }
  });
}

async function runAlignment() {
  const referenceIndex = Number($('reference-select').value);
  const selected = [...document.querySelectorAll('#query-options input:checked')].map(input => Number(input.value));
  if (!state.records[referenceIndex] || selected.length < 1 || selected.length > 3) return message('Choose a reference and one to three comparison reads.', true);
  state.reference = referenceIndex; renderRecords(); renderEditor();
  try {
    const result = await api('/align', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ reference: state.records[referenceIndex], queries: selected.map(index => state.records[index]) }) });
    renderAlignment(result); message('Alignment complete. Reference features are shown above each pair.');
  } catch (error) { message(error.message, true); }
}

document.querySelectorAll('.nav-item').forEach(button => button.addEventListener('click', () => showPage(button.dataset.page)));
document.querySelectorAll('.tab').forEach(button => button.addEventListener('click', () => showTab(button.dataset.tab)));
$('open-sanger').addEventListener('click', () => showPage('sanger'));
$('file-input').addEventListener('change', event => { if (!$('import-name').value) $('import-name').value = event.target.files[0]?.name.replace(/\.[^.]+$/, '').replace(/[^A-Za-z0-9._-]/g, '_') || ''; });
$('import-form').addEventListener('submit', importFiles);
$('feature-form').addEventListener('submit', addFeature);
$('save-sequence').addEventListener('click', saveSequence);
$('reference-select').addEventListener('change', event => { state.reference = Number(event.target.value); renderRecords(); renderEditor(); renderAlignControls(); });
$('run-align').addEventListener('click', runAlignment);
if (location.hash === '#sanger') showPage('sanger');
api('/records').then(records => { state.records = records; if (records.length) { state.selected = 0; state.reference = records.findIndex(record => record.source_format === 'ape'); if (state.reference < 0) state.reference = 0; } renderRecords(); renderEditor(); renderAlignControls(); }).catch(error => message(error.message, true));
window.addEventListener('resize', () => { clearTimeout(resizeTimer); resizeTimer = setTimeout(() => { if (state.tab === 'editor') renderSequence(); if (lastAlignment && state.tab === 'align') renderAlignment(lastAlignment); }, 100); });
