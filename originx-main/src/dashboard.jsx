import {useEffect,useState} from 'react';
import {Link} from 'react-router-dom';
import {BarChart,Bar,XAxis,YAxis,Tooltip,Legend,ResponsiveContainer} from 'recharts';
import {MODULES} from './data';
import {C} from './ui';
import {Count} from './fx';
import {api} from './api';

const V=['GO','FLAG','BLOCK'];
const tip={background:'#0f172a',border:'1px solid #1e293b',borderRadius:12,color:'#f8fafc'};

const BACKEND_MODULE_MAP=[
 ['generator_family','Generator family'],
 ['metadata_forensics','Metadata contradiction'],
 ['partial_synthesis','Partial synthesis'],
 ['rights_radar','Rights radar'],
 ['identity_consent','Identity consent'],
 ['memorisation_probe','Memorisation probe'],
 ['policy_compliance','Policy compliance'],
 ['red_team_robustness','Red-team robustness'],
];

function mapModuleStatusToBucket(m){
 if(!m)return null;
 if(m.status==='failed')return 'Fail';
 if(m.status==='unavailable'||m.status==='partial')return 'Warn';
 const findings=m.findings||[];
 if(findings.some(f=>f.severity==='high'||f.severity==='critical'))return 'Fail';
 if(findings.length>0)return 'Warn';
 return 'Pass';
}

export function Dashboard({reports,mode='demo',health}){
 const [liveJobs,setLiveJobs]=useState([]);
 const [liveAssets,setLiveAssets]=useState({});
 const [liveResults,setLiveResults]=useState({});
 const [loading,setLoading]=useState(mode==='live');
 const [err,setErr]=useState('');

 const loadLive=async()=>{
  setLoading(true);
  setErr('');
  try{
   const [jobsRes,assetsRes]=await Promise.all([
    api.analysis.list({page_size:50}),
    api.assets.list({page_size:100}),
   ]);
   const jobsList=jobsRes.data||[];
   const assetMap=Object.fromEntries((assetsRes.data||[]).map(a=>[a.id,a]));
   setLiveJobs(jobsList);
   setLiveAssets(assetMap);

   const completed=jobsList.filter(j=>j.status==='completed').slice(0,20);
   const settled=await Promise.allSettled(completed.map(j=>api.analysis.results(j.id)));
   const resMap={};
   completed.forEach((j,idx)=>{
    if(settled[idx].status==='fulfilled')resMap[j.id]=settled[idx].value;
   });
   setLiveResults(resMap);
  }catch(e){
   setErr(e.message||'Failed to load dashboard data from backend.');
  }finally{
   setLoading(false);
  }
 };

 useEffect(()=>{if(mode==='live')loadLive()},[mode]);

 if(mode==='live'){
  const completedRows=liveJobs.filter(j=>j.status==='completed'&&liveResults[j.id]?.decision).map(j=>{
   const r=liveResults[j.id];
   const a=liveAssets[j.asset_id];
   const mods=r.modules||{};
   const scores=Object.values(mods).map(m=>{
    const vals=Object.values(m?.scores||{}).filter(v=>typeof v==='number');
    return vals.length?Math.max(...vals)*100:0;
   });
   const risk=scores.length?Math.round(scores.reduce((s,v)=>s+v,0)/scores.length):0;
   return {
    id:j.id,
    name:a?.filename||`Asset ${String(j.asset_id).slice(0,8)}`,
    type:a?.mime||a?.kind||'document',
    date:j.finished_at||j.created_at||new Date().toISOString(),
    verdict:r.decision.verdict,
    risk,
    modules:mods,
    status:j.status,
   };
  });

  const total=liveJobs.length;
  const activeCount=liveJobs.filter(j=>j.status==='queued'||j.status==='running').length;
  const failedCount=liveJobs.filter(j=>j.status==='failed').length;
  const n=v=>completedRows.filter(r=>r.verdict===v).length;
  const denom=completedRows.length;
  const pct=k=>denom?Math.round(k*100/denom):0;
  const avg=denom?Math.round(completedRows.reduce((a,r)=>a+r.risk,0)/denom):0;

  const days=[...Array(7)].map((_,i)=>{
   const d=new Date(Date.now()-(6-i)*864e5).toISOString().slice(0,10);
   const on=completedRows.filter(r=>String(r.date).startsWith(d));
   return {d:d.slice(5),...Object.fromEntries(V.map(v=>[v,on.filter(r=>r.verdict===v).length]))};
  });

  const mods=BACKEND_MODULE_MAP.map(([key,label])=>({
   name:label,
   Warn:completedRows.filter(r=>mapModuleStatusToBucket(r.modules[key])==='Warn').length,
   Fail:completedRows.filter(r=>mapModuleStatusToBucket(r.modules[key])==='Fail').length,
  }));

  const assetList=Object.values(liveAssets);
  const types=['image','video','audio','document'].map(t=>[
   t,
   assetList.filter(a=>t==='document'?!/^(image|video|audio)/.test(a.mime||a.kind||''):(a.mime||a.kind||'').startsWith(t)).length,
  ]);

  return <>
   <div className="flex flex-wrap justify-between gap-3 items-center mb-5">
    <h1 className="font-extrabold">Statistics</h1>
    <div className="flex gap-2">
     <button className="ghost" onClick={loadLive} disabled={loading}>{loading?'Refreshing...':'Refresh'}</button>
     <Link className="btn" to="/upload">Upload and analyse</Link>
    </div>
   </div>
   {err&&<div role="alert" className="card mb-3 flex flex-wrap justify-between items-center gap-2 border-(--block)"><span className="text-(--block)">{err}</span><button className="ghost" onClick={loadLive}>Retry</button></div>}
   <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-3">
    {[['Total jobs',total,''],['Pass rate',pct(n('GO')),'%'],['Need attention',n('FLAG')+n('BLOCK'),''],['Processing / failed',activeCount+failedCount,'']].map(([k,v,u])=><div className="card" key={k}><div className="display text-5xl font-extrabold"><Count to={v}/>{u}</div>{k}</div>)}
   </div>
   <div className="card mb-3">
    <div className="flex flex-wrap justify-between gap-2 mb-3"><h2>Verdict split</h2><span className="text-xs text-(--mute)">Avg signal score: {avg}% · {denom} completed</span></div>
    <div className="flex h-10 gap-0.5 rounded-full overflow-hidden bg-(--line)">{V.map(v=><div key={v} style={{width:pct(n(v))+'%',background:C[v]}} title={v+': '+n(v)}/>)}</div>
    <div className="flex flex-wrap gap-6 mt-3">{V.map(v=><span key={v}><b style={{color:C[v]}}>{v}</b> {n(v)} ({pct(n(v))}%)</span>)}</div>
   </div>
   <div className="grid xl:grid-cols-2 gap-3 mb-3">
    <div className="card h-80"><h2>Verdicts, last 7 days</h2><ResponsiveContainer height="90%"><BarChart data={days}><XAxis dataKey="d" stroke="var(--mute)"/><YAxis allowDecimals={false} width={28} stroke="var(--mute)"/><Tooltip contentStyle={tip}/><Legend/>{V.map(v=><Bar key={v} dataKey={v} stackId="a" fill={C[v]} radius={[4,4,0,0]}/>)}</BarChart></ResponsiveContainer></div>
    <div className="card h-80"><h2>Warnings and failures by module</h2><ResponsiveContainer height="90%"><BarChart data={mods} layout="vertical"><XAxis type="number" allowDecimals={false} stroke="var(--mute)"/><YAxis type="category" dataKey="name" width={140} interval={0} tick={{fontSize:12}} stroke="var(--mute)"/><Tooltip contentStyle={tip}/><Bar dataKey="Warn" stackId="a" fill={C.Warn} radius={[0,4,4,0]}/><Bar dataKey="Fail" stackId="a" fill={C.Fail} radius={[0,4,4,0]}/></BarChart></ResponsiveContainer></div>
   </div>
   <div className="grid md:grid-cols-2 gap-3">
    <div className="card"><h2 className="mb-2">Uploaded media types</h2>{types.map(([t,c])=><div key={t} className="flex gap-3 items-center my-2"><span className="w-20 capitalize">{t}</span><meter className="flex-1" max={assetList.length||1} value={c}/><b>{c}</b></div>)}</div>
    <div className="card">
     <h2 className="mb-2">Recent analyses</h2>
     {liveJobs.length?liveJobs.slice(0,5).map(j=>{
      const a=liveAssets[j.asset_id];
      const v=liveResults[j.id]?.decision?.verdict;
      return <Link key={j.id} to={'/reports/'+j.id} className="flex justify-between gap-3 py-1.5"><span className="truncate">{a?.filename||j.id}</span><b style={{color:v?C[v]:'var(--mute)'}}>{v||j.status}</b></Link>;
     }):<p className="text-(--mute)">No analyses yet. Upload a file to run the V6.1 pipeline.</p>}
     {health&&<div className="mt-3 pt-2 border-t border-(--line) flex flex-wrap gap-3 text-xs text-(--mute)">
      <span>DB: <b style={{color:health.database?C.GO:C.BLOCK}}>{health.database?'connected':'offline'}</b></span>
      <span>OPA: <b style={{color:health.opa?C.GO:C.FLAG}}>{health.opa?'ready':'missing'}</b></span>
      <span>ExifTool: <b style={{color:health.exiftool?C.GO:C.FLAG}}>{health.exiftool?'ready':'not installed'}</b></span>
      <span>AI Detector: <b style={{color:health.ai_detector==='configured'?C.GO:C.FLAG}}>{health.ai_detector}</b></span>
     </div>}
    </div>
   </div>
  </>;
 }

 const total=reports.length,n=v=>reports.filter(r=>r.verdict===v).length,pct=k=>total?Math.round(k*100/total):0;
 const avg=total?Math.round(reports.reduce((a,r)=>a+r.results.reduce((b,x)=>b+x.score,0)/8,0)/total):0;
 const days=[...Array(7)].map((_,i)=>{const d=new Date(Date.now()-(6-i)*864e5).toISOString().slice(0,10),on=reports.filter(r=>r.date.startsWith(d));return {d:d.slice(5),...Object.fromEntries(V.map(v=>[v,on.filter(r=>r.verdict===v).length]))}});
 const mods=MODULES.map((m,i)=>({name:m[0],Warn:reports.filter(r=>r.results[i].status==='Warn').length,Fail:reports.filter(r=>r.results[i].status==='Fail').length}));
 const types=['image','video','audio','document'].map(t=>[t,reports.filter(r=>t==='document'?!/^(image|video|audio)/.test(r.type):r.type.startsWith(t)).length]);
 return <><div className="flex flex-wrap justify-between gap-3 items-center mb-5"><h1 className="font-extrabold">Statistics</h1><Link className="btn" to="/upload">Upload and analyse</Link></div>
 <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-3">{[['Assets analysed',total,''],['Pass rate',pct(n('GO')),'%'],['Need attention',n('FLAG')+n('BLOCK'),''],['Average risk score',avg,'%']].map(([k,v,u])=><div className="card" key={k}><div className="display text-5xl font-extrabold"><Count to={v}/>{u}</div>{k}</div>)}</div>
 <div className="card mb-3"><h2 className="mb-3">Verdict split</h2><div className="flex h-10 gap-0.5 rounded-full overflow-hidden bg-(--line)">{V.map(v=><div key={v} style={{width:pct(n(v))+'%',background:C[v]}} title={v+': '+n(v)}/>)}</div><div className="flex flex-wrap gap-6 mt-3">{V.map(v=><span key={v}><b style={{color:C[v]}}>{v}</b> {n(v)} ({pct(n(v))}%)</span>)}</div></div>
 <div className="grid xl:grid-cols-2 gap-3 mb-3"><div className="card h-80"><h2>Verdicts, last 7 days</h2><ResponsiveContainer height="90%"><BarChart data={days}><XAxis dataKey="d" stroke="var(--mute)"/><YAxis allowDecimals={false} width={28} stroke="var(--mute)"/><Tooltip contentStyle={tip}/><Legend/>{V.map(v=><Bar key={v} dataKey={v} stackId="a" fill={C[v]} radius={[4,4,0,0]}/>)}</BarChart></ResponsiveContainer></div>
 <div className="card h-80"><h2>Warnings and failures by module</h2><ResponsiveContainer height="90%"><BarChart data={mods} layout="vertical"><XAxis type="number" allowDecimals={false} stroke="var(--mute)"/><YAxis type="category" dataKey="name" width={140} interval={0} tick={{fontSize:12}} stroke="var(--mute)"/><Tooltip contentStyle={tip}/><Bar dataKey="Warn" stackId="a" fill={C.Warn} radius={[0,4,4,0]}/><Bar dataKey="Fail" stackId="a" fill={C.Fail} radius={[0,4,4,0]}/></BarChart></ResponsiveContainer></div></div>
 <div className="grid md:grid-cols-2 gap-3"><div className="card"><h2 className="mb-2">Media types</h2>{types.map(([t,c])=><div key={t} className="flex gap-3 items-center my-2"><span className="w-20 capitalize">{t}</span><meter className="flex-1" max={total||1} value={c}/><b>{c}</b></div>)}</div>
 <div className="card"><h2 className="mb-2">Recent analyses</h2>{reports.slice(0,4).map(r=><Link key={r.id} to={'/reports/'+r.id} className="flex justify-between gap-3 py-1"><span className="truncate">{r.name}</span><b style={{color:C[r.verdict]}}>{r.verdict}</b></Link>)}<p className="mt-3 text-(--mute)">Offline preview mode: showing simulated local sample data.</p></div></div></>;
}
