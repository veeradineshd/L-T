import {useEffect,useState} from 'react';
export function useStore(k,init){const [v,set]=useState(()=>{try{return JSON.parse(localStorage.getItem('ox_'+k))??init}catch{return init}});
 useEffect(()=>{try{localStorage.setItem('ox_'+k,JSON.stringify(v))}catch{}},[k,v]);return [v,set]}
export const MODULES=[
['Generator family','Estimates whether content is synthetic and which family produced it.','Diffusion-model artefacts in high-frequency bands'],
['Metadata contradiction','Compares EXIF and file claims with content traits.','EXIF camera model conflicts with sensor noise pattern'],
['Partial synthesis','Localises edited regions, timestamps and audio segments.','Suspicious region; 00:12–00:19 video, 3.2–4.8 s audio'],
['Rights radar','Compares against registered protected assets.','Visual match with “Monsoon Over Nilgiris” (OX-R-101)'],
['Identity consent','Checks face and voice matches against consent records.','Voice match: Meera Iyer, consent expired'],
['Memorisation probe','Looks for similarity to known copyrighted works.','Composition resembles a catalogued work'],
['Policy compliance','Evaluates organisational and regional policy rules.','Rule SYN-01 (label synthetic media) not met'],
['Red-team robustness','Tests crop, compression, resize and metadata removal.','Confidence drops under 40% JPEG compression']];
const rnd=(s,i)=>{let h=i*7919+13;for(const c of s)h=(h*31+c.charCodeAt(0))%100003;return h%100};
export function analyse(name,hash,type='image/jpeg',date=new Date().toISOString(),force){
 const bias=force??['GO','FLAG','BLOCK'][rnd(name+hash,1)%3];
 const results=MODULES.map((m,i)=>{const r=rnd(name+hash,i+2);let score=bias==='GO'?5+r%30:25+r%35;
  if((bias==='FLAG'&&[1,2].includes(i))||(bias==='BLOCK'&&[3,4,6].includes(i)))score=bias==='BLOCK'?82+r%16:58+r%14;
  return {score,status:score>=75?'Fail':score>=55?'Warn':'Pass'}});
 const verdict=results.some(r=>r.status==='Fail')?'BLOCK':results.some(r=>r.status==='Warn')?'FLAG':'GO';
 return {id:'OX-'+Date.now().toString(36).toUpperCase().slice(-5)+rnd(name,9),name,hash,type,date,results,verdict}}
export const SEED=['campaign-hero.jpg|GO','ceo-statement.mp4|BLOCK','podcast-intro.wav|FLAG','brand-brief.pdf|GO','festival-poster.png|FLAG','product-teaser.mp4|GO']
 .map((s,i)=>{const [n,v]=s.split('|');return {...analyse(n,'demo'+i,n.endsWith('mp4')?'video/mp4':n.endsWith('wav')?'audio/wav':n.endsWith('pdf')?'application/pdf':'image/jpeg',new Date(Date.now()-i*864e5).toISOString(),v),id:'OX-10'+(42-i)}});
export const ASSETS=[{id:'OX-R-101',title:'Monsoon Over Nilgiris',owner:'Kavin Studios',licence:'All rights reserved',registered:'2025-03-14'},{id:'OX-R-102',title:'Temple Bells Loop',owner:'Anika Rao',licence:'CC BY-NC',registered:'2025-11-02'}];
export const CONSENT=[{id:'C1',person:'Meera Iyer',type:'Voice',purpose:'Ad narration',validity:'2026-06-30',revoked:''},{id:'C2',person:'Arjun Das',type:'Face',purpose:'Product film',validity:'2027-05-01',revoked:''},{id:'C3',person:'Sana Ali',type:'Face',purpose:'Event promo',validity:'2027-01-20',revoked:'yes'}];
export const consentStatus=c=>c.revoked?'Revoked':new Date(c.validity)<new Date()?'Expired':'Active';
