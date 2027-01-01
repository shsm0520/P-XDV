const $ = id => document.getElementById(id);
const element = (tag, text) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text ?? 'NULL';
  return node;
};
const input = $('queryInput');
input.value = 'SELECT * FROM owned o FULL OUTER JOIN shared s ON (o.county = s.county AND o.year = s.year)';
$('submitForm').onsubmit = e => e.preventDefault();
$('kInput').min = 1;
$('kInput').max = 50;
input.before(element('p','AQI demo · Simple SELECT and equality JOIN · Preview up to 100 rows'));
const clean = () => input.value.trim().replace(/;$/, '');
function expressions() {
  $('estimateInput').value = 'IG OF (' + clean() + ');';
  $('explInput').value = 'IGEXPL TOP ' + $('kInput').value + ' OF (' + clean() + ');';
}
expressions();
input.oninput = () => {
  expressions();
  for (const id of ['executeQueryDiv','igDiv','explDiv']) $(id).style.display = 'none';
};
$('kInput').oninput = () => { expressions(); $('explDiv').style.display = 'none'; };

async function api(path, options) {
  const res = await fetch('/api/' + path, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Request failed (' + res.status + ')');
  return data;
}
function action(button, run) {
  const status = element('span');
  status.setAttribute('role','status');
  button.after(status);
  return async () => {
    button.disabled = true;
    status.textContent = ' Working…';
    try { status.textContent = await run() || ''; }
    catch (e) { status.textContent = ' ' + e.message; }
    finally { button.disabled = false; }
  };
}
function table(headers, rows) {
  const t = element('table');
  const head = t.createTHead().insertRow();
  for (const col of headers) head.append(element('th',col));
  const body = t.createTBody();
  for (const values of rows) {
    const row = body.insertRow();
    for (const v of values) row.append(element('td',v));
  }
  return t;
}
async function schemas() {
  const all = await api('schemas');
  $('schemaContainerL').replaceChildren();
  $('schemaContainerR').replaceChildren();
  for (const [name, fields] of Object.entries(all)) {
    const box = $(name.endsWith('owned') ? 'schemaContainerL' : 'schemaContainerR');
    box.append(element('strong',name), table(['Column','Type'],fields));
  }
}
const refresh = $('refreshSchemaButton');
refresh.onclick = action(refresh, schemas);
refresh.click();
for (const side of ['Owned','Shared']) {
  const name = $('tableNameInput'+side), file = $('csvFileInput'+side), button = $('importDataButton'+side);
  button.onclick = () => { file.value = ''; file.click(); };
  file.onchange = action(button, async () => {
    const csv = file.files[0];
    const base = name.value.trim() || csv.name.replace(/\.csv$/i,'').toLowerCase();
    const data = await api('upload/'+side.toLowerCase()+'/'+encodeURIComponent(base), {
      method:'POST', headers:{'Content-Type':'text/csv'}, body:csv
    });
    name.value = data.table;
    await schemas();
    return ' Imported ' + data.rows + ' rows into ' + data.table;
  });
}
function plot({columns,rows}) {
  const controls = $('attributeCheckboxes'), chart = $('myChart1');
  const start = $('startRange'), end = $('endRange');
  start.value = 1;
  end.value = rows.length;
  controls.replaceChildren();
  const boxes = [];
  function draw() {
    chart.replaceChildren();
    const a = +start.value, b = +end.value;
    if (!Number.isInteger(a) || !Number.isInteger(b) || a < 1 || b < a || b > rows.length) {
      chart.textContent = rows.length ? 'Select rows 1–'+rows.length : 'No rows';
      return;
    }
    const active = boxes.filter(x => x.checked);
    const range = rows.slice(a-1,b);
    const max = Math.max(1,...range.flatMap(r=>active.map(x=>Number(r[x.value]))));
    for (const [i,row] of range.entries()) {
      for (const box of active) {
        const value = row[box.value];
        const line = element('div');
        const bar = element('i');
        bar.style.width = Math.max(0,Number(value)/max*100)+'%';
        line.append(element('span','#'+(a+i)+' · '+columns[box.value]),bar,element('b',value));
        chart.append(line);
      }
    }
  }
  columns.forEach((col,i) => {
    if (!/^(total_|ig_|price_)/i.test(col)) return;
    const label = element('label',col), box = element('input');
    box.type = 'checkbox';
    box.checked = /^total_/i.test(col);
    box.value = i;
    box.onchange = draw;
    boxes.push(box);
    label.prepend(box);
    controls.append(label);
  });
  $('applyRangeButton').onclick = draw;
  draw();
}
for (const [mode,id,section,target] of [
  ['query','generateQueryButton','executeQueryDiv','displayInputTable'],
  ['price','generateIGbutton','igDiv','tableContainer'],
  ['explain','generateExpl','explDiv','displayexplQuery']
]) {
  const button = $(id);
  button.onclick = action(button, async () => {
    const query = clean(), k = mode === 'explain' ? +$('kInput').value : 10;
    if (!Number.isInteger(k) || k < 1 || k > 50) throw new Error('K must be 1–50.');
    $(section).style.display = 'none';
    const result = await api('run',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({query,mode,k})});
    if (query !== clean() || (mode === 'explain' && k !== +$('kInput').value)) return;
    const summary = result.truncated ? 'First 100 rows' : result.rows.length+' rows';
    $(target).replaceChildren(element('p',summary),table(result.columns,result.rows));
    if (result.warning) $(target).prepend(element('p','Engine diagnostic detected. Check duplicate JOIN column names before relying on these results.'));
    $(section).style.display = 'block';
    if (mode === 'price') plot(result);
  });
}
