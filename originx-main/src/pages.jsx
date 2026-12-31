import {useState,useRef,useEffect} from 'react';
import {Ring,Verdict,Viz,say} from './ui';
import {Lock,UploadCloud,Image as ImageIcon,Film,Music,FileText,ShieldCheck,Sparkles,CheckCircle2,AlertTriangle} from 'lucide-react';
import {Link,useNavigate,useParams,useSearchParams} from 'react-router-dom';
import {jsPDF} from 'jspdf';
import {MODULES,analyse,consentStatus} from './data';
import {api,getSession} from './api';

const C={
 GO:'var(--go)',FLAG:'var(--flag)',BLOCK:'var(--block)',
 Pass:'var(--go)',Warn:'var(--flag)',Fail:'var(--block)',
 Active:'var(--go)',Expired:'var(--flag)',Revoked:'var(--block)',
 completed:'var(--go)',partial:'var(--flag)',unavailable:'var(--flag)',failed:'var(--block)',not_applicable:'var(--mute)',queued:'var(--mute)',running:'var(--blue)',
};
const Tag=({v})=><b style={{color:C[v]||'var(--ink)'}}>● {v}</b>;
const H=({t,children})=><div className="flex flex-wrap gap-3 justify-between items-center mb-5"><h1 className="text-3xl font-bold">{t}</h1>{children}</div>;
const Empty=({t})=><p className="card text-(--mute)">{t}</p>;
const List=({rows})=>rows.length?<div className="card divide-y divide-(--line)">{rows.map(r=><Link key={r.id} to={'/reports/'+r.id} className="flex justify-between gap-3 py-2"><span className="truncate">{r.name} <small className="text-(--mute)">{r.id} · {String(r.date).slice(0,10)}</small></span><Tag v={r.verdict}/></Link>)}</div>:<Empty t="No analyses match. Upload a file or clear the filters."/>;

const BACKEND_MODULES=[
 ['generator_family','Generator family'],
 ['metadata_forensics','Metadata contradiction'],
 ['partial_synthesis','Partial synthesis'],
 ['rights_radar','Rights radar'],
 ['identity_consent','Identity consent'],
 ['memorisation_probe','Memorisation probe'],
 ['policy_compliance','Policy compliance'],
 ['red_team_robustness','Red-team robustness'],
];

export function Upload({setReports,media,notify,mode='demo'}){
 const [f,setF]=useState(null),[p,setP]=useState(0),[uploadPct,setUploadPct]=useState(0),[busy,setBusy]=useState(false),[drag,setDrag]=useState(false),[err,setErr]=useState(''),input=useRef(),nav=useNavigate();
 const [region,setRegion]=useState('india'),[creator,setCreator]=useState(''),[aiTool,setAiTool]=useState(''),[aiDisclosed,setAiDisclosed]=useState(false),[usage,setUsage]=useState('');
 const [liveJob,setLiveJob]=useState(null),[liveMods,setLiveMods]=useState({});
 const [res,setRes]=useState(null),timer=useRef();

 useEffect(()=>()=>{clearInterval(timer.current);clearTimeout(timer.current)},[]);

 const pick=x=>{
  if(!x)return;
  if(x.size>50e6)return setErr('Choose a file under 50 MB.');
  if(!/^(image|video|audio|text)\/|pdf|word|document/.test(x.type)&&!/\.(png|jpe?g|webp|gif|mp4|mov|webm|wav|mp3|ogg|pdf|docx?|txt)$/i.test(x.name))
   return setErr('Use an image, video, audio or document file.');
  setErr('');setP(0);setUploadPct(0);setLiveJob(null);setLiveMods({});
  setF({file:x,url:URL.createObjectURL(x)});
 };

 const run=async()=>{
  setBusy(true);setRes(null);setP(0);setErr('');setUploadPct(0);
  if(mode==='live'){
   try{
    const asset=await api.assets.upload(f.file,pct=>setUploadPct(pct));
    setUploadPct(100);
    const job=await api.analysis.create({
     asset_id:asset.id,
     region,
     declared:{
      creator:creator.trim()||null,
      ai_tool:aiTool.trim()||null,
      ai_disclosed:aiDisclosed,
      usage:usage.trim()||null,
     },
    });
    setLiveJob(job);
    media[job.id]=f.url;
    const started=Date.now();
    const poll=async()=>{
     if(Date.now()-started>90000){
      setBusy(false);
      setErr('Analysis is taking longer than expected. Check its progress in Reports.');
      return;
     }
     try{
      const st=await api.analysis.status(job.id);
      setLiveJob(j=>({...j,...st}));
      setLiveMods(st.modules||{});
      const doneCount=Object.values(st.modules||{}).filter(s=>s&&s!=='queued'&&s!=='running').length;
      setP(doneCount);
      if(st.status==='completed'){
       notify(`Analysis completed: ${f.file.name}`);
       nav('/reports/'+job.id);
       return;
      }
      if(st.status==='failed'){
       setBusy(false);
       setErr(st.error||'Analysis job failed.');
       return;
      }
      timer.current=setTimeout(poll,800);
     }catch(e){
      setBusy(false);
      setErr(e.message||'Lost connection while polling analysis status.');
     }
    };
    timer.current=setTimeout(poll,600);
   }catch(e){
    setBusy(false);
    setErr(e.message||'Upload or analysis creation failed.');
   }
   return;
  }

  try{
   const h=await crypto.subtle.digest('SHA-256',await f.file.arrayBuffer());
   const hash=[...new Uint8Array(h)].map(b=>b.toString(16).padStart(2,'0')).join('');
   const r=analyse(f.file.name,hash,f.file.type);
   setRes(r);let i=0;
   timer.current=setInterval(()=>{
    setP(++i);
    if(i>9){clearInterval(timer.current);media[r.id]=f.url;setReports(a=>[r,...a]);notify(`${r.verdict}: ${r.name}`);nav('/reports/'+r.id)}
   },600);
  }catch{setBusy(false);setErr('The file could not be read. Choose it again.')}
 };

 const formats=[['Images','JPG, PNG, WebP',ImageIcon,'#fc7444'],['Video','MP4, MOV, WebM',Film,'#2bb5a5'],['Audio','WAV, MP3, OGG',Music,'#7c9cff'],['Documents','PDF, DOCX, TXT',FileText,'#c792ff']];
 const howTo=[['Select or drop a file','Drag a file onto the upload box above or click Browse files to choose from your device.'],['Verify your preview','Confirm the file preview, format, and size look right—use Replace or Remove to swap it.'],['Run the analysis','Click Analyse media to hash the file and run the 8-module verification scan.'],['View your report','You will be taken straight to the report page to inspect findings, evidence, and reviews.']];
 const rules=[['Maximum size','50 MB per upload. Larger files will be rejected before analysis.'],['Accepted types','Images, video, audio, or documents (PDF, DOC/DOCX, TXT).'],['Preserve metadata','Upload uncropped, original exports when possible so EXIF/container data stays intact.'],['Real backend & privacy',mode==='live'?'Connected to OriginX FastAPI backend for genuine ingestion and OPA policy evaluation.':'Offline preview mode: results are locally simulated until signed in to the backend.']];

 return <><H t="Upload media"><span className="inline-flex items-center gap-2 rounded-full border border-(--line) bg-(--panel) px-3.5 py-1.5 text-sm text-(--mute)"><Sparkles size={15} className="text-[#fc7444]"/>Max 50 MB · Images, Video, Audio & Docs</span></H>{err&&<p role="alert" className="card mb-3 text-(--block)">{err}</p>}
 <input ref={input} type="file" hidden accept="image/*,video/*,audio/*,.pdf,.doc,.docx,.txt" onChange={e=>{pick(e.target.files[0]);e.target.value=''}}/>
 {!f?<div className="space-y-5">
  <button type="button" className={'card relative w-full overflow-hidden border-2 border-dashed py-14 px-6 text-center cursor-pointer transition-all duration-300 '+(drag?'scale-[1.01] border-[#fc7444]! shadow-[0_0_40px_#fc744433]':'hover:border-[#fc7444]/60')} onClick={()=>input.current.click()} onDragEnter={e=>{e.preventDefault();setDrag(true)}} onDragOver={e=>{e.preventDefault();setDrag(true)}} onDragLeave={()=>setDrag(false)} onDrop={e=>{e.preventDefault();setDrag(false);pick(e.dataTransfer.files[0])}}>
   <div className="pointer-events-none absolute -top-20 -left-16 h-56 w-56 rounded-full bg-[#2bb5a5]/20 blur-3xl"/>
   <div className="pointer-events-none absolute -bottom-20 -right-16 h-56 w-56 rounded-full bg-[#fc7444]/20 blur-3xl"/>
   <div className="relative z-10 mx-auto max-w-xl space-y-5">
    <div className="flex items-center justify-center gap-3">
     <span className="hidden sm:grid h-10 w-10 place-items-center rounded-2xl border border-(--line) bg-(--bg)/80 text-[#2bb5a5] -rotate-6"><ImageIcon size={18}/></span>
     <span className="grid h-20 w-20 place-items-center rounded-3xl bg-gradient-to-br from-[#fc7444] to-[#2bb5a5] text-white shadow-lg shadow-[#fc7444]/25"><UploadCloud size={36}/></span>
     <span className="hidden sm:grid h-10 w-10 place-items-center rounded-2xl border border-(--line) bg-(--bg)/80 text-[#fc7444] rotate-6"><Film size={18}/></span>
    </div>
    <div>
     <h2 className="display text-2xl sm:text-3xl font-bold">{drag?'Release to load your media':'Drop media to verify authenticity'}</h2>
     <p className="mt-1.5 text-(--mute)">Drag & drop an image, video, audio track, or document here, or click anywhere to browse.</p>
    </div>
    <div className="flex flex-wrap items-center justify-center gap-2 pt-1">
     <span className="btn inline-flex items-center gap-2">Browse files</span>
     <span className="rounded-full border border-(--line) bg-(--bg)/70 px-3 py-1.5 text-xs text-(--mute)">Max 50 MB</span>
    </div>
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 pt-3 text-left">
     {formats.map(([label,exts,Icon,col])=><div key={label} className="flex items-center gap-2.5 rounded-2xl border border-(--line) bg-(--bg)/70 px-3 py-2.5">
      <span className="grid h-8 w-8 shrink-0 place-items-center rounded-xl" style={{background:`color-mix(in srgb, ${col} 18%, transparent)`,color:col}}><Icon size={16}/></span>
      <div className="min-w-0"><div className="text-sm font-semibold leading-tight">{label}</div><div className="truncate text-xs text-(--mute)">{exts}</div></div>
     </div>)}
    </div>
   </div>
  </button>

  <div className="grid lg:grid-cols-2 gap-4">
   <div className="card space-y-3">
    <div className="flex items-center justify-between gap-2">
     <h2 className="font-bold text-lg">How to upload</h2>
     <span className="text-xs font-semibold uppercase tracking-wider text-[#fc7444]">4 quick steps</span>
    </div>
    <ol className="space-y-2.5">
     {howTo.map(([title,desc],idx)=><li key={title} className="flex items-start gap-3 rounded-2xl border border-(--line) bg-(--bg)/60 p-3">
      <span className="grid h-7 w-7 shrink-0 place-items-center rounded-xl text-xs font-bold text-white" style={{background:idx%2?'#2bb5a5':'#fc7444'}}>{idx+1}</span>
      <div><div className="text-sm font-semibold">{title}</div><p className="text-xs text-(--mute) mt-0.5">{desc}</p></div>
     </li>)}
    </ol>
   </div>

   <div className="card space-y-3">
    <div className="flex items-center justify-between gap-2">
     <h2 className="font-bold text-lg">Upload requirements</h2>
     <span className="inline-flex items-center gap-1.5 text-xs text-(--mute)"><ShieldCheck size={14} className="text-[#2bb5a5]"/>{mode==='live'?'Backend ready':'Local preview'}</span>
    </div>
    <ul className="space-y-2.5">
     {rules.map(([title,desc])=><li key={title} className="flex items-start gap-3 rounded-2xl border border-(--line) bg-(--bg)/60 p-3">
      <CheckCircle2 size={18} className="mt-0.5 shrink-0 text-[#2bb5a5]"/>
      <div><div className="text-sm font-semibold">{title}</div><p className="text-xs text-(--mute) mt-0.5">{desc}</p></div>
     </li>)}
    </ul>
   </div>
  </div>
 </div>:
 <div className="card space-y-4">
  <div className={busy?'scan':''}><Preview type={f.file.type} url={f.url} name={f.file.name}/></div>
  <p>{f.file.name} · {f.file.type||'document'} · {(f.file.size/1024).toFixed(1)} KB</p>
  {!busy&&mode==='live'&&<div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2.5 rounded-2xl border border-(--line) bg-(--bg)/50 p-3">
   <label className="text-xs">Policy region<select className="field mt-1" value={region} onChange={e=>setRegion(e.target.value)}>{['india','eu','us','organisation'].map(r=><option key={r} value={r}>{r.toUpperCase()}</option>)}</select></label>
   <label className="text-xs">Declared creator<input className="field mt-1" placeholder="Optional creator name" value={creator} onChange={e=>setCreator(e.target.value)}/></label>
   <label className="text-xs">AI tool (if used)<input className="field mt-1" placeholder="e.g. None / Midjourney" value={aiTool} onChange={e=>setAiTool(e.target.value)}/></label>
   <label className="text-xs">Intended usage<input className="field mt-1" placeholder="e.g. Ad campaign" value={usage} onChange={e=>setUsage(e.target.value)}/></label>
   <label className="sm:col-span-2 lg:col-span-4 flex items-center gap-2 text-sm"><input type="checkbox" checked={aiDisclosed} onChange={e=>setAiDisclosed(e.target.checked)}/> Synthetic/AI assistance disclosed by uploader</label>
  </div>}
  {busy?(mode==='live'?(
   <div className="space-y-3" aria-live="polite">
    <div>
     <div className="flex justify-between text-xs text-(--mute) mb-1"><span>{liveJob?`Job ${liveJob.id} · ${liveJob.status}`:'Uploading to OriginX backend...'}</span><span>{liveJob?`${liveJob.progress||0}%`:`${uploadPct}%`}</span></div>
     <div className="h-2.5 rounded-full bg-(--line) overflow-hidden"><div className="h-full bg-(--blue) transition-all" style={{width:`${liveJob?(liveJob.progress||15):uploadPct}%`}}/></div>
    </div>
    {liveJob&&<ol className="grid sm:grid-cols-2 lg:grid-cols-4 gap-2">
     {BACKEND_MODULES.map(([k,label])=>{
      const st=liveMods[k]||'queued';
      return <li key={k} className="rounded-xl border p-2.5 text-sm" style={{borderColor:C[st]||'var(--line)'}}><div className="font-semibold">{label}</div><div className="text-xs capitalize" style={{color:C[st]||'var(--mute)'}}>{st.replace('_',' ')}</div></li>;
     })}
    </ol>}
   </div>
  ):(res?<div className="grid md:grid-cols-[240px_1fr] gap-4 items-center" aria-live="polite"><Ring results={res.results} done={p} label={Math.min(p,8)+'/8'}/><ol className="grid sm:grid-cols-2 gap-2">{MODULES.map((m,i)=><li key={m[0]} className={'rounded border p-2 transition-all '+(i===p?'animate-pulse':i>p?'opacity-35':'')} style={{borderColor:i<p?C[res.results[i].status]:'var(--line)',boxShadow:i<p?`0 0 14px color-mix(in srgb, ${C[res.results[i].status]} 40%, transparent)`:''}}>{m[0]}<div>{i<p?res.results[i].status:i===p?'Analysing (simulated)':'Waiting'}</div></li>)}</ol></div>:<p>Hashing file</p>)):
  <div className="flex gap-2 flex-wrap"><button className="btn" onClick={run}>Analyse media</button><button className="ghost" onClick={()=>input.current.click()}>Replace</button><button className="ghost" onClick={()=>setF(null)}>Remove</button></div>}
 </div>}</>}

const Preview=({type,url,name})=>!url?<div className="h-48 grid place-items-center rounded-2xl bg-(--bg) text-(--mute) text-sm">{name} (preview not stored in browser)</div>:type?.startsWith('image')?<img src={url} alt={name} className="max-h-80 mx-auto rounded-xl"/>:type?.startsWith('video')?<video src={url} controls className="max-h-80 w-full rounded-xl"/>:type?.startsWith('audio')?<audio src={url} controls className="w-full"/>:<iframe title={name} src={url} className="w-full h-72 rounded-xl"/>;

export function Report({reports,media,mode='demo',notify}){
 const {id}=useParams(),[tab,setTab]=useState('Overview');
 const [live,setLive]=useState(null),[job,setJob]=useState(null),[asset,setAsset]=useState(null),[evidence,setEvidence]=useState(null),[verifyOut,setVerifyOut]=useState(null),[reviews,setReviews]=useState([]);
 const [loading,setLoading]=useState(mode==='live'),[err,setErr]=useState(''),[revOutcome,setRevOutcome]=useState('approve'),[revComment,setRevComment]=useState(''),[busyAction,setBusyAction]=useState(false);

 const loadLive=async()=>{
  setLoading(true);setErr('');
  try{
   const [j,r,revs]=await Promise.all([api.analysis.get(id),api.analysis.results(id),api.reviews.list().catch(()=>[])]);
   setJob(j);setLive(r);
   if(j?.asset_id){
    api.assets.get(j.asset_id).then(setAsset).catch(()=>{});
   }
   const decId=r?.decision?.id;
   setReviews((revs||[]).filter(rv=>!decId||rv.decision_id===decId));
   api.evidence.get(id).then(setEvidence).catch(()=>setEvidence(null));
  }catch(e){
   setErr(e.message||'Could not load analysis report.');
  }finally{setLoading(false)}
 };

 useEffect(()=>{if(mode==='live'&&id)loadLive()},[mode,id]);

 if(mode==='live'){
  if(loading)return <div className="card text-(--mute)">Loading analysis report...</div>;
  if(err)return <div className="card space-y-2"><p className="text-(--block)">{err}</p><button className="ghost" onClick={loadLive}>Retry</button></div>;
  if(!live)return <Empty t="Report not found."/>;

  const dec=live.decision;
  const mods=live.modules||{};
  const session=getSession();
  const canReview=session?.role==='reviewer'||session?.role==='administrator';
  const canPublish=session?.role==='publisher'||session?.role==='administrator';

  const submitReview=async e=>{
   e.preventDefault();setBusyAction(true);setErr('');
   try{
    await api.reviews.create({analysis_id:id,outcome:revOutcome,comments:revComment});
    setRevComment('');say('Review recorded');notify?.(`Review submitted (${revOutcome})`);
    await loadLive();
   }catch(e2){setErr(e2.message||'Could not submit review.')}finally{setBusyAction(false)}
  };

  const publishNow=async()=>{
   if(!job?.asset_id)return;
   setBusyAction(true);setErr('');
   try{
    await api.provenance.publish(job.asset_id);
    say('Asset published');notify?.('Publication authorised');
    await loadLive();
   }catch(e2){setErr(e2.message||'Publication blocked by gate.')}finally{setBusyAction(false)}
  };

  const verifyEvidence=async()=>{
   setBusyAction(true);
   try{const v=await api.evidence.verify(id);setVerifyOut(v);say(v.signature_valid?'Signature verified':'Signature check failed')}
   catch(e2){setErr(e2.message||'Evidence verification failed.')}finally{setBusyAction(false)}
  };

  const downloadAuthenticated=async fmt=>{
   try{
    const s=getSession();
    const res=await fetch(api.evidence.downloadUrl(id,fmt),{headers:s?.access_token?{Authorization:`Bearer ${s.access_token}`,...(s.org_id?{'X-Organisation-Id':s.org_id}:{})}:{}});
    if(!res.ok)throw new Error(`Download failed (${res.status})`);
    const blob=await res.blob();
    const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=`originx-${id}.${fmt}`;a.click();
   }catch(e2){setErr(e2.message||'Evidence download failed.')}
  };

  return <>
   <H t={asset?.filename||`Analysis ${id.slice(0,8)}`}>
    <div className="flex flex-wrap gap-2">
     <button className="ghost" onClick={()=>downloadAuthenticated('pdf')}>Evidence PDF</button>
     <button className="ghost" onClick={()=>downloadAuthenticated('json')}>Evidence JSON</button>
     <button className="ghost" onClick={()=>downloadAuthenticated('zip')}>Evidence ZIP</button>
    </div>
   </H>
   {dec?(
    <div className="card mb-3 flex flex-wrap justify-between items-center gap-4 border-l-8!" style={{borderColor:C[dec.verdict]}}>
     <div>
      <div className="text-xs uppercase tracking-wider text-(--mute)">Automated Verdict · {job?.region?.toUpperCase()}</div>
      <h2 className="text-3xl font-bold" style={{color:C[dec.verdict]}}>{dec.verdict}</h2>
      <p className="text-sm text-(--mute)">Review: <b>{dec.review_status||'none'}</b> · Publication: <b style={{color:dec.publication_authorized?C.GO:C.BLOCK}}>{dec.publication_authorized?'Authorised':'Not authorised'}</b></p>
      {dec.publication_reason&&<p className="text-xs text-(--mute) mt-1">{dec.publication_reason}</p>}
     </div>
     {canPublish&&<button className="btn" disabled={busyAction||!dec.publication_authorized} onClick={publishNow}>{dec.publication_authorized?'Publish asset':'Publication locked'}</button>}
    </div>
   ):<div className="card mb-3">Job status: <b>{live.status}</b></div>}

   <div className="flex gap-2 mb-3 flex-wrap">{['Overview','Module analysis','Evidence','Review & Publish'].map(t=><button key={t} className={t===tab?'btn':'ghost'} onClick={()=>setTab(t)}>{t}</button>)}</div>

   {tab==='Overview'&&<div className="grid md:grid-cols-2 gap-3">
    <div className="card"><Preview type={asset?.mime} url={media[id]} name={asset?.filename||id}/>{asset&&<p className="mt-2 text-xs text-(--mute) break-all">SHA-256: {asset.sha256}</p>}</div>
    <div className="card space-y-3">
     <h2 className="font-bold">Explanations & Triggers</h2>
     {(dec?.explanations||[]).length?<ul className="list-disc pl-5 space-y-1 text-sm">{dec.explanations.map((x,k)=><li key={k}>{x}</li>)}</ul>:<p className="text-sm text-(--mute)">No explanations recorded.</p>}
     {(dec?.required_actions||[]).length>0&&<div><h3 className="font-semibold text-sm">Required actions</h3><ul className="list-disc pl-5 text-sm text-(--mute)">{dec.required_actions.map((x,k)=><li key={k}>{x}</li>)}</ul></div>}
     {(dec?.not_assessed||[]).length>0&&<div className="rounded-xl border border-(--line) bg-(--bg)/60 p-3 text-xs"><b className="inline-flex items-center gap-1 text-(--flag)"><AlertTriangle size={14}/>Unavailable / not assessed capabilities</b><p className="mt-1 text-(--mute)">{dec.not_assessed.join(', ')}</p></div>}
    </div>
   </div>}

   {tab==='Module analysis'&&<div className="grid md:grid-cols-2 gap-3">
    {BACKEND_MODULES.map(([k,label])=>{
     const m=mods[k];
     if(!m)return <div key={k} className="card opacity-60"><b>{label}</b><p className="text-xs text-(--mute)">Not run</p></div>;
     return <div key={k} className="card space-y-2">
      <div className="flex justify-between items-center"><h3 className="font-bold">{label}</h3><Tag v={m.status}/></div>
      {m.capabilities_completed?.length>0&&<p className="text-xs text-(--go)">Completed: {m.capabilities_completed.join(', ')}</p>}
      {m.capabilities_unavailable?.length>0&&<p className="text-xs text-(--flag)">Unavailable: {m.capabilities_unavailable.join(', ')}</p>}
      {m.limitations?.length>0&&<ul className="text-xs text-(--mute) list-disc pl-4">{m.limitations.map((l,i)=><li key={i}>{l}</li>)}</ul>}
      {m.findings?.length>0&&<ul className="text-xs space-y-1">{m.findings.map((f,i)=><li key={i} className="rounded bg-(--bg)/60 px-2 py-1">{f.title||f.code||JSON.stringify(f)}</li>)}</ul>}
     </div>;
    })}
   </div>}

   {tab==='Evidence'&&<div className="card space-y-3">
    {evidence?<>
     <div className="flex flex-wrap justify-between items-center gap-2"><h2 className="font-bold">Signed Evidence Bundle</h2><button className="btn" disabled={busyAction} onClick={verifyEvidence}>Verify Ed25519 Signature</button></div>
     {verifyOut&&<div className="rounded-xl border p-3 text-sm space-y-1" style={{borderColor:verifyOut.signature_valid&&verifyOut.digest_matches&&verifyOut.asset_integrity?C.GO:C.BLOCK}}><div>Signature valid: <b>{String(verifyOut.signature_valid)}</b> · Digest matches: <b>{String(verifyOut.digest_matches)}</b> · Asset integrity: <b>{String(verifyOut.asset_integrity)}</b></div>{verifyOut.notice&&<div className="text-xs text-(--mute)">{verifyOut.notice}</div>}</div>}
     <p className="text-xs break-all"><b>Digest:</b> {evidence.digest}</p>
     <p className="text-xs break-all"><b>Public key:</b> {evidence.public_key}</p>
     <pre className="max-h-72 overflow-auto rounded-xl bg-(--bg) p-3 text-xs">{JSON.stringify(evidence.bundle,null,2)}</pre>
    </>:<p className="text-(--mute)">Evidence bundle is not available yet.</p>}
   </div>}

   {tab==='Review & Publish'&&<div className="grid md:grid-cols-2 gap-3">
    <div className="card space-y-3">
     <h2 className="font-bold">Reviewer decision</h2>
     <p className="text-xs text-(--mute)">Note: A BLOCK verdict cannot be overridden or made publishable by a review.</p>
     {canReview?<form onSubmit={submitReview} className="space-y-2">
      <select className="field" value={revOutcome} onChange={e=>setRevOutcome(e.target.value)}><option value="approve">Approve</option><option value="request_changes">Request changes</option><option value="reject">Reject</option></select>
      <textarea className="field" rows={3} required minLength={3} placeholder="Reviewer justification (min 3 chars)" value={revComment} onChange={e=>setRevComment(e.target.value)}/>
      <button className="btn" disabled={busyAction}>Submit review</button>
     </form>:<p className="text-sm text-(--mute)">Your current role ({session?.role}) does not permit submitting reviews. Reviewer or Administrator role required.</p>}
    </div>
    <div className="card space-y-2">
     <h2 className="font-bold">Review history</h2>
     {reviews.length?reviews.map(rv=><div key={rv.id} className="rounded-xl border border-(--line) bg-(--bg)/60 p-2.5 text-sm"><div className="flex justify-between"><b>{rv.outcome}</b><span className="text-xs text-(--mute)">{rv.created_at.slice(0,10)}</span></div><p className="text-xs text-(--mute) mt-1">{rv.comments}</p></div>):<p className="text-sm text-(--mute)">No reviews recorded yet.</p>}
    </div>
   </div>}
  </>;
 }

 const [sp]=useState(null),r=reports.find(x=>x.id===id);void sp;
 if(!r)return <Empty t="Report not found."/>;
 const bad=r.results.map((x,i)=>({...x,i})).filter(x=>x.status!=='Pass');
 const rec={GO:['Publish with the provenance record attached','Keep the hash for audit'],FLAG:['Assign to a human reviewer','Request source files and licence proof'],BLOCK:['Do not publish','Obtain rights or consent, then re-submit','Escalate to legal']}[r.verdict];
 const lines=[`OriginX DEMO report (simulated results)`,`Asset: ${r.id} ${r.name}`,`Time: ${r.date}`,`Verdict: ${r.verdict}`,`SHA-256: ${r.hash}`,...r.results.map((x,i)=>`${MODULES[i][0]}: ${x.status}, ${x.score}%`),'Recommendations: '+rec.join('; ')];
 const pdf=()=>{const d=new jsPDF();lines.forEach((l,i)=>d.text(d.splitTextToSize(l,180),15,20+i*11));d.save(r.id+'.pdf')};
 const csv=()=>{const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([lines.map(l=>`"${l.replace(/"/g,'""').replace(/^([=+@-])/,"'$1")}"`).join('\n')]));a.download=r.id+'.csv';a.click()};
 return <><H t={r.name}><div className="flex gap-2"><button className="ghost" onClick={pdf}>Download PDF</button><button className="ghost" onClick={csv}>Download CSV</button></div></H>
 <Verdict key={r.id} r={r}/>
 <div className="flex gap-2 mb-3 flex-wrap">{['Overview','Module analysis','Evidence','Recommendations'].map(t=><button key={t} className={t===tab?'btn':'ghost'} onClick={()=>setTab(t)}>{t}</button>)}</div>
 {tab==='Overview'&&<div className="grid md:grid-cols-2 gap-3"><div className="card relative"><Preview type={r.type} url={media[r.id]} name={r.name}/>{r.results[2].status!=='Pass'&&/image|video/.test(r.type)&&<div className="absolute left-1/3 top-1/4 w-1/4 h-1/3 border-2 border-red-400 bg-red-500/20 pointer-events-none"/>}</div>
 <div className="card"><h2>Risk and reasons</h2>{bad.length?bad.map(x=><p key={x.i} className="my-2"><Tag v={x.status}/> {MODULES[x.i][2]}</p>):<p>No failed or warning modules.</p>}</div></div>}
 {tab==='Module analysis'&&<div className="grid md:grid-cols-2 gap-3">{r.results.map((x,i)=><Link key={i} to={`/modules/${i+1}?r=${r.id}`} className="card"><Tag v={x.status}/> {MODULES[i][0]}<meter className="w-full" max="100" value={x.score}/>{x.score}% risk or similarity</Link>)}</div>}
 {tab==='Evidence'&&<div className="card"><p className="break-all">SHA-256 integrity hash: {r.hash.startsWith('demo')?'sample record, no file':r.hash}</p>{bad.map(x=><p key={x.i}>{MODULES[x.i][2]} ({x.score}%)</p>)}</div>}
 {tab==='Recommendations'&&<ul className="card list-disc pl-8">{rec.map(t=><li key={t}>{t}</li>)}</ul>}</>}

export function Modules({reports,media,mode='demo',health}){
 const {n}=useParams(),[q]=useSearchParams(),[id,setId]=useState(q.get('r')||reports[0]?.id),i=n-1,r=reports.find(x=>x.id===id)||reports[0];
 if(!n||!MODULES[i])return <><H t="Verification modules"/>
  {mode==='live'&&health&&<div className="card mb-3 text-sm text-(--mute)">Backend capabilities — OPA: <b>{health.opa?'ready':'missing'}</b> · ExifTool: <b>{health.exiftool?'ready':'unavailable'}</b> · AI detector: <b>{health.ai_detector}</b></div>}
  <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">{MODULES.map((m,k)=><Link key={k} to={'/modules/'+(k+1)} className="card"><h2 className="font-bold">{m[0]}</h2><p className="text-(--mute) my-2">{m[1]}</p><Tag v={mode==='live'&&k===0&&health?.ai_detector!=='configured'?'unavailable':'Active'}/> {mode==='live'?'(V6.1)':'(simulated)'}</Link>)}</div></>;
 const x=r?.results[i];
 return <><H t={MODULES[i][0]}><Link className="ghost" to="/modules">All modules</Link></H><p className="mb-3">{MODULES[i][1]}</p>
 {!x?<Empty t="Analyse a file to see results."/>:<><select className="field mb-3" value={r.id} onChange={e=>setId(e.target.value)}>{reports.map(a=><option key={a.id} value={a.id}>{a.name} ({a.id})</option>)}</select>
 <div className="card"><Tag v={x.status}/><div className="text-5xl font-bold my-2">{x.score}%</div><p>{x.status==='Pass'?'No significant finding (demo).':MODULES[i][2]}</p>
 {i===0&&['GAN','Diffusion','Neural codec'].map((g,k)=><p key={g}>{g}<meter className="w-full" max="100" value={[x.score/3,x.score,x.score/5][k]}/></p>)}
 {i===2&&<p>Video 00:12–00:19 and audio 3.2–4.8 s are sample segments.</p>}
 {i===4&&<p>See the <Link className="underline" to="/consent">consent records</Link>.</p>}
 {i===3&&<p>See the <Link className="underline" to="/vault">Rights Vault</Link>.</p>}
 {i===6&&['SYN-01 synthetic label','IN-02 regional consent','ORG-03 licence on file'].map((p,k)=><p key={p}>{p}: <Tag v={k===0?x.status:'Pass'}/></p>)}
</div><Viz i={i} r={r} url={media[r.id]}/></>}</>}

const sha=async t=>[...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(t)))].map(b=>b.toString(16).padStart(2,'0')).join('');
const DEMO={'OX-R-101':'Rights@101','OX-R-102':'Rights@102',C1:'Consent@1',C2:'Consent@2',C3:'Consent@3'};

export function Records({title,rows,setRows,fields,consent,reports,mode='demo'}){
 const [q,setQ]=useState(''),[edit,setEdit]=useState(null),[del,setDel]=useState(null),[open,setOpen]=useState({}),[err,setErr]=useState({});
 const [liveRows,setLiveRows]=useState([]),[loading,setLoading]=useState(mode==='live'),[liveErr,setLiveErr]=useState('');

 const loadLive=async()=>{
  setLoading(true);setLiveErr('');
  try{
   const res=consent?await api.consent.list():await api.rights.list(q);
   setLiveRows(res.data||[]);
  }catch(e){setLiveErr(e.message||'Could not load records.')}finally{setLoading(false)}
 };

 useEffect(()=>{if(mode==='live')loadLive()},[mode]);

 if(mode==='live'){
  const saveLive=async e=>{
   e.preventDefault();setLiveErr('');
   const fd=new FormData(e.target);
   try{
    if(consent){
     const payload={
      person_name:fd.get('person_name'),
      consent_type:fd.get('consent_type'),
      scope:String(fd.get('scope')||'').split(',').map(s=>s.trim()).filter(Boolean),
      valid_from:new Date(fd.get('valid_from')).toISOString(),
      valid_until:new Date(fd.get('valid_until')).toISOString(),
      notes:fd.get('notes')||'',
     };
     if(edit.id)await api.consent.update(edit.id,payload);
     else await api.consent.create(payload);
    }else{
     if(edit.id){
      await api.rights.update(edit.id,{title:fd.get('title'),owner:fd.get('owner'),licence_status:fd.get('licence_status')});
     }else{
      const file=fd.get('file');
      await api.rights.create({title:fd.get('title'),owner:fd.get('owner'),licence_status:fd.get('licence_status'),file:file&&file.size?file:null});
     }
    }
    setEdit(null);say('Saved');await loadLive();
   }catch(e2){setLiveErr(e2.message||'Save failed.')}
  };

  const filtered=liveRows.filter(r=>JSON.stringify(r).toLowerCase().includes(q.toLowerCase()));
  return <>
   <H t={title}><button className="btn" onClick={()=>setEdit({})}>{consent?'Add consent':'Register asset'}</button></H>
   <input className="field mb-3" placeholder="Search records" value={q} onChange={e=>setQ(e.target.value)}/>
   {liveErr&&<p role="alert" className="card mb-3 text-(--block)">{liveErr}</p>}
   {edit&&<form key={edit.id||'new'} onSubmit={saveLive} className="card mb-3 grid sm:grid-cols-2 gap-2">
    {consent?<>
     <label>Person name<input className="field" name="person_name" required defaultValue={edit.person_name}/></label>
     <label>Type<select className="field" name="consent_type" defaultValue={edit.consent_type||'face'}><option value="face">face</option><option value="voice">voice</option></select></label>
     <label>Valid from<input className="field" type="date" name="valid_from" required defaultValue={edit.valid_from?.slice(0,10)}/></label>
     <label>Valid until<input className="field" type="date" name="valid_until" required defaultValue={edit.valid_until?.slice(0,10)}/></label>
     <label>Scope (comma separated)<input className="field" name="scope" defaultValue={(edit.scope||[]).join(', ')}/></label>
     <label>Notes<input className="field" name="notes" defaultValue={edit.notes||''}/></label>
    </>:<>
     <label>Title<input className="field" name="title" required defaultValue={edit.title}/></label>
     <label>Owner<input className="field" name="owner" required defaultValue={edit.owner}/></label>
     <label>Licence<select className="field" name="licence_status" defaultValue={edit.licence_status||'all_rights_reserved'}>{['all_rights_reserved','licensed','owned','public_domain','unknown'].map(l=><option key={l} value={l}>{l}</option>)}</select></label>
     {!edit.id&&<label>Reference media (optional)<input className="field" type="file" name="file"/></label>}
    </>}
    <div className="sm:col-span-2 flex gap-2"><button className="btn">Save</button><button type="button" className="ghost" onClick={()=>setEdit(null)}>Cancel</button></div>
   </form>}
   {loading?<div className="card text-(--mute)">Loading...</div>:
    filtered.length?<div className="grid md:grid-cols-2 gap-3">{filtered.map(r=><div className="card space-y-1.5" key={r.id}>
     {consent?<>
      <div className="flex justify-between items-center"><h2 className="font-bold text-lg">{r.person_name}</h2><Tag v={r.status}/></div>
      <p className="text-sm text-(--mute)">Type: {r.consent_type} · Valid until: {String(r.valid_until).slice(0,10)}</p>
      <div className="flex gap-2 pt-1"><button className="ghost" onClick={()=>setEdit(r)}>Edit</button><button className="ghost" disabled={!!r.revoked_at} onClick={async()=>{await api.consent.revoke(r.id);say('Consent revoked');loadLive()}}>Revoke</button></div>
     </>:<>
      <h2 className="font-bold text-lg">{r.title}</h2>
      <p className="text-sm text-(--mute)">Owner: {r.owner} · Licence: {r.licence_status}</p>
      {r.sha256&&<p className="text-xs text-(--mute) break-all">SHA-256: {r.sha256}</p>}
      <div className="flex gap-2 pt-1"><button className="ghost" onClick={()=>setEdit(r)}>Edit</button><button className="ghost" onClick={async()=>{await api.rights.remove(r.id);say('Asset deactivated');loadLive()}}>Deactivate</button></div>
     </>}
    </div>)}</div>:
    <Empty t={consent?'No consent records yet.':'Rights Vault is empty. Register a reference asset to enable rights matching.'}/>}
  </>;
 }

 const unlock=async(e,r)=>{e.preventDefault();const form=e.target,v=form.pw.value;
  const ok=r.pass?await sha(r.id+v)===r.pass:v===DEMO[r.id];
  if(ok){setOpen(o=>({...o,[r.id]:true}));setErr(x=>({...x,[r.id]:''}))}else{form.reset();setErr(x=>({...x,[r.id]:'Wrong password. Try again.'}))}};
 const save=async e=>{e.preventDefault();const {password,...data}=Object.fromEntries(new FormData(e.target));
  const id=edit.id||(consent?'C':'OX-R-')+Date.now().toString().slice(-7),o={...edit,...data,id};if(password)o.pass=await sha(id+password);
  setRows(a=>edit.id?a.map(x=>x.id===id?o:x):[...a,o]);setOpen(x=>({...x,[id]:false}));setEdit(null);say('Record saved and locked')};
 const shown=rows.filter(r=>(open[r.id]?fields.map(f=>r[f]).join(' '):r[fields[0]]).toLowerCase().includes(q.toLowerCase()));
 return <><H t={title}><button className="btn" onClick={()=>setEdit({})}>Add record</button></H><input className="field mb-3" placeholder={'Search by '+fields[0]} value={q} onChange={e=>setQ(e.target.value)}/>
 {edit&&<form key={edit.id||'new'} onSubmit={save} className="card mb-3 grid sm:grid-cols-2 gap-2">{fields.map(f=><label key={f}>{f}<input className="field" name={f} required defaultValue={edit[f]} type={/validity|registered/.test(f)?'date':'text'}/></label>)}<label>{edit.id?'New password (leave blank to keep current)':'Password for this record'}<input className="field" type="password" name="password" minLength="6" required={!edit.id} autoComplete="new-password"/></label><span/><button className="btn">Save record</button><button type="button" className="ghost" onClick={()=>setEdit(null)}>Cancel</button></form>}
 <div className="grid md:grid-cols-2 gap-3">{shown.map(r=><div className="card" key={r.id}>{!open[r.id]?<form onSubmit={e=>unlock(e,r)}><h2 className="text-xl flex gap-2 items-center"><Lock size={18}/>{r[fields[0]]}</h2><p className="text-(--mute) my-2">Locked. Enter this record's password.</p><div className="flex gap-2"><input className="field" type="password" name="pw" required autoComplete="off" aria-label={'Password for '+r[fields[0]]}/><button className="btn">Unlock</button></div>{err[r.id]&&<p role="alert" className="mt-2" style={{color:C.BLOCK}}>{err[r.id]}</p>}</form>:<>{fields.map(f=><p key={f}><span className="text-(--mute)">{f}:</span> {r[f]}</p>)}{consent&&<Tag v={consentStatus(r)}/>}
 <div className="flex flex-wrap gap-2 mt-2"><button className="ghost" onClick={()=>setEdit(r)}>Edit</button>{consent?<button className="ghost" disabled={!!r.revoked} onClick={()=>{setRows(a=>a.map(x=>x.id===r.id?{...x,revoked:'yes'}:x));say('Consent revoked')}}>Revoke</button>:<button className="ghost" onClick={()=>setDel(r)}>Delete</button>}<button className="ghost" onClick={()=>{setOpen(o=>({...o,[r.id]:false}));if(edit?.id===r.id)setEdit(null)}}>Lock</button></div></>}</div>)}</div>
 {del&&<div className="fixed inset-0 z-50 bg-black/60 grid place-items-center p-4" onKeyDown={e=>e.key==='Escape'&&setDel(null)}><div role="alertdialog" aria-modal="true" className="card max-w-sm"><h2 className="text-xl">Delete “{del.title}”?</h2><p className="my-2">This removes the record from the Rights Vault.</p><div className="flex gap-2"><button autoFocus className="ghost" onClick={()=>setDel(null)}>Keep it</button><button className="btn bg-red-600!" onClick={()=>{setRows(a=>a.filter(x=>x.id!==del.id));setDel(null);say('Asset deleted')}}>Delete asset</button></div></div></div>}
 {!shown.length&&<Empty t="No records. Add one or clear the search."/>}
 {!consent&&<><h2 className="my-3">Similarity matches from analyses</h2><List rows={reports.filter(r=>r.results[3].status!=='Pass')}/></>}</>}

export function Reports({reports,title='Reports',mode='demo'}){
 const [sp]=useSearchParams(),[q,setQ]=useState(''),[v,setV]=useState(''),[d,setD]=useState(''),s=(q||sp.get('q')||'').toLowerCase();
 const [liveJobs,setLiveJobs]=useState([]),[assets,setAssets]=useState({}),[loading,setLoading]=useState(mode==='live'),[err,setErr]=useState('');

 useEffect(()=>{
  if(mode!=='live')return;
  setLoading(true);
  Promise.all([api.analysis.list({page_size:50}),api.assets.list({page_size:100})])
   .then(([j,a])=>{setLiveJobs(j.data||[]);setAssets(Object.fromEntries((a.data||[]).map(x=>[x.id,x])))})
   .catch(e=>setErr(e.message||'Could not load analyses.'))
   .finally(()=>setLoading(false));
 },[mode]);

 if(mode==='live'){
  const rows=liveJobs.filter(j=>{
   const name=assets[j.asset_id]?.filename||'';
   return (j.id+name).toLowerCase().includes(s)&&(!v||j.status===v)&&(!d||String(j.created_at||'').startsWith(d));
  });
  return <><H t={title}/><div className="grid sm:grid-cols-3 gap-2 mb-3"><input className="field" placeholder="Job ID or file name" value={q} onChange={e=>setQ(e.target.value)}/><input className="field" type="date" value={d} onChange={e=>setD(e.target.value)}/><select className="field" value={v} onChange={e=>setV(e.target.value)}><option value="">All statuses</option>{['completed','running','queued','failed','cancelled'].map(x=><option key={x}>{x}</option>)}</select></div>
  {err&&<p role="alert" className="card mb-3 text-(--block)">{err}</p>}
  {loading?<div className="card text-(--mute)">Loading analyses...</div>:
   rows.length?<div className="card divide-y divide-(--line)">{rows.map(j=><Link key={j.id} to={'/reports/'+j.id} className="flex justify-between gap-3 py-2.5"><span className="truncate">{assets[j.asset_id]?.filename||j.id} <small className="text-(--mute)">{j.region.toUpperCase()} · {String(j.created_at||'').slice(0,10)}</small></span><Tag v={j.status}/></Link>)}</div>:<Empty t="No analyses found."/>}</>;
 }

 return <><H t={title}/><div className="grid sm:grid-cols-3 gap-2 mb-3"><input className="field" placeholder="Asset ID or file name" value={q} onChange={e=>setQ(e.target.value)}/><input className="field" type="date" value={d} onChange={e=>setD(e.target.value)}/><select className="field" value={v} onChange={e=>setV(e.target.value)}><option value="">All verdicts</option>{['GO','FLAG','BLOCK'].map(x=><option key={x}>{x}</option>)}</select></div>
 <List rows={reports.filter(r=>(r.id+r.name).toLowerCase().includes(s)&&(!v||r.verdict===v)&&r.date.startsWith(d))}/></>}

export function Policies({mode='demo'}){
 const [list,setList]=useState([]),[selected,setSelected]=useState(null),[loading,setLoading]=useState(mode==='live'),[err,setErr]=useState('');
 const [name,setName]=useState('org-default'),[region,setRegion]=useState('india'),[yamlText,setYamlText]=useState('require_ai_detection: true\nrequire_rights_check: true\nrequire_consent_check: true\n'),[reason,setReason]=useState('');
 const [dryRes,setDryRes]=useState(null),[saveRes,setSaveRes]=useState(null);

 const load=async()=>{
  setLoading(true);setErr('');
  try{const items=await api.policies.list();setList(items||[]);}catch(e){setErr(e.message||'Could not load policies.')}finally{setLoading(false)}
 };
 useEffect(()=>{if(mode==='live')load()},[mode]);

 if(mode!=='live')return <><H t="Policy management"/><Empty t="Policy management requires a live FastAPI + OPA backend session."/></>;

 const inspect=async p=>{setErr('');setDryRes(null);try{const d=await api.policies.get(p.id);setSelected(d);}catch(e){setErr(e.message)}};
 const savePolicy=async e=>{
  e.preventDefault();setErr('');setSaveRes(null);
  try{const out=await api.policies.create({name,region,config_yaml:yamlText,reason:reason.trim()||null});setSaveRes(out);say('Policy saved');load();}
  catch(e2){setErr(e2.message||'Policy rejected.')}
 };
 const dryRun=async()=>{
  if(!selected)return;setErr('');
  try{const out=await api.policies.evaluate(selected.id,{media_kind:'image',ai_likelihood:0.2,rights_matches:[],consents:[]});setDryRes(out);}
  catch(e2){setErr(e2.message||'Dry-run failed.')}
 };

 return <><H t="Policy management"/>
  {err&&<p role="alert" className="card mb-3 text-(--block)">{err}</p>}
  <div className="grid lg:grid-cols-2 gap-4">
   <div className="card space-y-3">
    <h2 className="font-bold text-lg">Configured policies</h2>
    {loading?<p className="text-(--mute)">Loading...</p>:list.length?<div className="divide-y divide-(--line)">{list.map(p=><button key={p.id} className="w-full text-left py-2 flex justify-between items-center cursor-pointer" onClick={()=>inspect(p)}><span><b>{p.name}</b> <small className="text-(--mute)">({p.region})</small></span><span className="text-xs text-(--blue)">Inspect</span></button>)}</div>:<p className="text-sm text-(--mute)">No custom policies yet. Regional defaults apply.</p>}
    {selected&&<div className="rounded-2xl border border-(--line) bg-(--bg)/60 p-3 space-y-2">
     <div className="flex justify-between items-center"><b>{selected.name} · v{selected.version}</b><button className="ghost text-xs" onClick={dryRun}>Dry-run (image)</button></div>
     <p className="text-xs text-(--mute) break-all">Checksum: {selected.checksum}</p>
     <pre className="text-xs overflow-auto">{JSON.stringify(selected.config,null,2)}</pre>
     {dryRes&&<div className="rounded-xl border border-(--line) p-2 text-xs">Dry-run verdict: <Tag v={dryRes.verdict}/> · Config checksum: {dryRes.policy_config_checksum?.slice(0,12)}...</div>}
    </div>}
   </div>
   <form onSubmit={savePolicy} className="card space-y-3">
    <h2 className="font-bold text-lg">Create / update policy (Admin)</h2>
    <div className="grid sm:grid-cols-2 gap-2">
     <label className="text-xs">Policy name<input className="field mt-1" required value={name} onChange={e=>setName(e.target.value)}/></label>
     <label className="text-xs">Region<select className="field mt-1" value={region} onChange={e=>setRegion(e.target.value)}>{['india','eu','us','organisation'].map(r=><option key={r} value={r}>{r}</option>)}</select></label>
    </div>
    <label className="text-xs block">YAML configuration<textarea className="field mt-1 font-mono text-xs" rows={5} value={yamlText} onChange={e=>setYamlText(e.target.value)}/></label>
    <label className="text-xs block">Change reason (required for updates or weakening)<input className="field mt-1" placeholder="Why is this policy changing?" value={reason} onChange={e=>setReason(e.target.value)}/></label>
    <button className="btn">Save policy version</button>
    {saveRes&&<div className="rounded-xl border border-(--line) p-2.5 text-xs">Saved v{saveRes.version} · Weakened items: {saveRes.weakened?.length?saveRes.weakened.join(', '):'None'}</div>}
   </form>
  </div>
 </>;
}
