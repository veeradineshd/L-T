import {useEffect,useState} from 'react';
export function Count({to}){const [n,set]=useState(0);useEffect(()=>{if(matchMedia('(prefers-reduced-motion: reduce)').matches)return set(to);let f,s;const step=t=>{s??=t;const k=Math.min(1,(t-s)/900);set(Math.round(to*k));if(k<1)f=requestAnimationFrame(step)};f=requestAnimationFrame(step);return()=>cancelAnimationFrame(f)},[to]);return n}
export const spot=e=>{const c=e.target.closest('.card');if(!c)return;const b=c.getBoundingClientRect();c.style.setProperty('--x',e.clientX-b.left+'px');c.style.setProperty('--y',e.clientY-b.top+'px')};
