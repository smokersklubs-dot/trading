import React,{useEffect,useRef,useState} from 'react';
import {createChart,CandlestickSeries,LineSeries,HistogramSeries} from 'lightweight-charts';

const format=n=>Number.isFinite(n)?new Intl.NumberFormat('fr-FR',{maximumFractionDigits:2}).format(n):'—';
function sma20(bars){
  return bars.flatMap((b,i)=>i<19?[]:[{time:b.ts/1000,value:bars.slice(i-19,i+1).reduce((a,c)=>a+c.close,0)/20}]);
}
export default function Chart({data,equity=false}){
  const host=useRef(null),instance=useRef(null);
  const [range,setRange]=useState(120),[volume,setVolume]=useState(true),[average,setAverage]=useState(false),[hover,setHover]=useState(null);
  const last=data?.at(-1),current=hover||last;
  useEffect(()=>{
    if(!host.current||!data?.length)return;
    const chart=createChart(host.current,{
      autoSize:true,height:equity?280:370,
      layout:{background:{color:'#101923'},textColor:'#a5b6c8',attributionLogo:true},
      grid:{vertLines:{color:'#1d2b37'},horzLines:{color:'#1d2b37'}},
      rightPriceScale:{borderColor:'#2b3b48',scaleMargins:{top:.12,bottom:(!equity&&volume) ? .25 : .12}},
      timeScale:{timeVisible:true,borderColor:'#2b3b48'},
      crosshair:{vertLine:{color:'#768da3'},horzLine:{color:'#768da3'}}
    });
    instance.current=chart;
    const series=equity?chart.addSeries(LineSeries,{color:'#50d9b3',lineWidth:2}):chart.addSeries(CandlestickSeries,{upColor:'#46cfa4',downColor:'#eb7289',borderVisible:false,wickUpColor:'#46cfa4',wickDownColor:'#eb7289'});
    series.setData(data.map(x=>equity?{time:x.ts/1000,value:x.equity}:{time:x.ts/1000,open:x.open,high:x.high,low:x.low,close:x.close}));
    if(!equity&&volume){
      const hist=chart.addSeries(HistogramSeries,{priceScaleId:'',priceFormat:{type:'volume'},lastValueVisible:false,priceLineVisible:false});
      hist.priceScale().applyOptions({scaleMargins:{top:.8,bottom:0}});
      hist.setData(data.map(b=>({time:b.ts/1000,value:b.volume,color:b.close>=b.open?'#267c69':'#95475b'})));
    }
    if(!equity&&average){
      const ma=chart.addSeries(LineSeries,{color:'#e4b75e',lineWidth:1,lastValueVisible:false,priceLineVisible:false});
      ma.setData(sma20(data));
    }
    const lookup=new Map(data.map(b=>[b.ts/1000,b]));
    const move=p=>setHover(lookup.get(p.time)||null);
    chart.subscribeCrosshairMove(move);
    chart.timeScale().fitContent();
    return()=>{chart.unsubscribeCrosshairMove(move);chart.remove();instance.current=null;};
  },[data,equity,volume,average]);
  useEffect(()=>{
    const chart=instance.current;
    if(!chart||!data?.length)return;
    if(range===0||equity)chart.timeScale().fitContent();
    else chart.timeScale().setVisibleLogicalRange({from:Math.max(0,data.length-range),to:data.length-1});
  },[data,range,equity,volume,average]);
  useEffect(()=>{setHover(null)},[data]);
  return <div className="chart-module">
    {!equity&&<div className="chart-toolbar">
      <div className="segmented" aria-label="Fenêtre du graphique">{[[60,'60'],[120,'120'],[0,'Tout']].map(([n,label])=><button type="button" key={n} aria-pressed={range===n} onClick={()=>setRange(n)}>{label}</button>)}</div>
      <div className="segmented"><button type="button" aria-pressed={volume} onClick={()=>setVolume(!volume)}>Volume</button><button type="button" aria-pressed={average} onClick={()=>setAverage(!average)}>SMA 20</button></div>
    </div>}
    {!equity&&current&&<div className="ohlc-readout" aria-label="Valeurs OHLC">{[['O',current.open],['H',current.high],['B',current.low],['C',current.close],['Vol',current.volume]].map(([k,v])=><span key={k}>{k} <strong>{format(v)}</strong></span>)}</div>}
    <div ref={host} className={'chart '+(equity?'equity-chart':'market-chart')} aria-label={equity?'Courbe de capital':'Graphique OHLC'}/>
    {!data?.length&&<p className="empty-state">Aucune donnée à afficher.</p>}
    {equity&&current&&<p className="chart-summary">Capital observé : {format(current.equity)} unités de compte</p>}
  </div>;
}
