import {useState} from 'react';
import {ResponsiveContainer,LineChart,Line,CartesianGrid,XAxis,YAxis,Tooltip,BarChart,Bar,PieChart,Pie,Cell,ComposedChart,LabelList,ReferenceLine,Legend} from 'recharts';
import {axisNumber,closeValues,exactNumber,finiteValues,focusedDomain,zeroDomain,detailBarBase,barInterval,shareOfTotal,roundedTicks} from './chartScale';
export type ChartPoint={name:string;value:number|null;share?:number|null};
export type ChartKind='bar'|'line'|'pie'|'funnel'|'pareto';
interface Props{points:ChartPoint[];kind:ChartKind;label:string;percent?:boolean;complete?:boolean}
function CategoryTick({x=0,y=0,payload}:{x?:number;y?:number;payload?:{value?:string}}){
 const name=payload?.value??'';
 const chars=Array.from(name);
 const split=chars.length>30?chars.slice(0,31).join('').lastIndexOf(' '):-1;
 const first=split>8?chars.slice(0,split).join(''):chars.slice(0,30).join('');
 const rest=split>8?chars.slice(split+1):chars.slice(30);
 const second=rest.length>32?rest.slice(0,31).join('')+'…':rest.join('');
 return <text x={x-10} y={y} textAnchor="end" dominantBaseline="central" fill="#667085" fontSize={13}>
  <title>{name}</title>
  <tspan x={x-10} dy={second?-8:0}>{first}</tspan>{second&&<tspan x={x-10} dy={16}>{second}</tspan>}
 </text>;
}
const donutColors=['#3568ed','#149c92','#8060cf','#d39a26','#2995ba','#c56c90','#65798e','#7d9c3d'];
const amount=(value:number|null)=>value===null?'—':new Intl.NumberFormat('uk-UA',{minimumFractionDigits:2,maximumFractionDigits:2}).format(value);
const percentage=(value:number|null)=>value===null?'—':`${new Intl.NumberFormat('uk-UA',{minimumFractionDigits:2,maximumFractionDigits:2}).format(value)}%`;
function DonutChart({points,label,percent=false,complete=true}:Omit<Props,'kind'>){
 const numbers=finiteValues(points.map(p=>p.value));
 const hasNegative=numbers.some(v=>v<0);
 const total=numbers.reduce((sum,v)=>sum+v,0);
 const usd=/USD|виручк/i.test(label)&&!percent;
 const items=points.map((point,index)=>({...point,color:donutColors[index%donutColors.length],share:typeof point.share==='number'&&Number.isFinite(point.share)?point.share:percent?point.value:complete?shareOfTotal(point.value,total):null}));
 const valueText=(value:number|null)=>`${amount(value)}${usd&&value!==null?' USD':percent&&value!==null?'%':''}`;
 return <div className="analytics-chart donut-analytics"><div className="donut-layout"><div className="donut-visual">
 {numbers.length>0&&total>0&&!hasNegative?<><ResponsiveContainer width="100%" height="100%"><PieChart><Pie isAnimationActive={false} data={items} dataKey="value" nameKey="name" innerRadius="59%" outerRadius="86%" paddingAngle={2} cornerRadius={4} stroke="#fff" strokeWidth={2} label={false} labelLine={false}>{items.map((item,index)=><Cell key={index} fill={item.color}/>)}</Pie><Tooltip content={({active,payload})=>{if(!active||!payload?.length)return null;const item=payload[0].payload as typeof items[number];return <div className="donut-tooltip"><strong>{item.name}</strong><span>{valueText(item.value)}</span><span>{percentage(item.share)}</span></div>;}}/></PieChart></ResponsiveContainer><div className="donut-center"><span>{!complete?'Частина даних':usd?'Виручка за джерелами':percent?'Розподіл':'Загальна сума'}</span>{!percent&&complete&&<strong>{amount(total)}</strong>}{usd&&<small>USD</small>}</div></>:
 <div className="donut-empty"><span>{hasNegative?'Кільцева діаграма не підтримує від’ємні значення.':'Немає ненульових значень для розподілу.'}</span></div>}
 </div><div className="donut-legend" aria-label="Джерела та їхній внесок"><div className="donut-legend-heading"><span>Джерело</span><span>{usd?'Виручка · частка':'Значення · частка'}</span></div><ul>{items.map((item,index)=><li key={index}><span className="donut-marker" style={{background:item.color}} aria-hidden="true"/><span className="donut-category">{item.name}</span><div className="donut-numbers"><strong>{valueText(item.value)}</strong>{!percent&&<span>{percentage(item.share)}</span>}</div></li>)}</ul></div></div></div>;
}
export function AnalyticsChart({points,kind,label,percent=false,complete=true}:Props){
 const [preference,setPreference]=useState<'full'|'detail'>(kind==='line'?'detail':'full');
 // Never switch a chart type automatically. Detail is an explicit user choice.
 if(kind==='pie')return <DonutChart points={points} label={label} percent={percent} complete={complete}/>;
 const values=points.map(p=>p.value);
 const line=kind==='line';
 const comparable=line||kind==='bar'&&closeValues(values);
 const detail=comparable&&preference==='detail';
 const horizontal=kind==='funnel'||kind==='bar'&&(points.length>5||points.some(point=>point.name.length>16));
 const domain=detail?focusedDomain(values,percent):zeroDomain(values,percent);
 const base=detail&&!line?detailBarBase(domain,values):0;
 // Ranged bars start at the displayed baseline, with endpoints equal to original SQL values.
 const barPoints=points.map(point=>({...point,interval:barInterval(point.value,base)}));
 const axisTicks=roundedTicks(domain);
 const ticks=(value:number)=>axisNumber(value,domain)+(percent?'%':'');
 const labels=(value:unknown)=>exactNumber(value)+(percent&&typeof value==='number'?'%':'');
 const numeric=finiteValues(values);
 const spread=percent&&numeric.length>1?Number((Math.max(...numeric)-Math.min(...numeric)).toPrecision(12)):null;
 const categoryWidth=Math.min(258,Math.max(145,...points.map(point=>Array.from(point.name).length*8+24)));
 const height=horizontal?Math.max(330,points.length*54+85):360;
 const chartWidth=horizontal?categoryWidth+420:Math.max(560,points.length*(line?96:110)+160);
 const plotMargin={top:44,right:horizontal?145:45,left:horizontal?12:20,bottom:32};
 if(!numeric.length)return <p>Немає числових значень для діаграми.</p>;
 return <div className="analytics-chart">
 <div className="chart-toolbar"><span className="chart-unit">{label}</span>{comparable&&<div className="chart-switch" role="group" aria-label="Вигляд діаграми"><button type="button" aria-pressed={!detail} onClick={()=>setPreference('full')}>Повна шкала</button><button type="button" aria-pressed={detail} onClick={()=>setPreference('detail')}>Деталізація</button></div>}</div>
 {detail?<p className="chart-scale-note chart-scale-warning">
  <strong>{line?'Детальна шкала.':'Збільшений масштаб — стовпчики не від нуля.'}</strong> Шкала: {ticks(domain[0])} — {ticks(domain[1])}.
  {!line&&<> Базова лінія: {ticks(base)}. {spread!==null?`Різниця значень: ${exactNumber(spread)} в.п. `:''}Довжини стовпчиків показують відхилення від базової лінії.</>}
 </p>:<p className="chart-scale-note">Шкала від нуля. {kind==='pareto'?'Права вісь: накопичувальна частка, 0–100%.':''}</p>}
 <div className="chart-scroll" tabIndex={0} aria-label="Діаграма з горизонтальним прокручуванням"><div className="chart-canvas" style={{height,minWidth:chartWidth}}>
 <ResponsiveContainer width="100%" height="100%">
 {line?<LineChart data={points} margin={{top:38,right:45,left:28,bottom:32}}><CartesianGrid vertical={false} stroke="#e2e8f2" strokeDasharray="3 4"/><XAxis dataKey="name" tick={{fontSize:13}} minTickGap={18}/><YAxis domain={domain} allowDataOverflow ticks={axisTicks} tickFormatter={ticks} width={105} tick={{fontSize:14}}/><Tooltip formatter={v=>[labels(v),label]}/><Line isAnimationActive={false} type="linear" dataKey="value" name={label} stroke="#3568ed" strokeWidth={2.5} dot={{r:4}} connectNulls={false}><LabelList dataKey="value" position="top" offset={12} formatter={labels} fill="#243a60" fontSize={14}/></Line></LineChart>:
 kind==='pareto'?<ComposedChart data={points} margin={{top:40,right:30,left:25,bottom:28}}><CartesianGrid vertical={false} stroke="#e2e8f2"/><XAxis dataKey="name" tick={{fontSize:14}} interval={0}/><YAxis yAxisId="value" domain={domain} allowDataOverflow ticks={axisTicks} tickFormatter={ticks} width={105} tick={{fontSize:14}}/><YAxis yAxisId="share" orientation="right" domain={[0,100]} unit="%" tick={{fontSize:14}}/><Tooltip formatter={(v,name)=>[exactNumber(v)+(name==='Накопичувальна частка'?'%':''),name]}/><Legend wrapperStyle={{fontSize:14}}/><Bar isAnimationActive={false} yAxisId="value" dataKey="value" name={label} fill="#3568ed" maxBarSize={64}><LabelList dataKey="value" position="top" formatter={exactNumber} fill="#243a60" fontSize={14}/></Bar><Line isAnimationActive={false} yAxisId="share" dataKey="share" name="Накопичувальна частка" stroke="#bc7419" strokeWidth={2.5} dot={{r:3}} connectNulls={false}/></ComposedChart>:
 <BarChart data={barPoints} layout={horizontal?'vertical':'horizontal'} margin={plotMargin}><CartesianGrid vertical={horizontal} horizontal={!horizontal} stroke="#e2e8f2"/>{horizontal?<><XAxis type="number" domain={domain} allowDataOverflow ticks={axisTicks} tickFormatter={ticks} tick={{fontSize:14}}/><YAxis type="category" dataKey="name" width={categoryWidth} tick={<CategoryTick/>} interval={0} tickLine={false}/></>:<><XAxis dataKey="name" tick={{fontSize:14}} interval={0}/><YAxis domain={domain} allowDataOverflow ticks={axisTicks} tickFormatter={ticks} width={105} tick={{fontSize:14}}/></>}<Tooltip content={({active,payload,label:category})=>{if(!active||!payload?.length)return null;const point=payload[0].payload as ChartPoint;return <div className="donut-tooltip"><strong>{String(category??point.name)}</strong><span>{label}: {labels(point.value)}</span></div>;}}/><ReferenceLine {...(horizontal?{x:base}:{y:base})} stroke={detail?'#ac701f':'#7d8ba1'} strokeDasharray={detail?'5 4':undefined}/><Bar isAnimationActive={false} dataKey="interval" name={label} fill="#3568ed" maxBarSize={64} radius={horizontal?[0,4,4,0]:[4,4,0,0]}><LabelList dataKey="value" position={horizontal?'right':'top'} offset={12} formatter={labels} fill="#243a60" fontSize={14}/></Bar></BarChart>}
 </ResponsiveContainer></div></div>
 {points.some(point=>point.value===0)&&<p className="chart-scale-note">Нульові значення: {points.filter(point=>point.value===0).map(point=>`${point.name} — ${labels(0)}`).join('; ')}.</p>}
 </div>;
}
