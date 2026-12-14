const $ = s => document.querySelector(s);
const esc = s => String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const COLOR = {bull:'var(--bull)', bear:'var(--bear)'};
const LABEL = {supported:'Supported', partly:'Partly supported', unsupported:'Not supported', rejected:'Rejected by code check'};

$('#company').innerHTML = `<div><h1>${esc(D.company.name)}</h1><div class="meta">${esc(D.company.ticker)} · ${esc(D.company.exchange)} · ${esc(D.company.industry)} · latest filing ${esc(D.latest)}</div></div>
  <div class="quote">${D.quote.map(q=>`<div><span>${esc(q[0])}</span><strong>${esc(q[1])}</strong></div>`).join('')}</div>`;

const meter = (name, side, v) => `<div class="meter"><span>${name}</span><i><b style="width:${v*100}%;background:${COLOR[side]}"></b></i><em>${v.toFixed(2)}</em></div>`;
$('#verdict').innerHTML = `<div><div class="small">Evidence balance · sample</div><h2>Mixed</h2><div class="small">Confidence: medium. Both cases rest on reported figures.</div></div>
  <div><div class="small">How well each case is evidenced · sample</div>${meter('Bull','bull',.72)}${meter('Bear','bear',.64)}<div class="small" style="margin-top:12px">5 of 6 claims survived the audit</div></div>
  <div><div class="small">The open question · sample</div><div class="q">Can cash collection and inventory keep pace with growth this fast?</div></div>`;

$('#charts').innerHTML = D.charts.map((c,i)=>{
  const max = Math.max(...c.points.map(p=>p.value));
  const last = c.points[c.points.length-1];
  return `<div class="stat"><span id="cap${i}">${esc(c.title)} · ${last.period}</span><strong id="val${i}">${last.display}</strong>
   <div class="bars">${c.points.map(p=>`<button data-c="${i}" data-id="${p.id}" aria-label="${c.title} ${p.period}: ${p.display}"><i style="height:${Math.max(3,100*p.value/max)}%"></i></button>`).join('')}</div>
   <div class="years"><span>${c.points[0].period}</span><span>${last.period}</span></div></div>`;
}).join('');
const readout = b => { const c = D.charts[b.dataset.c], p = c.points.find(x=>x.id===b.dataset.id);
  $('#cap'+b.dataset.c).textContent = `${c.title} · ${p.period}`; $('#val'+b.dataset.c).textContent = p.display; };
document.querySelectorAll('.bars button').forEach(b=>{ b.onmouseenter = b.onfocus = ()=>readout(b); b.onclick = ()=>{readout(b); show(b.dataset.id)}; });
document.querySelectorAll('.bars').forEach(g=>g.onmouseleave = ()=>readout(g.lastElementChild));

let current = 'P5' in D.passages ? 'P5' : Object.keys(D.passages)[0];
function show(id){
  current = id;
  const f = D.facts[id], p = D.passages[id];
  $('#margin').innerHTML = f ?
    `<div class="small">Financial fact ${id}</div><h3 style="font-size:24px">${esc(f.label)}</h3><div class="big">${esc(f.value)}</div>
     <dl><dt>Period</dt><dd>${esc(f.period)}</dd><dt>Filing</dt><dd>${esc(f.form)}, filed ${esc(f.filed)}</dd><dt>Tag</dt><dd>${esc(f.concept||'calculated')}</dd>${f.formula?`<dt>Formula</dt><dd>${esc(f.formula)}</dd>`:''}<dt>Accession</dt><dd>${esc(f.accession)}</dd></dl>
     <a href="${f.url}" target="_blank" rel="noopener">Open the filing on SEC.gov</a>` :
    `<div class="small">Filing passage ${id} · ${p.kind==='guidance'?'management guidance':'company disclosure'}</div><h3 style="font-size:24px">${esc(p.section)}</h3>
     <blockquote>${esc(p.text)}</blockquote><dl><dt>Filed</dt><dd>${esc(p.filed)}</dd><dt>Accession</dt><dd>${esc(p.accession)}</dd></dl>
     <a href="${p.url}" target="_blank" rel="noopener">Open the document on SEC.gov</a>`;
  document.querySelectorAll('.cite').forEach(c=>c.setAttribute('aria-pressed', c.dataset.id===id));
}
const cites = ids => ids.map(id=>`<button class="cite" data-id="${id}">${id}</button>`).join('');
const claim = c => `<article class="claim"><h4>${esc(c.title)}</h4><p>${esc(c.text)}</p><p class="why">${esc(c.why)}</p>
  <div class="cites">${cites(c.ids)}<span class="tag">${esc(c.kind)}</span></div>
  <div class="ruling"><b>${LABEL[c.ruling]}.</b> ${esc(c.note)}</div></article>`;
const side = (s,name) => `<section><h3><i style="background:${COLOR[s]}"></i>${name}</h3>${D.claims.filter(c=>c.side===s).map(claim).join('')}</section>`;
const table = (head, rows) => `<div class="scroll"><table><tr>${head.map(h=>`<th>${h}</th>`).join('')}</tr>${rows}</table></div>`;
const who = c => `<span class="dot" style="background:${COLOR[c.side]}"></span> ${c.side==='bull'?'Bull':'Bear'}`;

const VIEWS = {
  Debate: () => `<div class="duel">${side('bull','Bull case')}${side('bear','Bear case')}</div>`,
  Referee: () => `<div class="section"><h3>Claim audit</h3>${table(['Case','Claim','Ruling','Evidence'], D.claims.map(c=>`<tr><td>${who(c)}</td><td>${esc(c.title)}</td><td>${LABEL[c.ruling]}</td><td>${cites(c.ids)}</td></tr>`).join(''))}</div>
    <div class="section"><h3>Caught before the Referee saw it</h3><p>“Operating margin decreased by 1.7 percentage points in FY2026.”</p><p class="why">Written by the local model in a real test run. The code check rejected it: no filing figure or calculation supports 1.7 points.</p></div>
    <div class="section"><h3>What the filings used here do not show · sample</h3><ul><li>How much of the receivables balance comes from extended payment terms.</li><li>How demand splits between end users and intermediaries.</li></ul></div>`,
  Risks: () => `<div class="section"><h3>Risks by weight and evidence · sample</h3>${table(['Risk','Weight','Evidence','Sources'], D.risks.map(r=>`<tr><td>${esc(r[0])}</td><td>${r[1]}</td><td>${r[2]}</td><td>${cites(r[3])}</td></tr>`).join(''))}</div>`,
  Sources: () => `<div class="section"><h3>Filings used</h3><ul>${D.documents.map(d=>`<li><a href="${d.url}" target="_blank" rel="noopener">${esc(d.form)} filed ${d.filed}</a> <span class="small">${esc(d.name)}</span></li>`).join('')}</ul></div>
    <div class="section"><h3>Figures</h3>${table(['Ref','Measure','Period','Value'], Object.entries(D.facts).map(([id,f])=>`<tr><td>${cites([id])}</td><td>${esc(f.label)}</td><td class="num">${f.period}</td><td class="num">${f.value}</td></tr>`).join(''))}</div>`,
  Report: () => `<article class="report"><h3>Summary · sample</h3><p>${esc(D.company.name)} reported very strong growth and cash generation. Margin, inventory and receivables deserve attention. Neither case is clearly better supported.</p>
    <h3>Reported facts</h3><p>${esc(D.report)}</p><h3>What to watch next · sample</h3><ul><li>Gross margin in the next quarterly filing.</li><li>Inventory and receivables growth against revenue growth.</li></ul>
    <p class="small" style="margin-top:20px">Export to Markdown will be available in the app.</p></article>`
};
function open_(name){
  document.querySelectorAll('#tabs button').forEach(b=>b.setAttribute('aria-selected', b.textContent===name));
  $('#main').innerHTML = VIEWS[name](); show(current);
}
$('#tabs').innerHTML = Object.keys(VIEWS).map(n=>`<button role="tab">${n}</button>`).join('');
$('#tabs').onclick = e => e.target.tagName==='BUTTON' && open_(e.target.textContent);
$('#main').onclick = e => e.target.classList.contains('cite') && show(e.target.dataset.id);
open_('Debate');
