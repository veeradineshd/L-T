import {useEffect,useState} from 'react';
import {ReactFlow,Background,Controls,Handle,Position} from '@xyflow/react';
import {User,Image,ScrollText,Scissors,Fingerprint,FileSearch,ShieldCheck,Lock} from 'lucide-react';
import {MODULES} from './data';
import {api} from './api';
export const C={GO:'var(--go)',FLAG:'var(--flag)',BLOCK:'var(--block)',Pass:'var(--go)',Warn:'var(--flag)',Fail:'var(--block)'};
export const say=t=>dispatchEvent(new CustomEvent('toast',{detail:t}));

export function Ring({results,done=8,label,color}){
 return <svg viewBox="0 0 200 200" className="w-56 max-w-full mx-auto" role="img" aria-label="Eight module status ring">
 {results.map((x,i)=><circle key={i} cx="100" cy="100" r="82" fill="none" strokeWidth="18" pathLength="360" strokeDasharray="41 319" transform={`rotate(${i*45-90} 100 100)`} stroke={i<done?C[x.status]:'var(--line)'} style={{transition:'stroke .4s'}}><title>{MODULES[i][0]}: {i<done?x.status:'waiting'}</title></circle>)}
 <text x="100" y="110" textAnchor="middle" fontSize="30" fontWeight="700" fill={color||'var(--ink)'}>{label}</text></svg>}

export function Verdict({r}){
 const bad=r.results.map((x,i)=>x.status!=='Pass'&&MODULES[i]).filter(Boolean),[ok,setOk]=useState({});
 const meta=<p className="text-sm opacity-80">{r.id} · {new Date(r.date).toLocaleString()} · simulated demo result</p>;
 if(r.verdict==='GO')return <div className="card mb-3 flex flex-wrap gap-5 items-center" style={{borderColor:C.GO}}><div className="w-32 h-32 rounded-full border-4 border-double grid place-items-center text-center" style={{borderColor:C.GO,color:C.GO}}><div><ShieldCheck size={44} className="mx-auto"/><b>Verified GO</b></div></div><div><h2 className="text-2xl">Passed all configured checks</h2>{meta}</div></div>;
 if(r.verdict==='FLAG')return <div className="card mb-3 border-l-8!" style={{borderColor:C.FLAG}}><h2 className="text-3xl font-bold" style={{color:C.FLAG}}>FLAG: review needed</h2>{meta}<p className="my-2">{Object.values(ok).filter(Boolean).length} of {bad.length} checks reviewed (ticks do not change the verdict)</p>{bad.map(m=><label key={m[0]} className="block py-1"><input type="checkbox" checked={!!ok[m[0]]} onChange={e=>setOk({...ok,[m[0]]:e.target.checked})}/> <b>{m[0]}:</b> {m[2]}</label>)}</div>;
 return <div className="mb-3 rounded-lg overflow-hidden border-2" style={{borderColor:C.BLOCK}}><div className="h-4" style={{background:'repeating-linear-gradient(45deg,#ff4d6d 0 14px,#3a0712 14px 28px)'}}/><div className="p-5 bg-[#5a0b1e] text-white flex gap-4 items-center"><Lock size={56}/><div><h2 className="text-4xl font-bold">BLOCKED: publishing locked</h2><p>{bad.map(m=>m[0]).join(', ')}</p>{meta}</div></div></div>}

const K={creator:[User,'#7c9cff'],asset:[Image,'#19d98b'],licence:[ScrollText,'#c792ff'],edit:[Scissors,'#ffb020'],identity:[Fingerprint,'#ff6fae'],evidence:[FileSearch,'#38d9e8']};
const N=[['a','creator','Kavin Studios',0,0,'Registered photographer'],['b','asset','Original asset',260,0,'Captured 14 Mar 2025'],['c','licence','All rights reserved',260,160,'Licence held by creator'],['d','edit','Inpainting edit',540,0,'Simulated diffusion edit'],['e','identity','Meera Iyer',540,170,'Voice consent expired'],['f','asset','Uploaded copy',820,0,'Recompressed, metadata removed'],['g','evidence','Findings and hash',820,170,'Module results']];
const L=[['a','b','created by',true],['b','c','licensed under'],['b','d','edited into'],['d','e','uses voice of'],['d','f','exported as'],['f','g','evidenced by']];
function Node({data}){const [I,c]=K[data.kind]||[FileSearch,'#6366f1'];return <div className="rounded-lg px-3 py-2 border-2 bg-[#0e1740] text-white flex gap-2 items-center" style={{borderColor:c}}><Handle type="target" position={Position.Left}/><I color={c} size={22}/><div><small style={{color:c}}>{data.kind}</small><div>{data.label}</div></div><Handle type="source" position={Position.Right}/></div>}
const types={ox:Node};
export function Graph({mode='demo'}){
 const [s,setS]=useState(N[1]);
 const [assets,setAssets]=useState([]);
 const [assetId,setAssetId]=useState('');
 const [graphData,setGraphData]=useState(null);
 const [history,setHistory]=useState([]);
 const [err,setErr]=useState('');
 const [loading,setLoading]=useState(false);

 useEffect(()=>{
  if(mode!=='live')return;
  api.assets.list({page_size:50}).then(r=>{
   const list=r.data||[];
   setAssets(list);
   if(list.length)setAssetId(list[0].id);
  }).catch(e=>setErr(e.message||'Could not load assets.'));
 },[mode]);

 useEffect(()=>{
  if(mode!=='live'||!assetId)return;
  setLoading(true);
  setErr('');
  Promise.all([api.provenance.graph(assetId),api.provenance.history(assetId)])
   .then(([g,h])=>{setGraphData(g);setHistory(h||[]);setS(null);})
   .catch(e=>setErr(e.message||'Could not load provenance graph.'))
   .finally(()=>setLoading(false));
 },[mode,assetId]);

 if(mode==='live'){
  const rfNodes=(graphData?.nodes||[]).map(n=>({id:n.id,type:'ox',position:n.position||{x:0,y:0},data:{kind:n.data?.kind||'asset',label:n.data?.label||n.id}}));
  const rfEdges=(graphData?.edges||[]).map(e=>({id:e.id,source:e.source,target:e.target,label:e.label,animated:true}));
  return <>
   <h1 className="text-3xl font-bold mb-2">Provenance graph</h1>
   <p className="mb-3 text-(--mute)">Live asset lineage. Select an uploaded asset to inspect its provenance nodes and audit history.</p>
   {err&&<p role="alert" className="card mb-3 text-(--block)">{err}</p>}
   {assets.length?<select className="field mb-3" value={assetId} onChange={e=>setAssetId(e.target.value)}>{assets.map(a=><option key={a.id} value={a.id}>{a.filename} ({a.kind})</option>)}</select>:<div className="card mb-3 text-(--mute)">No uploaded assets yet. Upload media first to generate a provenance graph.</div>}
   <div className="card h-[58vh] p-0!">
    {loading?<div className="h-full grid place-items-center text-(--mute)">Loading provenance graph...</div>:
     <ReactFlow fitView colorMode="dark" nodeTypes={types} onNodeClick={(_,n)=>setS([n.id,n.data.kind,n.data.label,'','',''])} nodes={rfNodes} edges={rfEdges}><Background/><Controls/></ReactFlow>}
   </div>
   {s&&<div className="card mt-3"><b>{s[2]}</b> ({s[1]})</div>}
   {history.length>0&&<div className="card mt-3"><h2 className="font-bold mb-2">Lineage events</h2><ul className="space-y-1 text-sm">{history.map((h,i)=><li key={i} className="text-(--mute)">{h.relation} · {h.created_at}</li>)}</ul></div>}
  </>;
 }

 return <><h1 className="text-3xl font-bold mb-2">Provenance graph</h1><p className="mb-3 opacity-70">Sample history. Drag to pan, scroll to zoom, use the fit button to reset.</p><div className="card h-[60vh] p-0!"><ReactFlow fitView colorMode="dark" nodeTypes={types} onNodeClick={(_,n)=>setS(N.find(x=>x[0]===n.id))}
 nodes={N.map(n=>({id:n[0],type:'ox',position:{x:n[3],y:n[4]},data:{kind:n[1],label:n[2]}}))}
 edges={L.map(([a,b,label,rev])=>({id:a+b,source:a,target:b,label:rev?'← '+label:label,animated:true}))}><Background/><Controls/></ReactFlow></div><div className="card mt-3"><b>{s[2]}</b> ({s[1]})<p>{s[5]}</p></div></>}

const Pic=({url,name,style})=><div className="h-44 overflow-hidden rounded bg-(--bg) grid place-items-center">{url?<img src={url} alt={name} className="h-full w-full object-contain" style={style}/>:<div className="h-full w-full grid place-items-center text-white" style={{background:'linear-gradient(135deg,#143cfb,#c84a59 60%,#ce9e33)',...style}}>Sample placeholder</div>}</div>;
const T={Crop:{transform:'scale(1.5)'},Compression:{filter:'blur(1.5px) contrast(1.4)'},Resize:{transform:'scale(.45)'},'Metadata removal':{}};
export function Viz({i,r,url}){
 const x=r.results[i],[t,setT]=useState('Crop'),img=r.type.startsWith('image')?url:null;
 if(i===2)return <div className="card mt-3"><h2>Localization heatmap (illustrative)</h2><div className="relative mt-2"><Pic url={img} name={r.name}/><div className="absolute inset-0 grid grid-cols-12 grid-rows-6">{[...Array(72)].map((_,k)=>{const d=Math.hypot(k%12-7,Math.floor(k/12)-2);return <div key={k} style={{background:x.status==='Pass'?'#19d98b22':`rgba(255,60,60,${Math.max(.05,.75-d*.22)})`}}/>})}</div></div></div>;
 if(i===3)return <div className="card mt-3 grid sm:grid-cols-2 gap-3"><figure><Pic url={img} name={r.name}/><figcaption>Uploaded: {r.name}</figcaption></figure><figure><Pic/><figcaption>{x.status==='Pass'?'Closest registered asset, below threshold':'Registered: Monsoon Over Nilgiris (OX-R-101)'}</figcaption></figure><p className="sm:col-span-2">Simulated similarity: <b style={{color:C[x.status]}}>{x.score}%</b></p></div>;
 if(i===7)return <div className="card mt-3"><div className="flex flex-wrap gap-2 mb-3">{Object.keys(T).map(k=><button key={k} className={k===t?'btn':'ghost'} onClick={()=>setT(k)}>{k}</button>)}</div><div className="grid sm:grid-cols-2 gap-3"><figure><Pic url={img} name="before"/><figcaption>Before: {x.score}% detection score</figcaption></figure><figure><Pic url={img} name="after" style={T[t]}/><figcaption>After {t.toLowerCase()}: {Math.max(0,x.score-6-Object.keys(T).indexOf(t)*4)}% (simulated)</figcaption></figure></div></div>;
 return null}
