import { apiRequest, showMessage } from '/shared/components.js';

const root = document.getElementById('primer_design-page');
const form = root.querySelector('#pd-form');
const modeInput = root.querySelector('#pd-mode');
const sourceInput = root.querySelector('#pd-source');
const message = root.querySelector('#pd-message');
const runButton = root.querySelector('#pd-run');
const csvButton = root.querySelector('#pd-export-csv');
const svgButton = root.querySelector('#pd-export-svg');
const plotImage = root.querySelector('#pd-plot');
const plotPlaceholder = root.querySelector('#pd-plot-placeholder');
const tableHead = root.querySelector('#pd-table-head');
const tableBody = root.querySelector('#pd-table-body');
const detail = root.querySelector('#pd-pair-detail');
const api = '/api/primer_design/v1';
let lastRun = null;
let plotUrl = null;

const value = name => form.elements.namedItem(name)?.value.trim() || '';
const number = name => Number(value(name));

function setMessage(text, error = false) { showMessage(message, text, error); }

function syncFields() {
  const mode = modeInput.value;
  if (sourceInput.value === 'none' && mode !== 'evaluate') modeInput.value = 'evaluate';
  for (const section of root.querySelectorAll('[data-source]')) {
    const active = section.dataset.source === sourceInput.value;
    section.hidden = !active;
    section.querySelectorAll('input, textarea, select').forEach(input => { input.disabled = !active; });
  }
  for (const section of root.querySelectorAll('[data-mode]')) {
    const active = section.dataset.mode.split(' ').includes(modeInput.value);
    section.hidden = !active;
    section.querySelectorAll('input, textarea, select').forEach(input => { input.disabled = !active; });
  }
  runButton.querySelector('span').textContent = modeInput.value === 'evaluate' ? 'Evaluate primers' : 'Design primers';
}

function collectRequest() {
  const mode = modeInput.value;
  const source_type = sourceInput.value;
  const settings = {};
  for (const name of ['min_length', 'opt_length', 'max_length', 'min_tm', 'opt_tm', 'max_tm',
                       'product_min', 'product_max', 'num_return']) settings[name] = number(name);
  const request = { mode, source_type, settings, strand: value('strand') || '+',
                    variants_tsv: value('variants_tsv') || null };
  if (source_type === 'genomic') {
    request.chromosome = value('chromosome');
    request.genomic_range = { start: number('genomic_start'), end: number('genomic_end') };
  } else if (source_type === 'sequence') request.sequence = value('sequence');
  else if (source_type === 'fasta') request.fasta = value('fasta');
  if (mode === 'flanking' || mode === 'internal') {
    request.target = { start: number('target_start'), end: number('target_end') };
  } else if (mode === 'anchored') {
    request.anchor = value('anchor').toUpperCase();
    request.anchor_orientation = value('anchor_orientation');
  } else if (mode === 'allele-specific') {
    request.snp_position = number('snp_position');
    request.ref = value('ref').toUpperCase();
    request.alt = value('alt').toUpperCase();
  } else if (mode === 'evaluate') {
    request.primers = [value('evaluate_forward'), value('evaluate_reverse')]
      .filter(Boolean).map(sequence => sequence.toUpperCase());
  }
  if (value('variant_coordinates') !== 'auto') request.variant_coordinates = value('variant_coordinates');
  return request;
}

function download(name, content, mime) {
  const url = URL.createObjectURL(new Blob([content], { type: mime }));
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function cell(row, text, className = '') {
  const element = document.createElement('td');
  element.textContent = text == null ? '—' : String(text);
  if (className) element.className = className;
  row.append(element);
  return element;
}

function headers(labels) {
  tableHead.replaceChildren();
  const row = document.createElement('tr');
  for (const label of labels) {
    const heading = document.createElement('th');
    heading.textContent = label;
    row.append(heading);
  }
  tableHead.append(row);
  tableBody.replaceChildren();
}

function selectPair(pair, row) {
  tableBody.querySelectorAll('tr').forEach(item => item.classList.remove('pd-selected'));
  row.classList.add('pd-selected');
  const start = pair.amplicon.start + 1, end = pair.amplicon.end;
  const location = pair.genomic_amplicon
    ? `${pair.genomic_amplicon.chromosome}:${pair.genomic_amplicon.start_1based.toLocaleString()}–${pair.genomic_amplicon.end_1based.toLocaleString()} (${pair.genomic_amplicon.build})`
    : `Template bases ${start}–${end}`;
  detail.replaceChildren();
  const title = document.createElement('strong');
  title.textContent = `${pair.id} · ${location} · ${pair.amplicon_sequence.length} bp`;
  const sequence = document.createElement('code');
  sequence.textContent = pair.amplicon_sequence;
  detail.append(title, sequence);
  const warnings = [...pair.forward.warnings, ...pair.reverse.warnings, ...pair.warnings];
  if (warnings.length) {
    const note = document.createElement('p');
    note.textContent = warnings.join(' · ');
    detail.append(note);
  }
  detail.hidden = false;
}

function renderPairs(pairs) {
  headers(['Rank', 'Forward primer · 5′→3′', 'Reverse primer · 5′→3′', 'Tm F / R', 'Product', 'Penalty']);
  for (const pair of pairs) {
    const row = document.createElement('tr');
    row.dataset.pairId = pair.id;
    const rankCell = cell(row, '');
    const rank = document.createElement('span');
    rank.className = 'pd-rank';
    rank.textContent = String(pair.rank);
    rankCell.append(rank);
    cell(row, pair.forward.sequence, 'pd-seq');
    cell(row, pair.reverse.sequence, 'pd-seq pd-reverse');
    cell(row, `${pair.forward.tm.toFixed(1)} / ${pair.reverse.tm.toFixed(1)} °C`);
    cell(row, `${pair.amplicon.end - pair.amplicon.start} bp`);
    cell(row, pair.primer3_penalty == null ? '—' : pair.primer3_penalty.toFixed(2));
    row.addEventListener('click', () => selectPair(pair, row));
    tableBody.append(row);
  }
  if (pairs.length) selectPair(pairs[0], tableBody.firstElementChild);
}

function renderPrimers(primers) {
  headers(['Rank', 'Direction', 'Primer · 5′→3′', 'Tm', 'GC', 'Binding']);
  for (const primer of primers) {
    const row = document.createElement('tr');
    cell(row, primer.rank);
    cell(row, primer.orientation === 'forward' ? 'Forward →' : '← Reverse');
    cell(row, primer.sequence, `pd-seq ${primer.orientation === 'reverse' ? 'pd-reverse' : ''}`);
    cell(row, `${primer.tm.toFixed(1)} °C`);
    cell(row, `${primer.gc_percent.toFixed(1)}%`);
    cell(row, primer.binding ? `${primer.binding.start + 1}–${primer.binding.end}` : '—');
    tableBody.append(row);
  }
  detail.hidden = true;
}

function render(data) {
  lastRun = data;
  const result = data.result;
  const pairs = result.pairs || [], primers = result.primers || [];
  root.querySelector('#pd-pair-count').textContent = pairs.length;
  root.querySelector('#pd-primer-count').textContent = primers.length;
  const lengths = pairs.map(pair => pair.amplicon.end - pair.amplicon.start);
  root.querySelector('#pd-product-range').textContent = lengths.length
    ? `${Math.min(...lengths)}–${Math.max(...lengths)} bp` : '—';
  root.querySelector('#pd-run-caption').textContent = result.template
    ? `${result.mode.replace('-', ' ')} · ${result.template.name} · ${result.template.sequence.length.toLocaleString()} bp`
    : `${result.mode.replace('-', ' ')} · primer-only evaluation`;
  root.querySelector('#pd-specificity').textContent = result.specificity_status === 'not_screened'
    ? 'Not screened genome-wide' : result.specificity_status;
  if (pairs.length) renderPairs(pairs);
  else renderPrimers(primers);
  if (!pairs.length && !primers.length) {
    const row = document.createElement('tr');
    cell(row, 'No candidates met the selected constraints.', 'pd-empty').colSpan = tableHead.querySelectorAll('th').length;
    tableBody.append(row);
  }
  csvButton.disabled = !pairs.length;
  svgButton.disabled = !data.plot_svg;
  if (plotUrl) URL.revokeObjectURL(plotUrl);
  plotUrl = URL.createObjectURL(new Blob([data.plot_svg], { type: 'image/svg+xml' }));
  plotImage.src = plotUrl;
  plotImage.hidden = false;
  plotPlaceholder.hidden = true;
}

form.addEventListener('submit', async event => {
  event.preventDefault();
  if (!form.reportValidity()) return;
  runButton.disabled = true;
  runButton.querySelector('span').textContent = 'Designing…';
  setMessage('Designing primers and drawing the sequence map…');
  try {
    const data = await apiRequest(api, '/design', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(collectRequest()),
    });
    render(data);
    setMessage(`${data.result.pairs.length} pairs and ${data.result.primers.length} single primers are ready.`);
  } catch (error) {
    setMessage(error.message, true);
  } finally {
    runButton.disabled = false;
    syncFields();
  }
});

modeInput.addEventListener('change', syncFields);
sourceInput.addEventListener('change', syncFields);
for (const [fileId, textId] of [['pd-fasta-file', 'pd-fasta-text'], ['pd-variants-file', 'pd-variants-text']]) {
  root.querySelector(`#${fileId}`).addEventListener('change', async event => {
    const file = event.target.files?.[0];
    if (file) root.querySelector(`#${textId}`).value = await file.text();
  });
}
csvButton.addEventListener('click', () => { if (lastRun) download('primer_pairs.csv', lastRun.pairs_csv, 'text/csv;charset=utf-8'); });
svgButton.addEventListener('click', () => { if (lastRun) download('primer_tracks.svg', lastRun.plot_svg, 'image/svg+xml'); });
syncFields();

export async function activate() {
  try {
    const settings = await apiRequest(api, '/config');
    root.querySelector('.pd-offline').textContent = settings.reference_available
      ? `Local ${settings.genome_build} reference · Primer3`
      : 'Local reference unavailable';
  } catch (error) {
    setMessage(`Primer Design API is unavailable: ${error.message}`, true);
  }
}
