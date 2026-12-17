import {useEffect,useRef,useState} from 'react';
import {Download,RefreshCw,Info} from 'lucide-react';
import {AnalyticsChart,type ChartPoint} from './AnalyticsChart';
import {api,type ResultBlock,type DashboardResponse,type AnalysisResponse,type Value} from './api';
import {downloadReport} from './exportReport';


function format(value:Value,percent=false):string{if(value===null)return '—';if(typeof value==='number')return new Intl.NumberFormat('uk-UA',{maximumFractionDigits:12}).format(value)+(percent?'%':'');if(typeof value==='boolean')return value?'Так':'Ні';return value}
const fieldLabels:Record<string,string>={total_sessions:'Сесії',add_to_cart:'Кошик',checkout:'Оформлення',purchases:'Покупки',sessions_with_cart:'Сесії з кошиком',abandoned_carts:'Покинуті',completed_purchases:'Завершені'};
function Block({block}:{block:ResultBlock}){
 if(block.status==='unavailable')return <section className="panel live-block"><h2>{block.title}</h2><div className="notice"><Info size={17}/><div>Показники недоступні.{block.missing.map((m,i)=><p key={i}>{m.reason}</p>)}</div></div><p className="sql-source">{block.source}</p></section>;
 const chart=block.chart;
 const points:ChartPoint[]=chart?.kind==='funnel'?(chart.fields||[]).map(key=>({name:fieldLabels[key]||key,value:typeof block.rows[0]?.[key]==='number'?block.rows[0][key] as number:null})):(chart?.kind==='pie'?block.rows:block.rows.slice(0,30)).map(row=>({...row,name:chart?.x?String(row[chart.x]??'Не вказано'):'',value:chart?.y&&typeof row[chart.y]==='number'?row[chart.y] as number:null,share:chart?.kind==='pie'&&typeof row.revenue_share_pct==='number'?row.revenue_share_pct:chart?.line&&typeof row[chart.line]==='number'?row[chart.line] as number:null}));
 const unit=chart?.y?block.columns.find(column=>column.key===chart.y)?.label:'Кількість';
 const percent=Boolean(chart?.y&&/(?:_pct|rate)$/.test(chart.y));
 const numeric=points.some(p=>typeof p.value==='number');
 return <section className="panel live-block"><div className="panel-heading"><div><h2>{block.title}</h2><p>SQL {block.id} · {block.rows.length}{block.truncated?'+':''} рядків</p></div><span className="pill">PostgreSQL</span></div>
 {block.rows.length===0?<p>Запит виконано, але записів за цими умовами немає.</p>:<>
 {chart?.kind==='heatmap'?<div className="table-scroll"><table className="heatmap"><caption>— місяць поза періодом спостереження · 0% — покупок не було</caption><thead><tr><th>Когорта</th>{Array.from({length:13},(_,i)=><th key={i}>M{i}</th>)}</tr></thead><tbody>{block.rows.map((row,i)=><tr key={i}><th>{String(row.cohort_month)}</th>{Array.from({length:13},(_,j)=>{const v=row[`m${j}`];return <td key={j} title={v===null?'Місяць поза періодом спостереження':undefined} style={{background:typeof v==='number'?`rgba(53,104,237,${Math.max(.06,Math.min(1,v/100))})`:'#f4f6fb',color:typeof v==='number'&&v>55?'white':'#214996'}}>{format(v,true)}</td>})}</tr>)}</tbody></table></div>:chart&&numeric?<>
 {block.rows.length>30&&chart.kind!=='funnel'&&chart.kind!=='pie'&&<p>На графіку — перші 30 рядків у порядку SQL. Таблиця нижче містить усі отримані рядки.</p>}
 <AnalyticsChart complete={!block.truncated} points={points} kind={chart.kind as 'bar'|'line'|'pie'|'funnel'|'pareto'} label={unit||'Значення'} percent={percent}/></>:null}
 <div className="table-scroll"><table><thead><tr>{block.columns.map(c=><th key={c.key}>{c.label}</th>)}</tr></thead><tbody>{block.rows.map((row,i)=><tr key={i}>{block.columns.map(c=><td key={c.key}>{format(row[c.key],/(?:_pct|rate)$/.test(c.key)||(chart?.kind==='heatmap'&&/^m\d+$/.test(c.key)))}</td>)}</tr>)}</tbody></table></div>
 {block.truncated&&<div className="notice">Таблиця та експорт обмежені {block.row_limit} рядками. Підсумкові SQL-агрегати розраховано до обмеження виводу.</div>}</>}
 <p className="sql-source">{block.source}</p></section>
}

type Resource=({kind:'dashboard';datasetId:string}|{kind:'module';datasetId:string;moduleId:string;title:string})&{datasetName?:string};
export function LiveAnalytics(props:Resource){
 const [data,setData]=useState<DashboardResponse|AnalysisResponse|null>(null);const [error,setError]=useState('');const [loading,setLoading]=useState(true);const [revision,setRevision]=useState(0);const [exportError,setExportError]=useState('');const root=useRef<HTMLDivElement>(null);
 const moduleId=props.kind==='module'?props.moduleId:'';
 useEffect(()=>{const controller=new AbortController();setLoading(true);setError('');setData(null);const req=props.kind==='dashboard'?api.dashboard(props.datasetId,controller.signal):api.analysis(props.datasetId,moduleId,controller.signal);
 req.then(value=>{if(controller.signal.aborted)return;setData(value)}).catch(e=>{if(!controller.signal.aborted)setError(e instanceof Error?e.message:'Backend недоступний')}).finally(()=>{if(!controller.signal.aborted)setLoading(false)});return()=>controller.abort();},[props.kind,props.datasetId,moduleId,revision]);
 function exportLive(){try{setExportError('');if(!root.current||!data)return;downloadReport({content:root.current,title:props.kind==='dashboard'?'Аналітичний дашборд':props.title,datasetName:props.datasetName||'Набір даних',isMock:false,generatedAt:new Date(data.generated_at)})}catch{setExportError('Не вдалося зберегти HTML. Повтори спробу.')}}
 if(loading)return <section className="panel empty" role="status"><RefreshCw size={25}/><h2>Виконуємо SQL-запити…</h2><p>Перше підключення до Neon може тривати довше.</p></section>;
 if(error)return <section className="panel empty" role="alert"><h2>Не вдалося отримати аналітику</h2><p>{error}</p><p>Макетні дані не підставляються. Перевір запуск backend та адресу API.</p><button className="secondary" onClick={()=>setRevision(x=>x+1)}>Повторити запит</button></section>;
 if(!data)return null;
 const dash='revenue_trend' in data?data:null;
 return <div ref={root}><div className="report-actions"><span>Дані PostgreSQL · {new Date(data.generated_at).toLocaleString('uk-UA')}</span><div className="actions" style={{marginTop:0}}><button className="secondary" onClick={()=>setRevision(x=>x+1)}><RefreshCw size={15}/>Оновити</button><button className="secondary" onClick={exportLive}><Download size={16}/>Експортувати HTML</button></div></div>{exportError&&<p role="alert">{exportError}</p>}
 {dash?<><div className="stats">{dash.metrics.map(metric=><section className="stat" key={metric.id}><div className="stat-top">{metric.label}</div><strong>{format(metric.value)}{metric.unit==='USD'&&metric.value!==null?' USD':''}</strong><small>{metric.status==='unavailable'?metric.missing.map(m=>m.reason).join('; '):'SQL · фактичні дані'}</small></section>)}</div><div className="notice"><Info size={17}/><div>{dash.notes.map(note=><p key={note}>{note}</p>)}</div></div><Block block={dash.revenue_trend}/><Block block={dash.traffic_sources}/></>:
 'blocks' in data&&<><div className="notice"><Info size={17}/><span>{data.insight}{data.status==='partial'?' Частина показників недоступна — пояснення наведені біля блоків.':''}</span></div>{data.blocks.map(block=><Block key={block.id} block={block}/>)}</>}
 </div>
}


