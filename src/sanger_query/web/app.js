const state = { records: [], selected: -1, reference: -1, tab: 'editor' };
const $ = (id) => document.getElementById(id);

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
  const response = await fetch(path, options);
  let body;
  try { body = await response.json(); } catch { body = null; }
  if (!response.ok) {
    const detail = body?.detail;
    throw new Error(typeof detail === 'string' ? detail : `Request failed (${response.status})`);
  }
  return body;
}

function showPage(page) {
  document.querySelectorAll('.page').forEach(node => node.classList.toggle('active', node.id === `${page}-page`));
  document.querySelectorAll('.nav-item').forEach(node => node.classList.toggle('active', node.dataset.page === page));
  $('breadcrumb').textContent = page === 'home' ? 'Overview' : 'Modules / Sanger editor';
  location.hash = page;
}

function showTab(tab) {
  state.tab = tab;
  document.querySelectorAll('.tab').forEach(node => node.classList.toggle('active', node.dataset.tab === tab));
  document.querySelectorAll('.tab-page').forEach(node => node.classList.toggle('active', node.id === `${tab}-tab`));
  if (tab === 'align') renderAlignControls();
}

function renderRecords() {
  const list = $('record-list');
  list.replaceChildren();
  $('record-count').textContent = state.records.length;
  if (!state.records.length) {
    list.append(element('p', 'empty', 'Import an ApE reference and one or more reads to begin.'));
    return;
  }
  state.records.forEach((record, index) => {
    const button = element('button', `record-item${index === state.selected ? ' active' : ''}`);
    const info = element('span');
    info.append(element('strong', '', record.name), element('small', `${record.sequence.length.toLocaleString()} bp · ${record.source_format.toUpperCase()}`));
    button.append(info);
    if (index === state.reference) button.append(element('span', 'record-ref', 'REF'));
    button.addEventListener('click', () => { state.selected = index; renderRecords(); renderEditor(); });
    list.append(button);
  });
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

async function importFiles(files) {
  if (!files.length) return;
  let loaded = 0;
  for (const file of files) {
    const data = new FormData(); data.append('file', file);
    try {
      const records = await api('/api/records/import', { method: 'POST', body: data });
      for (const record of records) {
        const index = state.records.push(record) - 1;
        if (state.reference < 0 || (record.source_format === 'ape' && state.records[state.reference].source_format !== 'ape')) state.reference = index;
        if (state.selected < 0) state.selected = index;
        loaded++;
      }
    } catch (error) { message(`${file.name}: ${error.message}`, true); }
  }
  renderRecords(); renderEditor(); renderAlignControls();
  if (loaded) message(`Imported ${loaded} sequence record${loaded === 1 ? '' : 's'} into this browser session.`);
}

async function addFeature(event) {
  event.preventDefault();
  const record = state.records[state.selected];
  if (!record) return;
  const form = event.currentTarget;
  const feature = { label: form.elements.label.value.trim(), start: Number(form.elements.start.value), end: Number(form.elements.end.value), type: 'misc_feature' };
  try {
    state.records[state.selected] = await api('/api/records/features', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ record, feature }) });
    form.reset(); renderEditor(); message('Annotation added to this browser session.');
  } catch (error) { message(error.message, true); }
}

function saveSequence() {
  const record = state.records[state.selected];
  if (!record) return;
  const sequence = $('sequence-text').value.replace(/\s/g, '').toUpperCase();
  if (!/^[ACGTRYSWKMBDHVN]+$/.test(sequence)) return message('Use DNA IUPAC letters only.', true);
  if (sequence.length !== record.sequence.length) return message('For now, edits must keep the same length so annotations stay at the correct positions.', true);
  record.sequence = sequence;
  renderRecords(); renderEditor(); message('Sequence substitutions saved in this browser session.');
}

function appendAlignedLine(container, label, sequence, other) {
  const line = element('div', 'aligned-line');
  line.append(element('span', 'line-label', label));
  [...sequence].forEach((base, index) => {
    const span = element('span', '', base);
    if (base === '-') span.className = label === 'REF' ? 'insertion' : 'deletion';
    else if (label === 'READ' && other[index] !== '-' && base !== other[index]) span.className = 'difference';
    line.append(span);
  });
  container.append(line);
}

function renderAlignment(result) {
  const area = $('alignment-results'); area.replaceChildren();
  result.rows.forEach(row => {
    const card = element('article', 'result-card');
    const head = element('div', 'result-head');
    head.append(element('strong', '', row.name), element('span', '', row.orientation === 'reverse_complement' ? 'Reverse complement' : 'Forward'));
    card.append(head, element('div', 'result-stats', `Reference ${row.reference_start}–${row.reference_end} · ${row.matches} matches · ${row.mismatches} mismatches · ${row.insertions} insertions · ${row.deletions} deletions`));
    const lines = element('div', 'aligned-lines');
    appendAlignedLine(lines, 'REF', row.aligned_reference, row.aligned_query);
    appendAlignedLine(lines, 'READ', row.aligned_query, row.aligned_reference);
    card.append(lines);
    const features = result.reference.features.filter(feature => feature.end >= row.reference_start && feature.start <= row.reference_end);
    if (features.length) {
      const chips = element('div', 'annotation-chips');
      features.forEach(feature => chips.append(element('span', 'annotation-chip', `${feature.label} · ${feature.start}${feature.start === feature.end ? '' : `–${feature.end}`}`)));
      card.append(chips);
    }
    area.append(card);
  });
}

async function runAlignment() {
  const referenceIndex = Number($('reference-select').value);
  const selected = [...document.querySelectorAll('#query-options input:checked')].map(input => Number(input.value));
  if (!state.records[referenceIndex] || selected.length < 1 || selected.length > 3) return message('Choose a reference and one to three comparison reads.', true);
  state.reference = referenceIndex; renderRecords(); renderEditor();
  try {
    const result = await api('/api/align', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ reference: state.records[referenceIndex], queries: selected.map(index => state.records[index]) }) });
    renderAlignment(result); message('Alignment complete. Reference annotations are shown below each covered region.');
  } catch (error) { message(error.message, true); }
}

document.querySelectorAll('.nav-item').forEach(button => button.addEventListener('click', () => showPage(button.dataset.page)));
document.querySelectorAll('.tab').forEach(button => button.addEventListener('click', () => showTab(button.dataset.tab)));
$('open-sanger').addEventListener('click', () => showPage('sanger'));
$('file-input').addEventListener('change', event => { importFiles([...event.target.files]); event.target.value = ''; });
$('feature-form').addEventListener('submit', addFeature);
$('save-sequence').addEventListener('click', saveSequence);
$('reference-select').addEventListener('change', event => { state.reference = Number(event.target.value); renderRecords(); renderEditor(); renderAlignControls(); });
$('run-align').addEventListener('click', runAlignment);
if (location.hash === '#sanger') showPage('sanger');
