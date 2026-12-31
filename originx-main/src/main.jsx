import {useState,useEffect} from 'react';
import {LayoutDashboard,Bell,Upload,Activity,Boxes,Network,Vault,UserCheck,FileText,Settings,Lock,KeyRound,ShieldCheck,Fingerprint,Shield} from 'lucide-react';
import {Graph,say} from './ui';import {createRoot} from 'react-dom/client';
import {BrowserRouter,Routes,Route,NavLink,Navigate,useNavigate,useLocation} from 'react-router-dom';
import {spot} from './fx';
import '@xyflow/react/dist/style.css';import './index.css';
import {useStore,SEED,ASSETS,CONSENT,consentStatus} from './data';
import * as P from './pages';
import {Dashboard} from './dashboard';
import {api,getSession,setSession,clearSession} from './api';

const NAV=[
 ['Overview',[['','Dashboard',LayoutDashboard],['notifications','Notifications',Bell]]],
 ['Analyse',[['upload','Upload Media',Upload],['analysis','Analysis Hub',Activity],['modules','Verification Modules',Boxes],['graph','Provenance Graph',Network]]],
 ['Protect',[['vault','Rights Vault',Vault],['consent','Consent Manager',UserCheck],['policies','Policies',Shield]]],
 ['Records',[['reports','Reports',FileText],['settings','Settings',Settings]]],
];
const media={};

function Gate({name,children}){const [pw]=useStore('vpw','Vault@123'),[err,setErr]=useState(''),[open,setOpen]=useState(false);
 if(open)return <><button className="ghost mb-3" onClick={()=>setOpen(false)}>Lock now</button>{children}</>;
 return <div className="relative min-h-[72vh] grid place-items-center overflow-hidden py-8">
  <div className="pointer-events-none absolute inset-0 grid place-items-center" aria-hidden="true">
   <div className="h-96 w-96 rounded-full bg-[#6366f1]/12 blur-3xl -translate-x-24 -translate-y-12"/>
   <div className="absolute h-80 w-80 rounded-full bg-[#0ea5e9]/12 blur-3xl translate-x-28 translate-y-16"/>
   <div className="absolute h-[420px] w-[420px] rounded-full border border-dashed border-[#6366f1]/20"/>
   <div className="absolute h-[560px] w-[560px] rounded-full border border-[#0ea5e9]/15"/>
   <div className="hidden sm:grid absolute -translate-x-56 -translate-y-32 h-12 w-12 place-items-center rounded-2xl border border-(--line) bg-(--panel) text-[#6366f1]/70 shadow-sm -rotate-12"><Fingerprint size={22}/></div>
   <div className="hidden sm:grid absolute translate-x-56 -translate-y-24 h-12 w-12 place-items-center rounded-2xl border border-(--line) bg-(--panel) text-[#0ea5e9]/70 shadow-sm rotate-12"><ShieldCheck size={22}/></div>
   <div className="hidden sm:grid absolute -translate-x-52 translate-y-28 h-11 w-11 place-items-center rounded-2xl border border-(--line) bg-(--panel) text-[#10b981]/70 shadow-sm rotate-6"><KeyRound size={18}/></div>
  </div>
  <form className="card relative z-10 w-full max-w-sm space-y-4 overflow-hidden text-center" onSubmit={e=>{e.preventDefault();if(e.target.p.value===pw){setErr('');setOpen(true)}else{setErr('Wrong password. Try again.');e.target.reset()}}}>
   <div className="mx-auto grid h-16 w-16 place-items-center rounded-2xl bg-gradient-to-br from-[#4f46e5] to-[#0ea5e9] text-white shadow-lg shadow-[#4f46e5]/25 ring-4 ring-[#6366f1]/15"><Lock size={28}/></div>
   <h2 className="text-2xl font-bold">{name} is locked</h2>
   <div className="relative"><KeyRound size={16} className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-(--mute)"/><input name="p" type="password" autoFocus required aria-label="Protection password" placeholder="Protection password" className="field pl-10!"/></div>
   {err&&<p role="alert" className="text-(--block) text-sm">{err}</p>}
   <button className="btn w-full">Unlock</button>
   <p className="text-xs text-(--mute)">Demo password, unless changed in Settings: Vault@123</p>
  </form>
 </div>}

function Login({onLiveLogin,onDemoLogin,backendHealth}){
 const [show,setShow]=useState(false),[msg,setMsg]=useState(''),[view,setView]=useState('login'),[rem,setRem]=useState(true),[busy,setBusy]=useState(false);

 const submit=async e=>{
  e.preventDefault();
  const f=new FormData(e.target);
  const email=String(f.get('email')||'').trim();
  const password=String(f.get('password')||'');
  setMsg('');setBusy(true);
  try{
   if(view==='forgot'){
    const res=await api.auth.recover(email);
    setMsg(res?.message||'If the account exists, a recovery email has been sent.');
    return;
   }
   if(view==='register'){
    const full_name=String(f.get('full_name')||'').trim();
    const organisation_name=String(f.get('organisation_name')||'').trim();
    const reg=await api.auth.register({email,password,full_name,organisation_name});
    if(!reg?.session?.access_token){
     setMsg('Account created. Check your email to confirm, then sign in.');
     setView('login');
     return;
    }
    setSession({...reg.session,org_id:reg.organisation_id},rem);
    const me=await api.auth.me();
    const m=me.memberships?.[0];
    const sess={...reg.session,user:me,org_id:m?.organisation_id||reg.organisation_id,role:m?.role||'administrator'};
    setSession(sess,rem);
    onLiveLogin(sess);
    return;
   }
   const tokens=await api.auth.login(email,password);
   setSession(tokens,rem);
   const me=await api.auth.me();
   const m=me.memberships?.[0];
   const sess={...tokens,user:me,org_id:m?.organisation_id||null,role:m?.role||'analyst'};
   setSession(sess,rem);
   onLiveLogin(sess);
  }catch(err){
   clearSession();
   setMsg(err?.message||'Authentication failed.');
  }finally{
   setBusy(false);
  }
 };

 return <div className="login-shell min-h-screen"><section className="login-media relative flex items-center justify-center overflow-hidden bg-transparent p-2 lg:min-h-screen lg:p-4"><div className="login-video-stage relative w-full max-w-4xl lg:scale-[1.08]"><video className="login-video-halo pointer-events-none select-none absolute inset-0 h-full w-full object-cover" src="/Create_brand_animation_44ec1c37.mp4" autoPlay loop muted playsInline preload="auto" disablePictureInPicture disableRemotePlayback aria-hidden="true"/><video className="login-video pointer-events-none select-none relative block h-auto w-full" src="/Create_brand_animation_44ec1c37.mp4" autoPlay loop muted playsInline preload="auto" disablePictureInPicture disableRemotePlayback controlsList="nodownload noplaybackrate noremoteplayback" aria-hidden="true"/></div></section>
 <form onSubmit={submit} className="login-form m-auto w-full max-w-sm p-6 space-y-3">
  <h1 className="text-2xl">{view==='forgot'?'Reset password':view==='register'?'Create account':'Sign in'}</h1>
  {backendHealth===false&&<p className="text-xs rounded-xl bg-amber-500/15 text-amber-800 px-3 py-2">Backend offline on {api.baseUrl}. Start FastAPI or use offline preview below.</p>}
  {view==='register'&&<>
   <input className="field" name="full_name" type="text" placeholder="Full name"/>
   <input className="field" name="organisation_name" type="text" placeholder="Organisation name" minLength={2} required/>
  </>}
  <input className="field" name="email" type="email" placeholder="Email" required/>
  {view!=='forgot'&&<>
   <div className="flex gap-2"><input className="field" name="password" type={show?'text':'password'} placeholder="Password" minLength={view==='register'?8:1} required/><button type="button" className="ghost" onClick={()=>setShow(!show)}>{show?'Hide':'Show'}</button></div>
   <label className="block text-sm"><input type="checkbox" checked={rem} onChange={e=>setRem(e.target.checked)}/> Remember me</label>
  </>}
  {msg&&<p role="status" className="text-sm text-(--block)">{msg}</p>}
  <button className="btn w-full" disabled={busy}>{busy?'Please wait...':view==='forgot'?'Send reset link':view==='register'?'Create account':'Sign in'}</button>
  {view==='login'&&<button type="button" className="ghost w-full" onClick={()=>onDemoLogin(rem)}>Offline preview (demo)</button>}
  <div className="flex justify-between text-sm">
   <button type="button" className="underline" onClick={()=>{setView(view==='register'?'login':'register');setMsg('')}}>{view==='register'?'Back to sign in':'Create account'}</button>
   <button type="button" className="underline" onClick={()=>{setView(view==='forgot'?'login':'forgot');setMsg('')}}>{view==='forgot'?'Back to sign in':'Forgot password?'}</button>
  </div>
 </form></div>}

function MembersCard(){
 const [members,setMembers]=useState([]),[email,setEmail]=useState(''),[role,setRole]=useState('analyst'),[err,setErr]=useState('');
 const load=()=>api.users.list().then(setMembers).catch(e=>setErr(e.message));
 useEffect(()=>{load()},[]);
 const add=async e=>{
  e.preventDefault();setErr('');
  try{await api.users.add({email,role});setEmail('');say('Member added');load();}
  catch(e2){setErr(e2.message||'Could not add member.')}
 };
 return <div className="card space-y-3">
  <h2 className="font-bold text-lg">Organisation members</h2>
  {err&&<p className="text-sm text-(--block)">{err}</p>}
  <form onSubmit={add} className="flex flex-wrap gap-2">
   <input className="field flex-1" type="email" required placeholder="User email" value={email} onChange={e=>setEmail(e.target.value)}/>
   <select className="field w-36" value={role} onChange={e=>setRole(e.target.value)}>{['analyst','reviewer','publisher','administrator'].map(r=><option key={r}>{r}</option>)}</select>
   <button className="btn">Add</button>
  </form>
  <div className="divide-y divide-(--line) text-sm">
   {members.map(m=><div key={m.id} className="py-2 flex justify-between items-center gap-2"><span className="truncate">{m.user_id}</span><span className="text-(--mute)">{m.role}</span></div>)}
  </div>
 </div>;
}

function App(){
 const [session,setSessState]=useState(()=>getSession());
 const [demoAuth,setDemoAuth]=useState(()=>!!(localStorage.getItem('ox_auth')||sessionStorage.getItem('ox_auth')));
 const mode=session?.access_token?'live':demoAuth?'demo':null;

 const [reports,setReports]=useStore('reports',SEED),[assets,setAssets]=useStore('assets',ASSETS),[consent,setConsent]=useStore('consent',CONSENT);
 const [notes,setNotes]=useStore('notes',[{t:'BLOCK: ceo-statement.mp4'},{t:'FLAG: podcast-intro.wav'},{t:'GO: campaign-hero.jpg'},{t:'Rights warning: possible match with OX-R-101'}]);
 const [prefs,setPrefs]=useStore('prefs',{name:'Demo Analyst',dark:false,alerts:true});
 const [,setVpw]=useStore('vpw','Vault@123');
 const [open,setOpen]=useState(false),[menu,setMenu]=useState(false),[toast,setToast]=useState(''),[health,setHealth]=useState(null),[backendUp,setBackendUp]=useState(null),nav=useNavigate(),{pathname}=useLocation();

 document.documentElement.className=prefs.dark?'dark':'';
 const notify=t=>{if(prefs.alerts){setNotes(n=>[{t},...n]);say(t)}};

 const logout=async()=>{
  if(mode==='live'){try{await api.auth.logout()}catch{/* ignore */}}
  clearSession();setSessState(null);
  localStorage.removeItem('ox_auth');sessionStorage.removeItem('ox_auth');setDemoAuth(false);
  nav('/');
 };

 useEffect(()=>{
  let t;
  const h=e=>{setToast(e.detail);clearTimeout(t);t=setTimeout(()=>setToast(''),2500)};
  const exp=()=>{clearSession();setSessState(null);say('Session expired. Please sign in again.')};
  addEventListener('toast',h);addEventListener('ox:expired',exp);
  api.healthReady().then(h2=>{setHealth(h2);setBackendUp(true)}).catch(()=>setBackendUp(false));
  return()=>{removeEventListener('toast',h);removeEventListener('ox:expired',exp)};
 },[mode]);

 if(!mode)return <Login backendHealth={backendUp} onLiveLogin={s=>{setSessState(s);nav('/')}} onDemoLogin={rem=>{(rem?localStorage:sessionStorage).setItem('ox_auth','1');setDemoAuth(true);nav('/')}}/>;

 const switchOrg=orgId=>{
  const updated={...session,org_id:orgId,role:session?.user?.memberships?.find(m=>m.organisation_id===orgId)?.role||session?.role};
  setSession(updated,!!localStorage.getItem('ox_session'));
  setSessState(updated);
  nav('/');
 };

 const reminders=mode==='demo'?consent.filter(c=>!c.revoked&&(new Date(c.validity)-Date.now())<30*864e5).map(c=>({t:`Consent ${consentStatus(c)==='Expired'?'expired':'expiring soon'}: ${c.person}`,fixed:true})):[];
 const all=[...reminders,...notes],unread=notes.filter(n=>!n.read).length+reminders.length;
 const displayName=mode==='live'?(session?.user?.full_name||session?.user?.email||'Signed in'):prefs.name;

 return <div onPointerMove={spot} className="lg:grid lg:grid-cols-[260px_1fr] min-h-screen"><div className="aurora" aria-hidden="true"><i/><i/></div>
 {open&&<div className="fixed inset-0 bg-black/60 z-30 lg:hidden" onClick={()=>setOpen(false)}/>}
 <aside className={'fixed inset-y-0 left-0 w-64 z-40 overflow-y-auto transition-transform bg-[#0f172a] text-white p-4 lg:sticky lg:top-3 lg:h-[calc(100vh-1.5rem)] lg:m-3 lg:w-auto lg:rounded-[32px] lg:translate-x-0 lg:visible '+(open?'translate-x-0':'-translate-x-full invisible')}><b className="display text-3xl">OriginX</b>
 <nav>{NAV.map(([g,items])=><div key={g} className="mt-4"><p className="px-3 text-sm text-white/50">{g}</p>{items.map(([to,l,I])=><NavLink key={l} to={'/'+to} end={!to} onClick={()=>setOpen(false)} className={({isActive})=>'flex gap-2 items-center px-3 py-2 rounded-full transition-all hover:translate-x-1 '+(isActive?'bg-[#4f46e5] text-white font-semibold shadow-sm':'hover:bg-white/10')}><I size={18}/>{l}{to==='notifications'&&unread?` (${unread})`:''}</NavLink>)}</div>)}<button className="px-3 py-3" onClick={logout}>Log out</button></nav></aside>
 <main className="p-4 lg:p-7 min-w-0"><div className="sticky top-0 z-20 backdrop-blur-xl py-2 flex flex-wrap gap-2 mb-4 items-center"><button className="ghost lg:hidden" onClick={()=>setOpen(true)}>Menu</button>
 <span className="rounded-full border border-current px-3 py-1 text-sm">{mode==='live'?`Live Backend · ${session?.role||'member'}`:'Offline preview · simulated'}</span>
 {mode==='live'&&(session?.user?.memberships?.length||0)>1&&<select className="field w-auto! py-1!" value={session.org_id||''} onChange={e=>switchOrg(e.target.value)}>{session.user.memberships.map(m=><option key={m.organisation_id} value={m.organisation_id}>{m.organisation_id.slice(0,8)} ({m.role})</option>)}</select>}
 <form className="flex-1" onSubmit={e=>{e.preventDefault();nav('/reports?q='+encodeURIComponent(e.target.q.value))}}><input name="q" className="field" placeholder="Search all analyses, then press Enter"/></form><button className="ghost" onClick={()=>setMenu(!menu)}>{displayName}</button></div>
 {menu&&<div className="card mb-3 flex gap-3" onClick={()=>setMenu(false)}><NavLink to="/settings">Profile and settings</NavLink><button onClick={logout}>Log out</button></div>}
 <div key={pathname} className="page"><Routes>
 <Route path="/" element={<Dashboard reports={reports} mode={mode} health={health}/>}/>
 <Route path="/upload" element={<P.Upload setReports={setReports} media={media} notify={notify} mode={mode}/>}/>
 <Route path="/analysis" element={<P.Reports reports={reports} title="Analysis hub" mode={mode}/>}/>
 <Route path="/reports" element={<P.Reports reports={reports} mode={mode}/>}/>
 <Route path="/reports/:id" element={<P.Report reports={reports} media={media} mode={mode} notify={notify}/>}/>
 <Route path="/modules/:n?" element={<P.Modules reports={reports} media={media} mode={mode} health={health}/>}/>
 <Route path="/graph" element={<Graph mode={mode}/>}/>
 <Route path="/vault" element={<Gate key="Rights Vault" name="Rights Vault"><P.Records key="v" title="Rights Vault" rows={assets} setRows={setAssets} reports={reports} fields={['title','owner','licence','registered']} mode={mode}/></Gate>}/>
 <Route path="/consent" element={<Gate key="Consent Manager" name="Consent Manager"><P.Records key="c" consent title="Consent Manager" rows={consent} setRows={setConsent} fields={['person','type','purpose','validity']} mode={mode}/></Gate>}/>
 <Route path="/policies" element={<P.Policies mode={mode}/>}/>
 <Route path="/notifications" element={<><h1 className="text-3xl mb-3">Notifications</h1><button className="ghost mb-3" onClick={()=>setNotes(n=>n.map(x=>({...x,read:true})))}>Mark all as read</button>{all.map((n,i)=><div key={i} className={'card mb-2 flex justify-between '+(n.read?'opacity-50':'')}>{n.t}{!n.fixed&&!n.read&&<button onClick={()=>setNotes(a=>a.map(x=>x===n?{...x,read:true}:x))}>Mark read</button>}</div>)}</>}/>
 <Route path="/settings" element={<div className="space-y-3 max-w-lg"><h1 className="text-3xl">Settings</h1>
  {mode==='live'&&<div className="card space-y-1 text-sm"><h2 className="font-bold text-base">Account & Session</h2><p>Email: <b>{session?.user?.email}</b></p><p>Role: <b>{session?.role}</b></p><p>Organisation: <b>{session?.org_id||'None'}</b></p></div>}
  {mode==='live'&&session?.role==='administrator'&&<MembersCard/>}
  <div className="card space-y-2"><label>Display name<input className="field" value={prefs.name} onChange={e=>setPrefs({...prefs,name:e.target.value})}/></label>{[['dark','Dark theme'],['alerts','Analysis notifications']].map(([k,l])=><label key={k} className="block"><input type="checkbox" checked={!!prefs[k]} onChange={e=>setPrefs({...prefs,[k]:e.target.checked})}/> {l}</label>)}</div>
  <form className="card space-y-2" onSubmit={e=>{e.preventDefault();if(e.target.old.value!==(JSON.parse(localStorage.getItem('ox_vpw')||'null')??'Vault@123'))return say('Current vault password is wrong');setVpw(e.target.next.value);e.target.reset();say('Vault password changed')}}><h2>Rights Vault and Consent Manager lock</h2><input name="old" type="password" required className="field" placeholder="Current password"/><input name="next" type="password" minLength="8" required className="field" placeholder="New password"/><button className="btn">Change lock password</button></form>
  <div className="card text-sm text-(--mute)">OriginX V6.1 · Backend {backendUp?'reachable':'offline'} · {health?`OPA: ${health.opa?'ready':'missing'} · AI detector: ${health.ai_detector}`:'Start FastAPI on port 8000 for live verification.'}</div></div>}/>
 <Route path="*" element={<Navigate to="/"/>}/></Routes></div></main>
 {toast&&<div role="status" className="fixed bottom-4 right-4 btn">{toast}</div>}</div>}

createRoot(document.getElementById('root')).render(<BrowserRouter><App/></BrowserRouter>);
