"use strict";
const $ = id => document.getElementById(id);
const paths = {
  sun: "M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0ZM12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19M5 19l1.4-1.4M17.6 6.4 19 5",
  moon: "M21 13A9 9 0 1 1 11 3a7.2 7.2 0 0 0 10 10Z",
  chat: "M7 18 3 21V7a4 4 0 0 1 4-4h10a4 4 0 0 1 4 4v7a4 4 0 0 1-4 4ZM8 9h8M8 13h5",
  send: "M21 3 3 10l7 3 3 8zM10 13 21 3",
  shield: "M12 3 4 6v5q0 7 8 10 8-3 8-10V6ZM8.5 12l2.3 2.3L16 9",
  lock: "M5 10h14v11H5ZM8 10V7a4 4 0 0 1 8 0v3m-4 4v3",
  help: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM9 9a3 3 0 0 1 6 0c0 2-3 2.2-3 4.5M12 17h.01",
  plus: "M12 5v14M5 12h14", close: "M6 6l12 12M6 18 18 6",
  upload: "M4 15v5h16v-5m-8 0V3m-5 5 5-5 5 5",
  file: "M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h6",
  download: "M4 15v5h16v-5M12 3v12m-5-5 5 5 5-5",
  edit: "M14 5l5 5M4 20l5-1L21 7l-4-4L5 15Z",
  check: "M4 12l5 5L20 6", alert: "M12 5v9m0 4h.01",
  list: "M9 6h12M9 12h12M9 18h12M4 6h.1M4 12h.1M4 18h.1",
  layers: "M3 8l9-5 9 5-9 5ZM3 12l9 5 9-5M3 16l9 5 9-5",
  compare: "M3 6h16l-4-4M21 18H5l4 4M19 6l-4 4M5 18l4-4",
  down: "M6 9l6 6 6-6", right: "M4 12h16m-6-6 6 6-6 6",
  target: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0ZM12 12h.01",
  star: "M12 3l2.8 5.9 6.2.9-4.5 4.4 1 6.3-5.5-3-5.5 3 1-6.3L3 9.8l6.2-.9Z",
  bulb: "M9 21h6M8 17c0-4-3-4-3-8a7 7 0 1 1 14 0c0 4-3 4-3 8Z",
  search:"M17 10A7 7 0 1 1 3 10a7 7 0 1 1 14 0Zm-2 5 6 6",
  print: "M6 9V3h12v6M6 17H3V9h18v8h-3M6 14h12v7H6zm11-2h.1",
  trash: "M3 6h18M9 6V3h6v3M6 6l1 15h10l1-15M10 10v6m4-6v6",
  chart:"M5 20v-6m7 6V4m7 16V9"
};
const icon = name => `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`;
document.querySelectorAll("[data-icon]").forEach(el => el.outerHTML = icon(el.dataset.icon));
const esc = text => String(text ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const names = {all:"All", supported:"In context", listed:"Listed", missing:"Missing"};
const severity = {missing:0,listed:1,supported:2};
let current, previous, demo, mode, uploadName, generation = 0, busy = false;
let tab = "skills", filter = "all", search = "", toastTimer;

// Matchlens uses a new port on each launch. A host cookie keeps only the color choice.
function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  const dark = theme === "dark";
  const toggle = $("themeToggle");
  const next = dark ? "Light mode" : "Dark mode";
  toggle.title = "Switch to " + next.toLowerCase();
  toggle.setAttribute("aria-label", toggle.title);
  toggle.innerHTML = icon(dark ? "sun" : "moon") + "<span>" + next + "</span>";
}

function toggleTheme() {
  const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  applyTheme(theme);
  try {
    document.cookie = "matchlens_theme=" + theme + "; Path=/; Max-Age=31536000; SameSite=Strict";
  } catch { /* Keep the active theme even if browser storage is blocked. */ }
}

function savedTheme() {
  try {
    return document.cookie.split(";").some(item => item.trim() === "matchlens_theme=dark") ? "dark" : "light";
  } catch { return "light"; }
}
applyTheme(savedTheme());

function notify(text) {
  $("notice").textContent = text;
  $("notice").hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $("notice").hidden = true, 3200);
}

async function request(url, options) {
  let response;
  try { response = await fetch(url, options); }
  catch { throw Error("Cannot connect. Check that python app.py is still running."); }
  const result = await response.json().catch(() => ({}));
  if (!response.ok) throw Error(result.detail || "Analysis failed. Check the input and try again.");
  return result;
}

async function match(input) {
  const report = await request("/api/analyze", {
    method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({
      resume:input.resume, job:input.job, extra:input.extra, title:input.title, local_ai:!!available.embed
    })
  });
  return {...input, ...report};
}

function label(kind) {
  const symbol = {supported:"check",listed:"list",missing:"alert"}[kind];
  return `<span class="badge ${kind}">${icon(symbol)}${names[kind]}</span>`;
}
function excerpt(s) {
  if (s.hint && !s.evidence) return `<span class="clue">Related evidence · verify</span>`;
  if (!s.evidence) return `<span class="muted">No mention found</span>`;
  const i=s.evidence.indexOf(s.term);
  return i<0 ? esc(s.evidence) : esc(s.evidence.slice(0,i)) + "<mark>" + esc(s.term) +
     "</mark>" + esc(s.evidence.slice(i+s.term.length));
}
function priority(s) { return s.priority==="required"?"Required":"Preferred"; }
function score(c) { return c.score===null ? "—" : c.score+"%"; }
function wave() {
  const paths = Array.from({length:22},(_,i) =>
    `<path d="M0 ${110+i*4} C120 ${62+i*6} 182 ${248-i*7} 284 ${131+i*2} S420 ${74-i*3} 530 ${48+i*5}"/>`).join("");
  return `<svg aria-hidden="true" class="wave" viewBox="0 0 530 214" preserveAspectRatio="none">${paths}</svg>`;
}
function summary(c) {
  const meter = key => {
    const {found,total} = c.totals[key];
    let pct = total ? found*100/total : 0;
    return `<section class="metric ${key}">
      <div class="caption">${icon(key==="required"?"target":"star")} ${key==="required"?"Required":"Preferred"} skills</div>
      <div class="num">${total?found:"—"} <span>/ ${total}</span></div>
      <div class="track"><div style="width:${pct}%"></div></div>
      <div class="sub">${!total?"None detected":total===found?"All found":(total-found)+" missing"}</div>
    </section>`;
  };
  return `<div class="summary">
    <section class="coverage">
      ${wave()}
      <div class="ring"><svg viewBox="0 0 120 120" aria-hidden="true">
        <circle cx="60" cy="60" r="52" stroke="#ffffff26"/>
        <circle cx="60" cy="60" r="52" stroke="#6be3cd" pathLength="100" stroke-dasharray="${c.score || 0} 100" stroke-linecap="round" opacity="${c.score?1:0}"/>
      </svg><b>${score(c)}</b></div>
      <div class="score-text"><h2>Skill coverage</h2>
        <p>${c.possible?`${c.skills.length-c.totals.missing} of ${c.skills.length} skills found`:"No job skills identified"}</p>
        <button data-do="help">How it’s scored ${icon("right")}</button>
      </div>
    </section>${meter("required")}${meter("preferred")}
  </div>`;
}

function guidance(s) {
  if (s.status === "missing") return `Check your past work for ${esc(s.skill)}. If you’ve used it, name the project and describe what you did. Otherwise, leave it out.`;
  if (s.status === "listed") return `Where did you use ${esc(s.skill)}? Replace a list-only mention with an action, what you built and a result you can explain.`;
  return "Confirm that the highlighted skill relates to the action on this line. Add a measurable result if you have one.";
}

function priorities(c) {
  const ranked = c.skills.filter(s=>s.status!=="supported").sort((a,b)=>
    (a.priority===b.priority?severity[a.status]-severity[b.status]:a.priority==="required"?-1:1));
  let steps="";
  for(const p of ["required","preferred"]) {
    for(const k of ["missing","listed"]) {
      const group=ranked.filter(s=>s.priority===p && s.status===k);
      if(!group.length) continue;
      const title=k==="missing"?(p==="required"?"Check required gaps":"Review optional skills"):"Show where you used it";
      const copy=k==="missing"?"Add an example only if it reflects your experience.":"These skills appear without an action. Connect each one to a project.";
      steps+=`<div class="step">
        <strong>${title}</strong>
        <div class="tags">${group.slice(0,5).map(s=>`<button data-do="locate" data-index="${c.skills.indexOf(s)}">${esc(s.skill)} ${icon("right")}</button>`).join("")}
        ${group.length>5?`<button data-do="filter" data-filter="${k}">+${group.length-5} more</button>`:""}</div>
        <p>${copy}</p>
      </div>`;
    }
  }
  if(!steps) steps=`<div class="step"><strong>${c.possible?"Check the details":"Review the job lines"}</strong><p>${c.possible?"All tracked skills have context. Review the job lines for experience, seniority and other constraints.":"No job skills detected. Add custom terms via Edit inputs or check the job lines."}</p></div>`;
  return `<aside><div class="panel action-card"><h2>${icon("bulb")} Next steps</h2>${steps}</div>
    <div class="compare-box"><h3>${icon("compare")} Compare a revision</h3><p>See what changed against the same job without losing this report.</p>
    <button class="secondary" data-do="revise">Add another draft ${icon("right")}</button></div>
  </aside>`;
}

function skillRows(c) {
  const matches=c.skills.filter(s=>(filter==="all"||s.status===filter)&&s.skill.toLowerCase().includes(search.trim().toLowerCase()));
  if(!matches.length) return `<p class="empty">${c.skills.length?"No skills match these filters.":"No recognized skills. Add custom terms in Edit inputs or switch to Job lines."}</p>`;
  return `<div class="row-head"><span>Skill</span><span>Status</span><span>Resume evidence</span></div>`+
    matches.map(s=>`<details class="skill-row" id="row-${c.skills.indexOf(s)}">
      <summary><span class="skill-title">${esc(s.skill)}<small>${priority(s)}${s.custom?" · Custom":""}</small></span>
      ${label(s.status)}<span class="proof">${excerpt(s)}</span>${icon("down")}</summary>
      <div class="detail"><h4>${s.custom?"Custom skill":"Job description"}</h4><p>${esc(s.job)}</p>
      ${s.evidence?`<h4>${esc(s.source)}</h4><p>${excerpt(s)}</p>`:""}
      ${s.hint?`<h4>Possible link · verify before using</h4><p>${esc(s.hint.text)}</p><p>${esc(s.hint.why)}</p>`:""}
      <h4>Review</h4><p>${guidance(s)}</p>
      <button class="link askSkill" data-do="askSkill" data-index="${c.skills.indexOf(s)}">Ask about ${esc(s.skill)} ${icon("right")}</button></div>
    </details>`).join("");
}

function requirementRows(c) {
  return `<div class="intro">${c.model?"MiniLM compares meaning and TF-IDF compares wording.":"TF-IDF compares wording. Enable MiniLM using setup-ai.bat for semantic ranking."} These percentages help select excerpts and never affect coverage. Check whether the example actually meets the requirement.</div>
    ${c.requirements.map(r=>`<article class="requirement">
      <div class="meta"><span>${priority(r)}</span>
        <span>${r.evidence?`Wording ${r.similarity}%${r.semantic!=null?` · Meaning ${r.semantic}%`:""}${r.total?` · ${r.covered}/${r.total} skills on this line`:""}`:"No clear excerpt"}</span>
      </div>
      <b>${esc(r.job)}</b>
      ${r.evidence?`<blockquote>${esc(r.evidence)}</blockquote>`:'<p class="muted">Review this requirement manually.</p>'}
    </article>`).join("")}`;
}

function compare(c,old) {
  if(!old) return `<div class="empty"><h2>Compare against this job</h2><p>Upload or edit a second resume to see changes in coverage and evidence.</p><button class="primary" data-do="revise">Add another draft</button></div>`;
  const delta=c.score===null?"":c.score-old.score;
  const rows=c.skills.map((s,i)=>({s,was:old.skills[i]})).filter(({s,was})=>s.status!==was.status||s.evidence!==was.evidence);
  return `<div class="intro"><div class="delta">
    <div>Previous <b>${score(old)}</b></div>${icon("right")}<div>Current <b>${score(c)}</b></div>
    <strong>${delta===""?"No score":delta===0?"No score change":(delta>0?"+":"")+delta+" pts"}</strong></div>
    <p>${rows.length} skill rows changed. Only the latest two drafts are kept in this tab.</p>
    <div class="drafts">${[old,c].map((d,i)=>`<details><summary>${i?"Current":"Previous"} · ${d.review.words} words<br>${d.totals.supported} in context · ${d.review.quantified} with numbers</summary><div>${esc(d.resume)}</div></details>`).join("")}</div>
    <button data-do="swap" class="secondary">${icon("compare")} Swap drafts</button></div>
    ${rows.map(({s,was})=>`<article class="requirement">
    <h3>${esc(s.skill)}</h3><p>Before · ${label(was.status)}</p><blockquote>${excerpt(was)}</blockquote>
    <p>After · ${label(s.status)}</p><blockquote>${excerpt(s)}</blockquote></article>`).join("")}`;
}

function renderPanel() {
  const c=current;
  $("report").innerHTML=`<nav aria-label="Analysis views">${[["skills","layers","Skills"],["lines","list","Job lines"],["review","edit","Review"],["tracking","target","Tracking ("+c.tracking.length+")"],["compare","compare","Compare"]].map(([id,ico,name])=>
    `<button data-do="tab" data-tab="${id}" aria-pressed="${tab===id}">${icon(ico)}${name}</button>`).join("")}</nav>`+
    (tab==="skills"?`<div class="filters">${Object.entries(names).map(([id,text])=>
       `<button data-do="filter" data-filter="${id}" aria-pressed="${filter===id}">${text} <span>${id==="all"?c.skills.length:c.totals[id]}</span></button>`).join("")}
       <label class="search">${icon("search")}<input id="search" type="search" placeholder="Find skill" aria-label="Find skill" value="${esc(search)}"></label></div>
      <div id="rows">${skillRows(c)}</div>`:tab==="lines"?requirementRows(c):tab==="review"?reviewRows(c):tab==="tracking"?trackingRows(c):compare(c,previous));
}

function render() {
  const c=current;
  document.title=(c.title||"Resume report")+" · Matchlens";
  $("main").innerHTML=`<div class="report-head">
    <div><div class="titleline"><h1>${esc(c.title||"Resume report")}</h1>${c.sample?'<span class="example">Example</span>':""}</div>
      <div class="file">${icon("file")} ${esc(c.filename||"Pasted resume")} <span>·</span> ${c.skills.length} job skills <span>·</span> ${c.model?"MiniLM + TF-IDF":"TF-IDF"}</div>
    </div>
    <div class="tools">
      <button class="secondary" data-do="edit">${icon("edit")} Edit inputs</button>
      <button class="secondary" data-do="export" title="Download text report">${icon("file")} TXT</button>
      <button class="primary" data-do="pdf">${icon("download")} Export PDF</button>
    </div></div>
    ${summary(c)}<div class="layout"><section class="panel" id="report"></section>${priorities(c)}</div>`;
  renderPanel();
}

function resetView(next="skills") { tab=next;filter="all";search="";render();resetChat(); }
function counts() {
  for(const key of ["cv","job"]) $(key+"Count").textContent=$(key).value.length.toLocaleString()+" / 40,000";
}
function fill(c) {
  uploadName=c?.filename||"";
  $("filename").textContent=uploadName;
  $("cv").value=c?.resume||"";
  $("role").value=c?.title||"";
  $("job").value=c?.job||"";
  $("extra").value=(c?.extra||[]).join(", ");
  $("error").textContent="";
  $("file").value="";
  counts();
}
function edit(which) {
  mode=which;
  const revise=which==="revise";
  fill(mode==="new"?null:current);
  $("editorTitle").textContent=revise?"Compare a revision":mode==="new"?"New analysis":"Edit inputs";
  $("editorInfo").textContent=revise?"Edit the current text or upload your next draft. The job stays fixed.":"Review both texts before running the analysis.";
  $("analyze").textContent=revise?"Compare drafts":"Analyze resume";
  for(const id of ["role","job","extra"]) $(id).readOnly=revise;
  $("editor").querySelector('[data-do="sample"]').hidden=revise;
  $("editor").showModal();
  $("editor").scrollTop=0;
}
function loading(on) {
  busy=on;
  for(const id of ["analyze","drop","cv","job","role","extra"]) $(id).disabled=on;
  $("editor").querySelector('[data-do="sample"]').disabled=on;
  $("analyze").textContent=on?"Working…":mode==="revise"?"Compare drafts":"Analyze resume";
}
async function upload(file) {
  if(!file || busy)return;
  const ext=file.name.split(".").pop().toLowerCase();
  if (!["pdf","docx","txt"].includes(ext)||file.size>5242880) {
    $("error").textContent="Choose a PDF, DOCX or TXT file up to 5 MB.";
    return;
  }
  const id=++generation;
  loading(true); $("error").textContent="";
  try {
    const result=await request("/api/extract/"+ext,{method:"POST",headers:{"Content-Type":"application/octet-stream"},body:file});
    if(id!==generation)return;
    $("cv").value=result.text;
    uploadName=file.name;
    $("filename").textContent=uploadName;
    $("error").textContent=result.warnings.join(" ");
    counts();
  } catch(e) {if(id===generation)$("error").textContent=e.message;}
  finally {if(id===generation)loading(false);}
}
$("file").addEventListener("change",e=>{upload(e.target.files[0]);e.target.value="";});
$("drop").onclick=()=>$("file").click();
$("drop").ondragover=e=>{e.preventDefault(); $("drop").classList.add("drag");};
$("drop").ondragleave=()=>$("drop").classList.remove("drag");
$("drop").ondrop=e=>{e.preventDefault();$("drop").classList.remove("drag"); upload(e.dataTransfer.files[0]);};
$("cv").oninput=()=>{uploadName="";$("filename").textContent="";counts();};
$("job").oninput=counts;
$("editor").onclose=()=>{generation++;loading(false);fill(null);};
$("inputs").onsubmit=async e=>{
  e.preventDefault();
  if(busy)return;
  const id=++generation;
  loading(true); $("error").textContent="";
  const next={resume:$("cv").value.trim(),job:$("job").value.trim(),title:$("role").value.trim(),
    filename:uploadName,extra:$("extra").value.split(",").map(s=>s.trim()).filter(Boolean)};
  next.sample=next.resume===demo?.resume;
  try{
    const result=await match(next);
    if(id!==generation)return;
    previous=mode==="revise"?current:null;
    current=result; $("editor").close();
    resetView(previous?"compare":current.possible?"skills":"lines");
    window.scrollTo(0,0);
  } catch(e){if(id===generation)$("error").textContent=e.message;}
  finally{if(id===generation)loading(false);}
};


function exportReport() {
  const c=current;
  const data=[
    (c.title||"Resume analysis")+" | Matchlens", c.sample?"Example report":"Resume review",
    "", "Weighted skill coverage  "+score(c)+"  ("+c.points+" of "+c.possible+" points)",
    "Required   "+c.totals.required.found+" / "+c.totals.required.total,
    "Preferred  "+c.totals.preferred.found+" / "+c.totals.preferred.total,
    "Required skills count twice. Both listed and contextual mentions count.",
    "An excerpt is a review aid. It cannot verify qualifications or predict hiring.",
    "", "SKILL EVIDENCE", ...c.skills.flatMap(s=>[
      "", s.skill+"  |  "+priority(s)+"  |  "+names[s.status],
      "Job: "+s.job, "Resume: "+(s.evidence||"No mention found"), ...(s.hint?["Verify: "+s.hint.text+" "+s.hint.why]:[])
    ]), "", "REQUIREMENT REVIEW", ...c.requirements.flatMap(r=>[
      "",r.job, r.evidence? r.evidence+" (text similarity "+r.similarity+"%)":"Review manually."
    ])
  ];
  data.push("", "EXTRA TERMS (excluded from coverage)",...c.tracking.map(s=>s.skill+"  |  "+names[s.status]+"  |  "+s.evidence),
    "", "READABILITY", ...c.review.checks.map(x=>x.title+" · "+x.detail),
    "", "DRAFT IDEAS · Replace all brackets with verified details", ...c.review.edits.flatMap(x=>[x.original,x.draft,""]));
  if(previous){
    data.push("", "DRAFT COMPARISON", "Previous "+score(previous)+" / Current "+score(c));
    c.skills.forEach((s,i)=>{
      const old=previous.skills[i];
      if(old.status!==s.status||old.evidence!==s.evidence)
        data.push(s.skill+"  |  "+names[old.status]+" → "+names[s.status], "Previous: "+(old.evidence||"No mention"));
    });
  }
  const url=URL.createObjectURL(new Blob([data.join("\n")],{type:"text/plain;charset=utf-8"}));
  const a=document.createElement("a");
  a.href=url;a.download="matchlens-report.txt";document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),30000);
  notify("Report exported with resume excerpts. Review it before sharing.");
}

document.addEventListener("input",e=>{
  if(e.target.id==="search"){search=e.target.value;$("rows").innerHTML=skillRows(current);}
});
document.addEventListener("click",e=>{
  const el=e.target.closest("button[data-do]");
  if(!el || el.disabled)return;
  const action=el.dataset.do;
  switch(action){
    case "theme": toggleTheme(); break;
    case "new": case "edit": case "revise": edit(action);break;
    case "close": el.closest("dialog").close();break;
    case "sample": if(demo)fill(demo);else $("error").textContent="Example unavailable.";break;
    case "help":
      $("math").textContent=current?.possible ?
        `(${current.totals.required.found} × 2 + ${current.totals.preferred.found}) ÷ ${current.possible} = ${score(current)}` :
        "Example: 7 required and 2 preferred hits earn 16 points.";
      $("help").showModal();break;
    case "tab": tab=el.dataset.tab;renderPanel();break;
    case "filter": tab="skills";search="";filter=el.dataset.filter;renderPanel();break;
    case "locate": {
      closeChat();
      tab="skills";search="";filter="all";renderPanel();
      const row=$("row-"+el.dataset.index);row.open=true;row.scrollIntoView({block:"center"});break;
    }
    case "pdf": savePdf(el);break;
    case "chat": openChat();break;
    case "hideChat": closeChat();break;
    case "resetChat": resetChat();break;
    case "stop": activeChat?.abort();break;
    case "idea": ask(el.textContent); break;
    case "askSkill": openChat();ask("How can I improve my evidence for "+current.skills[el.dataset.index].skill+"?");break;
    case "copyDraft": copyDraft(current.review.edits[el.dataset.index].draft);break;
    case "export": exportReport();break;
    case "swap": [current,previous]=[previous,current];resetView("compare"); break;
    case "clear":
      ++generation;current=null;previous=null;fill(null);resetChat();closeChat();
      document.title="Matchlens · Resume matcher";
      $("main").innerHTML=`<div class="panel empty"><h1>Ready for a new job?</h1><p>This session has been cleared.</p>
        <button class="primary" data-do="new">New analysis ${icon("right")}</button></div>`;
      window.scrollTo(0,0);break;
  }
});
async function boot(){
  const id=generation;
  try{
    available=await request("/api/models").catch(()=>({}));
    demo=await request("/assets/demo.json");
    const report=await match({...demo,sample:true});
    if(id===generation){current=report;resetView();}
  } catch(e){
    if(id===generation)$("main").innerHTML=`<div class="panel empty"><h2>Unable to load the example</h2><p>${esc(e.message)}</p>
      <button class="primary" data-do="new">New analysis</button></div>`;
  }
}


function reviewRows(c){
  const r=c.review;
  return `<div class="intro"><h3>Resume review</h3><p>${r.words} words · ${r.bullets} bullet lines · ${r.quantified} lines with measurable details</p>
    These checks use extracted text. Inspect columns, spacing and fonts in the original file.</div>
    <div class="checkGrid">${r.checks.map(x=>`<div class="reviewItem">
      <div class="${x.ok?"ok":"attention"}">${icon(x.ok?"check":"edit")} ${esc(x.title)}</div><p>${esc(x.detail)}</p></div>`).join("")}</div>
    <div class="intro"><h3>Improve your bullets</h3><p>Use these as starting points. Replace every bracket with a fact you can defend.</p>
    <button class="link" data-do="revise">Try a revision ${icon("right")}</button></div>
    ${r.edits.map((x,i)=>`<article class="requirement">
      <div class="meta"><strong>${esc(x.reason)}</strong><button class="link" data-do="copyDraft" data-index="${i}">Copy draft</button></div>
      <p>${esc(x.original)}</p><blockquote class="draft">${esc(x.draft)}</blockquote>
    </article>`).join("") || '<p class="empty">No automatic edits for these lines. Ask Matchlens for a review.</p>'}`;
}
function trackingRows(c){
  const rows=c.tracking;
  return `<div class="intro"><h3>${rows.length ? rows.filter(x=>x.status!=="missing").length+" of "+rows.length+" extra terms found":"Track extra skills"}</h3>
    <p>These terms are separate from the job score. Adding a term never changes the weight of a requirement.</p>
    <button class="link" data-do="edit">Edit tracking list ${icon("right")}</button></div>
    ${rows.map(s=>`<article class="requirement"><div class="trackHead"><b>${esc(s.skill)}</b>${label(s.status)}</div>
      ${s.evidence?`<blockquote>${excerpt(s)}</blockquote>`:""}</article>`).join("")}`;
}
async function copyDraft(text){
  try{await navigator.clipboard.writeText(text);notify("Draft copied. Replace any brackets before using it.");}
  catch{notify("Select the draft text and use Ctrl+C to copy.");}
}
function payload(){
  return {input:current?{resume:current.resume,job:current.job,title:current.title,extra:current.extra,local_ai:!!current.model}:null,
    previous:previous?.resume||""};
}
async function savePdf(el){
  el.disabled=true;
  const title=el.innerHTML, report=current;
  el.textContent="Preparing…";
  try{
    const r=await fetch("/api/pdf",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload())});
    if(!r.ok)throw new Error("Could not make the PDF. Try exporting TXT.");
    const blob=await r.blob();
    if(report!==current)return;
    const link=document.createElement("a"),url=URL.createObjectURL(blob);
    link.href=url;link.download="matchlens-report.pdf";document.body.append(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
    notify("PDF exported. Check the excerpts before sharing.");
  }catch(e){notify(e.message);}
  finally{el.disabled=false;el.innerHTML=title;}
}

let available={}, recent=[], activeChat=null;
function chatBusy(on){
  $("sendChat").hidden=on;
  $("stopChat").hidden=!on;
  $("ideas").hidden=on;
  $("chatStatus").textContent=on?"Working on your question…":available.chat?"Local AI · "+available.chat:"Guided · on this computer";
}
function bubble(role,text){
  const parent=document.createElement("div");
  parent.className="turn "+role;
  const body=document.createElement("div");
  body.className="bubble";
  body.textContent=text;
  parent.append(body);$("chatLog").append(parent);
  return {parent,body};
}
function scrollChat(){ $("chatLog").scrollTop=$("chatLog").scrollHeight; }
function resetChat(){
  activeChat?.abort();activeChat=null;recent=[];
  $("chatLog").replaceChildren();$("question").value="";chatBusy(false);
  $("chatTitle").textContent=current?(current.sample?"Example · ":"")+(current.title||"Your resume")+" · "+score(current):"No active report";
  const greeting=current?.sample?"You’re viewing the sample report. Choose New analysis to review your own resume.":
    current?"I’m looking at your current report. Ask me about a gap or an example from your resume.":"Start a new analysis to get personalized advice.";
  bubble("assistant","Hello! What can I help you with?\n\n"+greeting);
  const prompts=previous?["Compare my drafts","What skills should I learn?","Rewrite a bullet"]:
    ["Where should I improve?","What skills should I learn?","Explain my score","Rewrite a bullet"];
  $("ideas").innerHTML=prompts.map(p=>`<button data-do="idea">${esc(p)}</button>`).join("");
}
function openChat(){
  $("coachPane").hidden=false;$("launchChat").hidden=true;
  $("launchChat").setAttribute("aria-expanded","true");
  $("question").focus();scrollChat();
}
function closeChat(){
  const wasOpen=!$("coachPane").hidden;
  $("coachPane").hidden=true;$("launchChat").hidden=false;
  $("launchChat").setAttribute("aria-expanded","false");
  if(wasOpen)$("launchChat").focus({preventScroll:true});
}
async function ask(raw){
  const question=raw.trim();
  if(!question || activeChat)return;
  const requestID=new AbortController();
  activeChat=requestID;
  chatBusy(true);$("question").value="";
  bubble("user",question);
  const {parent,body}=bubble("assistant","Thinking…");body.className="bubble waiting";scrollChat();
  let answer="",modeName="",refs=[],done=false;
  try{
    const response=await fetch("/api/chat",{
      method:"POST",signal:requestID.signal,headers:{"Content-Type":"application/json"},
      body:JSON.stringify({...payload(),question,history:recent,use_ai:!!available.chat})
    });
    if(!response.ok)throw Error((await response.json()).detail||"Please try again.");
    const reader=response.body.getReader(),decoder=new TextDecoder();
    let pending="";
    while(true){
      const next=await reader.read();
      if(activeChat!==requestID)return;
      pending+=decoder.decode(next.value,{stream:!next.done});
      const lines=pending.split("\n"); pending=lines.pop();
      for(const line of lines){
        if(!line.trim())continue;
        const part=JSON.parse(line);
        if(part.mode){modeName=part.mode;refs=part.refs||[];}
        if(part.replace)answer="";
        if(part.delta){
          answer+=part.delta;
          const log=$("chatLog"),nearEnd=log.scrollHeight-log.clientHeight-log.scrollTop<95;
          body.className="bubble";body.textContent=answer;
          if(nearEnd)scrollChat();
        }
        if(part.done)done=true;
      }
      if(next.done)break;
    }
    if(!done||!answer)throw Error("The response was interrupted. Try again.");
    const footer=document.createElement("div");
    footer.className="turnInfo";
    footer.textContent=modeName;
    parent.append(footer);
    for(const skill of refs){
      const idx=current?.skills.findIndex(s=>s.skill===skill);
      if(idx>=0){
        const btn=document.createElement("button");
        btn.textContent=skill+" ↗";btn.dataset.do="locate";btn.dataset.index=String(idx);
        footer.append(btn);
      }
    }
    recent=[...recent,{role:"user",content:question},{role:"assistant",content:answer.slice(0,4400)}].slice(-8);
  }catch(e){
    body.className="bubble";
    body.textContent=e.name==="AbortError"?"Stopped.":e.message+" Check the VS Code terminal if the server is offline.";
  }finally{
    if(activeChat===requestID){
      activeChat=null;chatBusy(false);
      scrollChat();
      if(!$("coachPane").hidden)$("question").focus({preventScroll:true});
    }
  }
}
$("chatForm").onsubmit=e=>{e.preventDefault();return ask($("question").value);};
$("question").onkeydown=e=>{
  if(e.key==="Enter"&&!e.shiftKey&&!e.isComposing){e.preventDefault();ask($("question").value);}
};
document.addEventListener("keydown",e=>{
  if(e.key==="Escape"&&!$("help").open&&!$("editor").open&&!$("coachPane").hidden)closeChat();
});
resetChat();
boot();

