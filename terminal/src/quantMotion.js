import {useEffect,useState} from 'react';

// Eased 0→1 progress that restarts whenever `key` changes. Reduced motion jumps to 1.
export function useProgress(key,ms=1500){
 const [t,setT]=useState(0);
 useEffect(()=>{
  const reduce=typeof window!=='undefined'&&window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  if(reduce){setT(1);return;}
  setT(0);let raf;const t0=performance.now();
  const tick=now=>{const x=Math.min(1,(now-t0)/ms);setT(1-Math.pow(1-x,3));if(x<1)raf=requestAnimationFrame(tick)};
  raf=requestAnimationFrame(tick);return()=>cancelAnimationFrame(raf);
 },[key,ms]);
 return t;
}

// Numbers coming from the API may be Decimal strings; null/undefined/non-finite stay null.
export const num=x=>{if(x==null||x==='')return null;const n=Number(x);return Number.isFinite(n)?n:null};
export const fr=(v,d=2)=>v.toLocaleString('fr-FR',{minimumFractionDigits:d,maximumFractionDigits:d});
export const eur=v=>v==null?null:(v<0?'−':'')+fr(Math.abs(v))+' €';
export const pct=(v,d=2)=>v==null?null:(v>0?'+':v<0?'−':'')+fr(Math.abs(v),d)+' %';
export const dateUtc=s=>{if(s==null)return '—';const d=new Date(Number(s)*1000);return Number.isNaN(d.getTime())?'—':d.toISOString().slice(0,10)};
export const timeUtc=s=>{const d=new Date(Number(s)*1000);return Number.isNaN(d.getTime())?'—':d.toISOString().slice(5,16).replace('T',' ')};

// Line path over a [lo,hi] range in a W×H box.
export function linePath(values,lo,hi,W,H,xs){
 const n=values.length;if(n<2)return '';
 const y=v=>H-(v-lo)/(hi-lo||1)*H;
 return values.map((v,i)=>(i?'L':'M')+(xs?xs[i]:i/(n-1)*W).toFixed(1)+' '+y(v).toFixed(1)).join(' ');
}
export function niceRange(values,pad=.08){
 let lo=Math.min(...values),hi=Math.max(...values);if(lo===hi){lo-=1;hi+=1}
 const span=hi-lo;return [lo-span*pad,hi+span*pad];
}
