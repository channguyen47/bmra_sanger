const state = { records: [], selected: -1, reference: -1, tab: 'editor', expanded: new Map() };
const $ = (id) => document.getElementById(id);
const baseWidth = 8.4;
let lastAlignment = null;
let lastAlignmentRecord = null;
let lastAlignmentShowTrace = false;
let traceObserver = null;
const traceCache = new Map();
let traceStart = 0;
let editorTraceCount = 50;
let resizeTimer;

const traceColors = { A: '#2d9b60', C: '#357bd8', G: '#2d3339', T: '#d7504f' };

function traceBaseIndex(record, sequenceIndex) {
  const link = record.trace;
  const offsetIndex = link.offset + sequenceIndex;
  return link.orientation === 'reverse_complement' ? link.base_count - 1 - offsetIndex : offsetIndex;
}

async function traceWindow(record, indices) {
  const usable = indices.filter(index => Number.isInteger(index) && index >= 0);
  if (!usable.length) return null;
  const start = Math.min(...usable) + 1, end = Math.max(...usable) + 1;
  const key = `${record.project}/${record.entry_id}/${record.record_index}/${start}/${end}`;
  if (!traceCache.has(key)) {
    const path = `/records/${encodeURIComponent(record.project)}/${encodeURIComponent(record.entry_id)}/${record.record_index}/trace?start_base=${start}&end_base=${end}`;
    traceCache.set(key, api(path).catch(error => { traceCache.delete(key); throw error; }));
    if (traceCache.size > 32) traceCache.delete(traceCache.keys().next().value);
  }
  return traceCache.get(key);
}

function drawTrace(canvas, trace, indices, reversed, displayWidth) {
  const width = Math.max(1, Math.round(displayWidth || indices.length * baseWidth));
  const cellWidth = width / indices.length;
  const height = Number(canvas.dataset.displayHeight) || (canvas.id === 'editor-trace-canvas' ? 156 : 128);
  const ratio = Math.min(4, Math.max(2, globalThis.devicePixelRatio || 1));
  canvas.width = Math.round(width * ratio); canvas.height = Math.round(height * ratio);
  canvas.style.width = `${width}px`; canvas.style.height = `${height}px`;
  const context = canvas.getContext('2d'); context.setTransform(canvas.width / width, 0, 0, canvas.height / height, 0, 0);
  context.fillStyle = '#fff'; context.fillRect(0, 0, width, height);
  const peaks = trace.peaks, channels = trace.channels;
  let signalMax = 1;
  for (const samples of Object.values(channels)) for (const value of samples) signalMax = Math.max(signalMax, value);
  const plotHeight = height - 34;
  const mapped = reversed ? { A: 'T', T: 'A', C: 'G', G: 'C' } : { A: 'A', C: 'C', G: 'G', T: 'T' };
  indices.forEach((traceIndex, column) => {
    const x = column * cellWidth;
    if (!Number.isInteger(traceIndex)) {
      context.strokeStyle = '#cbd8d8'; context.beginPath(); context.moveTo(x + cellWidth / 2, 8); context.lineTo(x + cellWidth / 2, plotHeight); context.stroke();
      return;
    }
    const at = traceIndex + 1 - trace.base_start;
    const peak = peaks[at];
    const left = at === 0 ? trace.sample_start : Math.floor((peaks[at - 1] + peak) / 2);
    const right = at === peaks.length - 1 ? trace.sample_end : Math.floor((peak + peaks[at + 1]) / 2);
    context.strokeStyle = '#e5eaea'; context.beginPath(); context.moveTo(x + cellWidth / 2, 2); context.lineTo(x + cellWidth / 2, plotHeight); context.stroke();
    for (const base of 'ACGT') {
      const samples = channels[mapped[base]];
      context.strokeStyle = traceColors[base]; context.lineWidth = 1;
      context.beginPath();
      const steps = Math.max(2, Math.ceil(cellWidth * ratio * 2));
      for (let step = 0; step <= steps; step++) {
        const fraction = step / steps;
        const sample = reversed ? right - 1 - fraction * (right - left - 1) : left + fraction * (right - left - 1);
        const sampleAt = Math.floor(sample);
        const first = samples[sampleAt - trace.sample_start] || 0;
        const second = samples[Math.min(right - 1, sampleAt + 1) - trace.sample_start] || first;
        const value = first + (second - first) * (sample - sampleAt);
        const y = plotHeight - (value / signalMax) * (plotHeight - 4);
        if (step === 0) context.moveTo(x, y); else context.lineTo(x + fraction * cellWidth, y);
      }
      context.stroke();
    }
    const called = reversed ? ({ A: 'T', T: 'A', C: 'G', G: 'C' }[trace.bases[at]] || trace.bases[at]) : trace.bases[at];
    context.fillStyle = traceColors[called] || '#59636b'; context.font = 'bold 11px ui-monospace, monospace'; context.textAlign = 'center';
    context.fillText(called, x + cellWidth / 2, height - 17);
    context.fillStyle = '#72838b'; context.font = '7px ui-monospace, monospace'; context.fillText(String(trace.qualities[at]), x + cellWidth / 2, height - 4);
  });
}

async function fillTrace(canvas, record, indices, reversed, displayWidth) {
  const requestId = (canvas.traceRequestId || 0) + 1;
  canvas.traceRequestId = requestId;
  try {
    const trace = await traceWindow(record, indices);
    if (canvas.isConnected && canvas.traceRequestId === requestId && trace) drawTrace(canvas, trace, indices, reversed, displayWidth);
  } catch (error) {
    if (canvas.isConnected && canvas.traceRequestId === requestId) {
      canvas.hidden = true;
      if (canvas.id === 'editor-trace-canvas') $('trace-status').textContent = error.message;
      else canvas.parentElement.append(element('span', 'trace-status', error.message));
    }
  }
}

function columnsFor(container) {
  return Math.max(8, Math.floor((container.clientWidth - 208) / baseWidth));
}

function featureColor(feature) {
  return /^#[0-9a-fA-F]{6}$/.test(feature.color || '') ? feature.color : '#5b92cd';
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
  if (window.matchMedia('(max-width: 850px)').matches) {
    document.querySelector('.shell').classList.remove('mobile-menu-open');
    updateMenuControls();
  }
  document.querySelectorAll('.page').forEach(node => node.classList.toggle('active', node.id === `${page}-page`));
  document.querySelectorAll('.nav-item').forEach(node => node.classList.toggle('active', node.dataset.page === page));
  $('breadcrumb').textContent = page === 'home' ? 'Overview' : 'Modules / Sanger editor';
  location.hash = page;
  if (page === 'sanger') requestAnimationFrame(() => { renderSequence(); renderEditorTrace(); if (lastAlignment) renderAlignment(lastAlignment); });
}

function refreshLayout() {
  requestAnimationFrame(() => {
    if (state.tab === 'editor') { renderSequence(); renderEditorTrace(); }
    if (state.tab === 'align' && lastAlignment) renderAlignment(lastAlignment);
  });
}

function scheduleLayoutRefresh() {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(refreshLayout, 100);
}

function updateMenuControls() {
  const shell = document.querySelector('.shell');
  const mobile = window.matchMedia('(max-width: 850px)').matches;
  if (mobile) shell.classList.remove('menu-collapsed');
  const expanded = mobile ? shell.classList.contains('mobile-menu-open') : !shell.classList.contains('menu-collapsed');
  const railButton = $('toggle-menu');
  railButton.textContent = mobile ? '×' : expanded ? '‹' : '›';
  railButton.setAttribute('aria-expanded', String(expanded));
  railButton.setAttribute('aria-label', mobile ? 'Close menu' : expanded ? 'Collapse menu' : 'Expand menu');
  railButton.title = railButton.getAttribute('aria-label');
  const mobileButton = $('mobile-menu-toggle');
  mobileButton.setAttribute('aria-expanded', String(mobile && expanded));
  mobileButton.setAttribute('aria-label', mobile && expanded ? 'Close menu' : 'Open menu');
  mobileButton.title = mobileButton.getAttribute('aria-label');
}

function toggleMenu() {
  const shell = document.querySelector('.shell');
  shell.classList.toggle(window.matchMedia('(max-width: 850px)').matches ? 'mobile-menu-open' : 'menu-collapsed');
  updateMenuControls();
  scheduleLayoutRefresh();
}

function toggleTree() {
  const grid = document.querySelector('.workspace-grid');
  const collapsed = grid.classList.toggle('tree-collapsed');
  const button = $('toggle-tree');
  button.textContent = collapsed ? '›' : '‹';
  button.setAttribute('aria-expanded', String(!collapsed));
  button.setAttribute('aria-label', collapsed ? 'Expand project tree' : 'Collapse project tree');
  button.title = button.getAttribute('aria-label');
  scheduleLayoutRefresh();
}

function showTab(tab) {
  state.tab = tab;
  document.querySelectorAll('.tab').forEach(node => node.classList.toggle('active', node.dataset.tab === tab));
  document.querySelectorAll('.tab-page').forEach(node => node.classList.toggle('active', node.id === `${tab}-tab`));
  if (tab === 'align') renderAlignControls();
  if (tab === 'editor') { renderSequence(); renderEditorTrace(); }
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
        button.addEventListener('click', () => { state.selected = index; traceStart = 0; renderRecords(); renderEditor(); });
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
  renderEditorTrace();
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

function renderEditorTrace() {
  const record = state.records[state.selected];
  const panel = $('editor-trace');
  panel.hidden = !record?.trace;
  if (!record?.trace) return;
  const matched = record.trace.status === 'matched';
  $('trace-status').textContent = matched ? `${record.trace.filename} · ${record.trace.orientation === 'reverse_complement' ? 'reverse-complement' : 'forward'} match${record.trace.offset ? ` · trimmed at base ${record.trace.offset + 1}` : ''}` : record.trace.message;
  $('editor-trace-canvas').hidden = !matched;
  const controls = document.querySelector('.trace-controls'); controls.hidden = !matched;
  if (!matched) return;
  const width = $('editor-trace').querySelector('.trace-scroll').clientWidth;
  if (!width) return;
  const count = Math.min(120, record.sequence.length, Math.max(1, Math.floor(width / 14)));
  editorTraceCount = count;
  traceStart = Math.min(traceStart, record.sequence.length - count);
  const slider = $('trace-slider'); slider.max = String(record.sequence.length - count + 1); slider.value = String(traceStart + 1);
  $('trace-prev').disabled = traceStart === 0;
  $('trace-next').disabled = traceStart + count >= record.sequence.length;
  $('trace-position').textContent = `Bases ${traceStart + 1}–${traceStart + count}`;
  const indices = Array.from({ length: count }, (_, index) => traceBaseIndex(record, traceStart + index));
  fillTrace($('editor-trace-canvas'), record, indices, record.trace.orientation === 'reverse_complement', width);
}

function renderAlignControls() {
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
  const query = $('query-select');
  const priorQuery = query.value;
  const preserveTracePreference = !$('show-ab1').disabled;
  query.replaceChildren();
  state.records.forEach((record, index) => {
    if (index === state.reference) return;
    const option = element('option', '', `${record.name} (${record.source_format})`);
    option.value = index;
    query.append(option);
  });
  if ([...query.options].some(option => option.value === priorQuery)) query.value = priorQuery;
  else {
    const preferred = [...query.options].find(option => state.records[Number(option.value)].source_format !== 'ab1');
    if (preferred) query.value = preferred.value;
  }
  refreshTraceChoice(priorQuery === query.value && preserveTracePreference);
}

function refreshTraceChoice(preserve = false) {
  const query = $('query-select');
  const record = query.options.length ? state.records[Number(query.value)] : null;
  const available = record?.trace?.status === 'matched';
  const checkbox = $('show-ab1');
  checkbox.disabled = !available;
  checkbox.checked = !!available && (preserve ? checkbox.checked : true);
  $('trace-choice-note').textContent = available ? `${record.trace.filename} verified` : record?.trace?.message || 'No matching AB1 imported';
}

async function importFiles(event) {
  event.preventDefault();
  const file = $('file-input').files[0];
  if (!file) return;
  const data = new FormData();
  data.append('file', file);
  data.append('project', $('import-project').value.trim());
  data.append('name', $('import-name').value.trim());
  try {
    const records = await api('/records/import', { method: 'POST', body: data });
    const priorReference = state.records[state.reference];
    state.records = await api('/records');
    if (priorReference) state.reference = state.records.findIndex(item => item.project === priorReference.project && item.entry_id === priorReference.entry_id && item.record_index === priorReference.record_index);
    const imported = records[0];
    state.selected = state.records.findIndex(item => item.project === imported.project && item.entry_id === imported.entry_id && item.record_index === imported.record_index);
    if (state.reference < 0 || (imported.source_format === 'ape' && state.records[state.reference].source_format !== 'ape')) state.reference = state.selected;
    state.expanded.set(`project:${imported.project}`, true);
    state.expanded.set(`entry:${imported.project}\0${imported.entry_id}`, true);
    traceStart = 0;
    lastAlignment = null;
    lastAlignmentRecord = null;
    if (traceObserver) traceObserver.disconnect();
    $('alignment-results').replaceChildren(element('div', 'empty-state', 'Records changed. Choose a reference and read, then run alignment.'));
    $('file-input').value = '';
    $('import-name').value = '';
    renderRecords(); renderEditor(); renderAlignControls();
    const companions = state.records.filter(item => item.project === imported.project && item.entry_id === imported.entry_id && item.source_format !== 'ab1');
    const paired = imported.source_format === 'ab1' && companions.length ? companions[0] : state.records[state.selected];
    message(`Imported ${file.name}. ${paired.trace?.status === 'mismatch' ? paired.trace.message : paired.trace?.status === 'matched' ? 'AB1 trace verified.' : 'Sequence record saved.'}`);
  } catch (error) { return message(`${file.name}: ${error.message}`, true); }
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
  if (traceObserver) traceObserver.disconnect();
  traceObserver = 'IntersectionObserver' in window ? new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        const canvas = entry.target;
        traceObserver.unobserve(canvas);
        fillTrace(canvas, lastAlignmentRecord, canvas.traceIndices, canvas.traceReversed);
      }
    });
  }, { rootMargin: '300px' }) : null;
  const area = $('alignment-results'); area.replaceChildren();
  result.rows.forEach(row => {
    const card = element('article', 'result-card');
    const head = element('div', 'result-head');
    head.append(element('strong', '', row.name), element('span', '', row.orientation === 'reverse_complement' ? 'Reverse complement' : 'Forward'));
    card.append(head, element('div', 'result-stats', `Reference ${row.reference_start}–${row.reference_end} · ${row.matches} matches · ${row.mismatches} mismatches · ${row.insertions} insertions · ${row.deletions} deletions`));
    const lines = element('div', 'aligned-lines');
    card.append(lines);
    area.append(card);
    const columns = Math.min(110, columnsFor(lines));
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
        label.style.marginLeft = `${Math.min(start, ref.length - labelWidth) * baseWidth}px`;
        label.style.width = `${labelWidth * baseWidth}px`;
        label.style.backgroundColor = featureColor(feature) + '55';
        label.textContent = feature.label;
        label.title = `${feature.label} · ${feature.start}–${feature.end}`;
        const band = element('span', 'track-cells'); band.append(label);
        block.append(trackLine('Feature', '', '', band));
        const arrow = element('span', 'feature-arrow', feature.strand === -1 ? '←' : '→');
        arrow.style.marginLeft = `${start * baseWidth}px`; arrow.style.width = `${width * baseWidth}px`;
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
      if (lastAlignmentShowTrace && lastAlignmentRecord?.trace?.status === 'matched') {
        const indices = readPos.map(position => {
          if (!position) return null;
          const originalIndex = row.orientation === 'reverse_complement' ? lastAlignmentRecord.sequence.length - position : position - 1;
          return traceBaseIndex(lastAlignmentRecord, originalIndex);
        });
        const canvas = element('canvas', 'alignment-trace-canvas');
        canvas.dataset.displayHeight = '128';
        canvas.setAttribute('height', '128');
        canvas.setAttribute('aria-label', `AB1 chromatogram for alignment columns ${offset + 1}–${offset + ref.length}`);
        canvas.traceIndices = indices;
        canvas.traceReversed = (lastAlignmentRecord.trace.orientation === 'reverse_complement') !== (row.orientation === 'reverse_complement');
        const traceCells = element('span', 'track-cells'); traceCells.append(canvas);
        block.append(trackLine('AB1', '', '', traceCells));
        if (traceObserver && offset >= columns * 2) traceObserver.observe(canvas);
        else fillTrace(canvas, lastAlignmentRecord, indices, canvas.traceReversed);
      }
      lines.append(block);
    }
  });
}

async function runAlignment() {
  const referenceIndex = Number($('reference-select').value);
  const queryIndex = Number($('query-select').value);
  if (!$('query-select').options.length || !state.records[referenceIndex] || !state.records[queryIndex] || referenceIndex === queryIndex) return message('Choose a reference and one comparison read.', true);
  state.reference = referenceIndex; renderRecords(); renderEditor();
  try {
    const result = await api('/align', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ reference: state.records[referenceIndex], queries: [state.records[queryIndex]] }) });
    lastAlignmentRecord = state.records[queryIndex];
    lastAlignmentShowTrace = $('show-ab1').checked && lastAlignmentRecord.trace?.status === 'matched';
    renderAlignment(result); message('Alignment complete. Reference features are shown above each pair.');
  } catch (error) { message(error.message, true); }
}

document.querySelectorAll('.nav-item').forEach(button => button.addEventListener('click', () => showPage(button.dataset.page)));
document.querySelectorAll('.tab').forEach(button => button.addEventListener('click', () => showTab(button.dataset.tab)));
$('app-rail').querySelector('.brand').addEventListener('click', event => { event.preventDefault(); showPage('home'); });
$('open-sanger').addEventListener('click', () => showPage('sanger'));
$('toggle-menu').addEventListener('click', toggleMenu);
$('mobile-menu-toggle').addEventListener('click', toggleMenu);
$('toggle-tree').addEventListener('click', toggleTree);
$('file-input').addEventListener('change', event => { if (!$('import-name').value) $('import-name').value = event.target.files[0]?.name.replace(/\.[^.]+$/, '').replace(/[^A-Za-z0-9._-]/g, '_') || ''; });
$('import-form').addEventListener('submit', importFiles);
$('feature-form').addEventListener('submit', addFeature);
$('save-sequence').addEventListener('click', saveSequence);
$('reference-select').addEventListener('change', event => { state.reference = Number(event.target.value); renderRecords(); renderEditor(); renderAlignControls(); });
$('query-select').addEventListener('change', () => refreshTraceChoice());
$('show-ab1').addEventListener('change', () => { if (lastAlignment) { lastAlignmentShowTrace = $('show-ab1').checked; renderAlignment(lastAlignment); } });
$('trace-prev').addEventListener('click', () => { traceStart = Math.max(0, traceStart - editorTraceCount); renderEditorTrace(); });
$('trace-next').addEventListener('click', () => { traceStart += editorTraceCount; renderEditorTrace(); });
$('trace-slider').addEventListener('input', event => { traceStart = Number(event.target.value) - 1; renderEditorTrace(); });
$('run-align').addEventListener('click', runAlignment);
updateMenuControls();
if (location.hash === '#sanger') showPage('sanger');
api('/records').then(records => { state.records = records; if (records.length) { state.selected = 0; state.reference = records.findIndex(record => record.source_format === 'ape'); if (state.reference < 0) state.reference = 0; } renderRecords(); renderEditor(); renderAlignControls(); }).catch(error => message(error.message, true));
window.addEventListener('resize', scheduleLayoutRefresh);
window.visualViewport?.addEventListener('resize', scheduleLayoutRefresh);
window.matchMedia('(max-width: 850px)').addEventListener('change', () => { document.querySelector('.shell').classList.remove('mobile-menu-open'); updateMenuControls(); scheduleLayoutRefresh(); });
if ('ResizeObserver' in window) {
  let observedWidth = 0;
  new ResizeObserver(entries => {
    const width = entries[0].contentRect.width;
    if (width > 0 && Math.abs(width - observedWidth) > 0.5) { observedWidth = width; scheduleLayoutRefresh(); }
  }).observe(document.querySelector('.work-panel'));
}
function watchPixelDensity() {
  const query = window.matchMedia(`(resolution: ${window.devicePixelRatio || 1}dppx)`);
  const changed = () => { query.removeEventListener('change', changed); scheduleLayoutRefresh(); watchPixelDensity(); };
  query.addEventListener('change', changed);
}
watchPixelDensity();
