"""Plain text and offline interactive reports for Context Diff."""

from __future__ import annotations

import json


def terminal(report: dict, top: int = 12) -> str:
    base, head = report["base"], report["head"]
    lines = [
        f"CONTEXT DIFF  {base['commit'][:8]} → {head['commit'][:8]}  ·  {report['profile']}",
        f"{base['tokens']:,} → {head['tokens']:,} tokens ({report['delta']:+,})  ·  {report['tokenizer']}",
        f"Content / paths {report['content_delta']:+,}  ·  Scope {report['scope_delta']:+,}",
    ]
    if report["threshold"] is not None:
        lines.append(
            f"Growth budget: {report['threshold']:,}  ·  "
            + ("OVER" if report["delta"] > report["threshold"] else "within")
        )
    for rule in report.get("budget_rules", ()):
        limits = []
        for key, label in (("max_growth", "growth"), ("max_tokens", "head")):
            if rule[key] is not None:
                limits.append(f"{label} ≤ {rule[key]:,}" + (" (exceeded)" if key in rule["violated"] else ""))
        verdict = "OVER" if rule["violated"] else "within"
        lines.append(
            f"Budget {json.dumps(rule['path'])}: {rule['base_tokens']:,} → {rule['head_tokens']:,} "
            f"({rule['delta']:+,}) · {verdict} · " + ", ".join(limits)
        )
    for row in report["changes"][:top]:
        label = json.dumps(row["path"], ensure_ascii=True)
        lines.append(f"{row['delta']:+10,}  {row['kind']:<8}  {label}")
        for stage in ("before", "after"):
            rule = (row[stage] or {}).get("rule")
            if rule:
                lines.append(
                    f"  {stage}: {json.dumps(rule['file'])}:{rule['line']} {json.dumps(rule['pattern'])}"
                )
    missing = sum(len(report["coverage"][key]) for key in ("base_manifest_missing", "head_manifest_missing"))
    lines.append(
        f"Coverage: {base['counted_files']:,} → {head['counted_files']:,} files counted."
        f" {missing:,} manifest paths missing. Modeled context, not prompt usage."
    )
    return "\n".join(lines)


def html(report: dict, title: str = "Context Diff") -> str:
    # The report is data rather than executable JavaScript. Escape raw HTML delimiters
    # so filenames and ignore patterns cannot terminate the JSON script element.
    report_json = (
        json.dumps(dict(report, title=title), separators=(",", ":"))
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )
    return PAGE.replace("__CONTEXT_DIFF_DATA__", report_json, 1)


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Context Diff · repoweight</title>
<style>
:root{color-scheme:dark;--bg:#10151a;--panel:#171f26;--line:#32414b;--muted:#a9b9bf;--ink:#f2f7f4;--lime:#d9f68e;--add:#ffac91;--cut:#79d9ce;--mono:ui-monospace,Consolas,monospace}
*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 88% 0%,#26352f 0,transparent 45%),var(--bg);color:var(--ink);font:15px/1.55 system-ui,sans-serif}main{width:min(1120px,100% - 36px);margin:auto}header{padding:64px 0 30px}.eyebrow,.caps{font:12px/1.5 var(--mono);text-transform:uppercase;letter-spacing:.12em;color:var(--lime)}h1{font-size:clamp(2.8rem,8vw,6.4rem);line-height:.93;letter-spacing:-.085em;margin:13px 0 17px}h2{font-size:1.1rem;margin:0 0 12px}p{color:var(--muted);margin:0 0 15px}code,output{font-family:var(--mono);overflow-wrap:anywhere}
.summary{display:grid;grid-template-columns:1.45fr repeat(3,1fr);border:1px solid var(--line);border-radius:16px;overflow:hidden}.metric{padding:16px 20px;background:#172027;border-right:1px solid var(--line);min-width:0}.metric:last-child{border:0}.metric strong{display:block;font:650 clamp(1.05rem,3vw,2.05rem)/1.2 var(--mono);margin:7px 0 5px}.metric small{color:var(--muted)}.metric:first-child{background:var(--lime);color:#182216}.metric:first-child small,.metric:first-child .caps{color:#324121}.context{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;margin:14px 0 24px;color:var(--muted);font-size:.85rem}
.workspace{display:grid;grid-template-columns:minmax(0,1.6fr) minmax(0,1fr);gap:14px}.panel{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:16px;min-width:0}.controls{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}input,select,button{font:inherit;color:inherit;background:#10181d;border:1px solid #506673;border-radius:7px;padding:7px 10px}input{flex:1;min-width:120px}button{cursor:pointer}:focus-visible{outline:2px solid var(--lime);outline-offset:2px}.row{width:100%;margin-top:5px;text-align:left;display:grid;grid-template-columns:minmax(0,1.2fr) minmax(62px,.65fr) 77px;gap:8px;align-items:center}.row:hover,.row[aria-pressed=true]{background:#293837;border-color:#849d75}.row code{grid-area:path;white-space:normal;overflow-wrap:anywhere;min-width:0;font-size:12px}.row b{grid-area:delta;text-align:right;font:12px var(--mono)}.row{grid-template-areas:"path bar delta"}.row .track{grid-area:bar}.track{position:relative;height:12px;border-radius:3px;background:linear-gradient(90deg,#243132 49%,#63818a 49%,#63818a 51%,#332b2b 51%)}.bar{position:absolute;height:100%;width:var(--size);display:block;background:var(--add);left:50%;border-radius:2px}.bar.cut{background:var(--cut);left:auto;right:50%}.growth{color:var(--add)}.cut{color:var(--cut)}.status{font-size:.86rem;color:var(--muted);margin:9px 0 0}.detail-grid{display:grid;grid-template-columns:1fr 1fr;gap:8px}.detail-grid section{padding:10px;border:1px solid var(--line);border-radius:9px;min-width:0}.detail-grid p{font-size:.83rem;margin:8px 0 0;overflow-wrap:anywhere}#chosen{margin-top:5px;overflow-wrap:anywhere}.tag{display:inline-block;margin:0 0 9px;padding:4px 9px;border:1px solid #82795a;border-radius:6px;background:#2c2920;color:#f2d998;font:12px var(--mono)}.tag[hidden]{display:none}#reason{color:var(--ink);overflow-wrap:anywhere}#evidence{position:sticky;top:12px;align-self:start}footer{margin:25px 0 40px;color:var(--muted);font-size:.85rem}summary{cursor:pointer}a{color:var(--lime)}
@media(max-width:740px){header{padding-top:36px}.summary{grid-template-columns:1fr 1fr}.metric{border-bottom:1px solid var(--line)}.workspace{grid-template-columns:1fr}#evidence{position:static;grid-row:1}.row{min-height:40px}.metric{padding:12px}}@media(max-width:480px){.row{grid-template-columns:minmax(0,1fr) auto;grid-template-areas:"path delta" "bar bar";gap:5px 10px}.row code{font-size:13px}.row .track{height:8px}.detail-grid{grid-template-columns:minmax(0,1fr)}.panel{padding:13px}}@media(prefers-reduced-motion:no-preference){.row{transition:background .12s}}
</style></head><body><main>
<header><div class="eyebrow">REPOWEIGHT / CONTEXT LAB</div><h1>Context Diff</h1>
<p>What changed in the files available to your agent, and why.</p></header>
<div class="summary" id="summary" aria-label="Context comparison totals"></div>
<div class="context"><code id="pair"></code><span id="method"></span><span id="budget"></span></div>
<section id="policy" class="panel" style="margin-bottom:14px" hidden><h2>Path budgets</h2><ul id="policy-rows"></ul></section>
<div class="workspace"><section class="panel"><h2>Change map</h2>
<div class="controls"><input id="search" type="search" aria-label="Filter file paths" placeholder="Filter file paths">
<select id="mode" aria-label="Filter change type"><option value="all">All changes</option><option value="growth">Growth</option><option value="cuts">Reductions</option><option value="scope">Scope changes</option></select></div>
<div id="rows" aria-label="Files with changed context"></div><div class="status" id="status" role="status"></div>
<button id="more" type="button" hidden>Show 80 more</button></section>
<section class="panel" id="evidence" aria-label="Selected file details" tabindex="-1"><div class="caps">File evidence</div><h2 id="chosen"></h2><span id="classification" class="tag" hidden></span><p id="reason"></p><p id="explain"></p><div id="sides" class="detail-grid"></div></section></div>
<footer><details><summary>Coverage and counting method</summary><p id="coverage"></p></details></footer>
<noscript>This offline report needs JavaScript for filtering. Use the JSON or terminal output for a script-free view.</noscript>
<script id="metrics" type="application/json">__CONTEXT_DIFF_DATA__</script>
<script>
'use strict';
const data = JSON.parse(document.getElementById('metrics').textContent);
const byId = id => document.getElementById(id);
const fmt = n => new Intl.NumberFormat('en-US').format(n);
const signed = n => (n>0?'+':n<0?'−':'') + fmt(Math.abs(n));
const make = (tag, text, cls) => {
  const elem = document.createElement(tag);
  if (text !== undefined) elem.textContent = text;
  if (cls) elem.className = cls;
  return elem;
};
for(const [name,value,note] of [
  ['Net change',signed(data.delta),'counted tokens'],
  ['Base → head',fmt(data.base.tokens)+' → '+fmt(data.head.tokens),'total visible corpus'],
  ['File changes',signed(data.content_delta),'content, adds and removals'],
  ['Scope changes',signed(data.scope_delta),'rules and manifests']
]){
  const box=make('div',undefined,'metric');
  box.append(make('span',name,'caps'),make('strong',value),make('small',note));byId('summary').append(box);
}
byId('pair').textContent=data.title+' · '+data.base.commit.slice(0,8)+' → '+data.head.commit.slice(0,8);
byId('method').textContent=data.profile+' profile / '+data.tokenizer;
if(data.threshold!==null) byId('budget').textContent=(data.delta>data.threshold?'Over':'Within')+' growth budget: '+fmt(data.threshold);
const budgets = data.budget_rules ?? [];
if (budgets.length) {
  byId('policy').hidden = false;
  for (const rule of budgets) {
    const parts = [['max_growth','growth'],['max_tokens','head']].filter(([key])=>rule[key]!==null)
      .map(([key,label])=>label+' ≤ '+fmt(rule[key])+(rule.violated.includes(key)?' (exceeded)':''));
    const line = make('li');
    line.append(make('code',rule.path),document.createTextNode(
      ': '+fmt(rule.base_tokens)+' → '+fmt(rule.head_tokens)+' ('+signed(rule.delta)+') · '
      +(rule.violated.length?'OVER':'within')+' · '+parts.join(', ')));
    byId('policy-rows').append(line);
  }
}
const exclusions = obj => Object.entries(obj).map(([k,v])=>k+': '+fmt(v)).join(', ') || 'none';
byId('coverage').textContent=fmt(data.base.counted_files)+' → '+fmt(data.head.counted_files)
  +' text files counted. Unmeasured in scope: base '+exclusions(data.base.unmeasured_in_scope)
  +'; head '+exclusions(data.head.unmeasured_in_scope)+'. Missing manifest paths: '
  +fmt(data.coverage.base_manifest_missing.length)+' → '+fmt(data.coverage.head_manifest_missing.length)
  +'. Per-file counts, not billed API tokens or a prediction of what an agent will load.';
const rows=byId('rows');
const scale=data.changes.reduce((max,r)=>Math.max(max,Math.abs(r.delta)),1);
const media=matchMedia('(max-width:740px)');
let selected=-1,limit=80;
function why(row){
  const old=row.before, next=row.after;
  const subject=(next??old)?.noise_reason==='lockfile'?'The dependency lockfile':'This file';
  const rule=next?.rule??old?.rule;
  const ruleRef=rule?' ('+rule.file+':'+rule.line+')':'';
  const was=old?.scope==='included', is=next?.scope==='included';
  const byteChange=old&&next?next.bytes-old.bytes:0;
  const sizeClue=byteChange?' by '+fmt(Math.abs(byteChange))+' bytes':'';
  const changed=old&&next&&old.oid!==next.oid;
  const weight=old&&next?next.tokens-old.tokens:0;
  const content=byteChange>0?'grew'+sizeClue:byteChange<0?'shrunk'+sizeClue:
    weight!==0?'changed without changing byte size':'changed without changing the token count';
  if(!old)return subject+' was added'+(!is?' outside the measured scope.':next.skip?' but is not measured.':' to the measured scope.');
  if(!next)return subject+' was removed'+(!was?' from outside the measured scope.':' from the measured scope.');
  let details=[];
  if(row.kind==='rename')details.push('Moved from '+old.path+' to '+next.path+'.');
  if(was!==is){
    const cause=rule?' because its ignore rule changed or matched a different path'+ruleRef:
      ' because its manifest membership changed';
    details.push(subject+(is?' entered':' left')+' the measured scope'+cause+'.');
  }
  if(old.skip!==next.skip)details.push('Measurement changed: '+(old.skip??'counted as text')+' → '+(next.skip??'counted as text')+'.');
  if(changed)details.push(subject+' '+content+'.');
  if(!details.length&&old.rule?.pattern!==next.rule?.pattern)details.push('Matched ignore pattern changed'+ruleRef+'; it is still outside the measured scope.');
  return details.join(' ')||'No change to the measured context for this path.';
}
function show(idx,move=false){
  const row=data.changes[idx];
  selected=idx;
  for(const button of rows.querySelectorAll('button')) button.setAttribute('aria-pressed',Number(button.dataset.index)===idx);
  byId('chosen').textContent=row?row.path:'No matching files';
  const file=row?.after??row?.before;
  const label=byId('classification');
  label.hidden=!file;
  label.textContent=file?(file.category==='noise'?'Noise'+(file.noise_reason?' · '+file.noise_reason:''):file.category):'';
  byId('reason').textContent=row?why(row):'';
  byId('explain').textContent=row?row.kind+' · '+signed(row.delta)+' tokens ('+signed(row.content_delta)
    +' content / '+signed(row.scope_delta)+' scope)':'Change the filter to inspect another file.';
  byId('sides').replaceChildren();
  if(!row)return;
  for(const [label,file] of [['Base',row.before],['Head',row.after]]){
    const side=make('section');side.append(make('div',label,'caps'));
    if(!file)side.append(make('p','File absent'));
    else{
      side.append(make('p',file.path),make('p',fmt(file.counted_tokens)+' counted / '+fmt(file.tokens)+' measured'),
        make('p',file.scope+(file.skip?' · '+file.skip:'')));
      if(file.rule)side.append(make('p','Ignored by '+file.rule.file+':'+file.rule.line+'  '+file.rule.pattern));
    }
    byId('sides').append(side);
  }
  if(move&&media.matches)byId('evidence').focus();
}
function render(){
  const query=byId('search').value.toLowerCase(),kind=byId('mode').value;
  const all=data.changes.map((r,i)=>[r,i]).filter(([r])=>
    [r.path,r.before?.path,r.before?.rule?.file,r.after?.rule?.file].some(x=>x?.toLowerCase().includes(query)) &&
    (kind==='all'||kind==='growth'&&r.delta>0||kind==='cuts'&&r.delta<0||kind==='scope'&&r.scope_delta!==0));
  rows.replaceChildren();
  const visible=all.slice(0,limit);
  if(!visible.some(([,i])=>i===selected))selected=visible[0]?.[1]??-1;
  for(const [row,i] of visible){
    const c=row.delta<0?'cut':'growth',button=make('button',undefined,'row');
    button.type='button';button.dataset.index=i;button.setAttribute('aria-pressed',i===selected);
    const path=make('code',row.path);path.title=row.path;
    const track=make('span',undefined,'track'),bar=make('span',undefined,'bar '+c);
    bar.style.setProperty('--size',String(row.delta?Math.max(1.5,50*Math.abs(row.delta)/scale):0)+'%');
    track.setAttribute('aria-hidden','true');track.append(bar);
    button.append(path,track,make('b',signed(row.delta),c));button.addEventListener('click',()=>show(i,true));rows.append(button);
  }
  byId('status').textContent=fmt(visible.length)+' of '+fmt(all.length)+' changes';
  byId('more').hidden=all.length<=limit;show(selected);
}
for(const [id,event] of [['search','input'],['mode','change']]){
  byId(id).addEventListener(event,()=>{limit=80;render();});
}
byId('more').addEventListener('click',()=>{const next=limit;limit+=80;render();rows.children[next]?.focus();});
render();
</script></main></body></html>
"""
