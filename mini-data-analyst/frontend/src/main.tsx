import React,{useState} from 'react';
import {createRoot} from 'react-dom/client';
import {AnalyticsChart} from './AnalyticsChart';
import {BarChart3,LayoutDashboard,Upload,Database,ChevronRight,ArrowUpRight,ShoppingCart,Users,Wallet,Receipt,Filter,Globe,Grid2X2,Tag,ChartNoAxesCombined,Layers,Menu,X,Plus,Trash2,FileText,CheckCircle2,Info,ArrowLeft,Download} from 'lucide-react';
import {modules,revenue,traffic,colors,demo,money,number} from './data';
import './styles.css';
import {liveEnabled,datasetApi,type StoredDataset} from './api';
import {CSVUpload} from './CSVUpload';
import {DatasetDrafts} from './DatasetDrafts';
import {LiveAnalytics} from './LiveAnalytics';
import {downloadReport} from './exportReport';
const icons:Record<string,typeof Filter>={filter:Filter,cart:ShoppingCart,traffic:Globe,users:Users,cohort:Grid2X2,discount:Tag,price:ChartNoAxesCombined,abc:Layers};
const mockStats=[{label:'Загальна виручка',value:money(465500),icon:Wallet},{label:'Кількість замовлень',value:number(3240),icon:ShoppingCart},{label:'Кількість клієнтів',value:number(2186),icon:Users},{label:'Середній чек',value:money(143.67),icon:Receipt}];
function App(){
 const [route,setRoute]=useState(location.hash.slice(1)||'/');
 const [remote,setRemote]=useState<StoredDataset[]>([]);
 const [active,setActive]=useState('demo');const [menu,setMenu]=useState(false);
 React.useEffect(()=>{const f=()=>setRoute(location.hash.slice(1)||'/');addEventListener('hashchange',f);return()=>removeEventListener('hashchange',f)},[]);
 function go(path:string){location.hash=path;setRoute(path);setMenu(false);window.scrollTo(0,0)}
 const [draft,setDraft]=useState<StoredDataset|null>(null);
 const [loading,setLoading]=useState(liveEnabled);
 const [loadError,setLoadError]=useState('');
 const [notice,setNotice]=useState('');
 const generation=React.useRef(0);
 const reloadRemote=React.useCallback(async()=>{
  const request=++generation.current;
  setLoading(true);setLoadError('');
  try{
   const list=await datasetApi.list();
   if(request!==generation.current)return;
   setRemote(list);
   setActive(previous=>list.some(row=>row.id===previous&&row.status==='ready')?previous:'demo');
  }catch(error){
   if(request===generation.current)setLoadError(error instanceof Error?error.message:'Не вдалося завантажити набори.');
  }finally{if(request===generation.current)setLoading(false)}
 },[]);
 React.useEffect(()=>{if(liveEnabled)void reloadRemote()},[route==='/datasets',reloadRemote]);
 const selectable=[demo,...remote.filter(row=>!row.is_demo&&row.status==='ready')];
 function startUpload(row:StoredDataset|null=null){setDraft(row);setNotice('');go('/upload')}
 function saveRow(row:StoredDataset){
  generation.current++;setLoading(false);
  setRemote(old=>old.some(item=>item.id===row.id)?old.map(item=>item.id===row.id?row:item):[row,...old]);
 }
 function openAnalytics(row:StoredDataset){setActive(row.id);go('/')}
 const dataset=selectable.find(d=>d.id===active)||demo;
 const isDemo=dataset.id==='demo';const current=modules.find(m=>route===`/analytics/${m.id}`);
 const [exportError,setExportError]=useState('');
 function exportCurrent(){
  setExportError('');
  try{const content=document.querySelector('main');if(!content)throw new Error('Немає даних для експорту');
   downloadReport({content,title:current?.name||'Аналітичний дашборд',datasetName:dataset.name,isMock:true,
    tables:route==='/'?[{title:'Динаміка виручки · макет',headers:['Місяць','Виручка, USD'],rows:revenue.map(r=>[r.name,r.value])},{title:'Джерела трафіку · макет',headers:['Джерело','Частка виручки, %'],rows:traffic.map(t=>[t.name,t.value])}]:[]});
  }catch{setExportError('Не вдалося сформувати звіт. Спробуй ще раз після завантаження графіків.')}
 }
 const chart=<AnalyticsChart points={revenue} kind="line" label="Виручка, USD"/>;
 return <div className="app"><aside className={menu?'sidebar open':'sidebar'}><a className="brand" href="#/" onClick={()=>go('/')}><span className="brand-icon"><BarChart3 size={23}/></span><span>Міні дата-аналітик<small>E-COMMERCE ANALYTICS</small></span></a><button className="mobile-close" onClick={()=>setMenu(false)} aria-label="Закрити меню"><X/></button><div className="nav-label">РОБОЧИЙ ПРОСТІР</div><nav>{[{path:'/',label:'Дашборд',Icon:LayoutDashboard},{path:'/analytics',label:'Аналітика',Icon:ChartNoAxesCombined},{path:'/upload',label:'Завантажити CSV',Icon:Upload},{path:'/datasets',label:'Мої набори',Icon:Database}].map(({path,label,Icon})=><button key={path} className={(path==='/'?route==='/':route.startsWith(path))?'nav-item active':'nav-item'} onClick={()=>path==='/upload'?startUpload():go(path)}><Icon size={19}/>{label}{path==='/analytics'&&<span className="count">8</span>}</button>)}</nav></aside>{menu&&<div className="overlay" onClick={()=>setMenu(false)}/>}
 <div className="workspace"><header><div className="breadcrumb"><button className="menu-button" aria-label="Відкрити меню" onClick={()=>setMenu(true)}><Menu/></button><span>Робочий простір</span><ChevronRight size={15}/><b>{current?current.name:route==='/upload'?'Завантаження':route==='/datasets'?'Набори даних':route==='/analytics'?'Аналітика':'Дашборд'}</b></div>{(route==='/'||route.startsWith('/analytics'))&&<label className="dataset-select"><Database size={16}/><select aria-label="Активний датасет" value={dataset.id} onChange={e=>setActive(e.target.value)}>{selectable.map(d=><option key={d.id} value={d.id}>{d.name}</option>)}</select></label>}</header>
 <main>{!liveEnabled&&isDemo&&(route==='/'||current)&&<div className="report-actions"><span>Збережи поточний розділ із графіками та таблицями</span><button className="secondary" onClick={exportCurrent}><Download size={16}/>Експортувати HTML</button></div>}{exportError&&<div className="errors" role="alert">{exportError}</div>}{!liveEnabled&&<div className="prototype"><Info size={16}/><span>Макетні дані для перегляду інтерфейсу. Це не результати аналізу датасету.</span></div>}
 {route==='/'&&<><div className="page-heading"><div><div className="eyebrow">ОГЛЯД ПОКАЗНИКІВ {(!isDemo||!liveEnabled)&&<span className="pill">{isDemo?'Демо · макет':'Власний набір'}</span>}</div><h1>Аналітичний дашборд</h1><p>Усі ключові показники твого бізнесу — в одному місці.</p></div><button className="primary" onClick={()=>startUpload()}><Upload size={17}/>Завантажити свої дані</button></div>{liveEnabled?<LiveAnalytics key={dataset.id} kind="dashboard" datasetId={dataset.id} datasetName={dataset.name}/>:isDemo?<><div className="stats">{mockStats.map(({label,value,icon:Icon})=><section className="stat" key={label}><div className="stat-top">{label}<span><Icon size={18}/></span></div><strong>{value}</strong><small>Макетне значення</small></section>)}</div><div className="charts"><section className="panel"><div className="panel-heading"><div><h2>Динаміка виручки</h2><p>Приклад відображення помісячних результатів</p></div><span className="pill neutral">Макет</span></div>{chart}</section><section className="panel"><div className="panel-heading"><div><h2>Джерела трафіку</h2><p>Частка у виручці · макет</p></div></div><AnalyticsChart points={traffic.map(point=>({name:point.name,value:465500*point.value/100,share:point.value}))} kind="pie" label="Виручка, USD"/></section></div></>:<Empty title="Датасет очікує імпорту" text="Збережено перелік файлів. Показники з’являться після підключення API, перевірки та імпорту CSV у PostgreSQL."/>}<ModuleCards go={go} isDemo={isDemo}/></>}
 {route==='/analytics'&&<><Heading title="Аналітика" text="Вісім модулів для дослідження продажів, поведінки та клієнтів."/><ModuleCards go={go} isDemo={isDemo}/></>}
 {current&&<><button className="text-button back" onClick={()=>go('/analytics')}><ArrowLeft size={16}/>Усі модулі</button><Heading title={current.name} text={current.description}/><div className="source-line"><FileText size={15}/>Джерело розрахунків: analytics/{current.file}<span className="pill">{liveEnabled?'SQL-аналітика':isDemo?'Макет візуалізації':'Очікує імпорту'}</span></div>{liveEnabled?<LiveAnalytics key={dataset.id+current.id} kind="module" datasetId={dataset.id} datasetName={dataset.name} moduleId={current.id} title={current.name}/>:isDemo?<ModuleView id={current.id}/>:<Empty title="Розрахунки ще не виконано" text="Доступність конкретних показників визначить backend за таблицями й колонками цього датасету."/>}</>}
 {route==='/upload'&&(liveEnabled?
  <CSVUpload key={draft?.id??'new'} draft={draft} onBack={()=>{setDraft(null);go('/datasets')}} onOpen={openAnalytics} onImported={saveRow}/>:
  <Empty title="Завантажити CSV" text="Для імпорту потрібне підключення до API."/>)}
 {route==='/datasets'&&(liveEnabled?
  <DatasetDrafts rows={remote.filter(row=>!row.is_demo)} loading={loading} loadError={loadError} notice={notice}
   onRefresh={()=>void reloadRemote()} onNew={()=>startUpload()} onResume={startUpload} onOpen={openAnalytics}
   onSaved={row=>{saveRow(row);setNotice(`Зміни набору «${row.name}» збережено.`)}}
   onRemoved={row=>{generation.current++;setLoading(false);setRemote(old=>old.filter(item=>item.id!==row.id));
    setActive(old=>old===row.id?'demo':old);setNotice(`Набір «${row.name}» видалено.`)}}/>:
  <Empty title="Мої набори" text="Для перегляду наборів потрібне підключення до API."/>)}
 {!['/','/analytics','/upload','/datasets'].includes(route)&&!current&&<Empty title="Сторінку не знайдено" text="Обери потрібний розділ у меню."/>}
 <footer><span>Міні дата-аналітик</span><span>Дані → розрахунки → зрозумілі рішення</span></footer></main></div></div>
}
function Heading({title,text}:{title:string;text:string}){return <div className="heading"><h1>{title}</h1><p>{text}</p></div>}
function Empty({title,text}:{title:string;text:string}){return <section className="panel empty"><Database size={36}/><h2>{title}</h2><p>{text}</p></section>}
function ModuleCards({go,isDemo}:{go:(p:string)=>void;isDemo:boolean}){return <section className="modules"><div className="section-heading"><div><h2>Аналітичні модулі</h2><p>Знайди відповіді на важливі запитання про свій магазин</p></div><span>8 модулів</span></div><div className="module-grid">{modules.map((m,i)=>{const Icon=icons[m.icon];return <button key={m.id} className="module-card" onClick={()=>go(`/analytics/${m.id}`)}><div className="module-card-top"><span className={`module-icon tone-${i%4}`}><Icon size={20}/></span><ArrowUpRight size={18}/></div><h3>{m.name}</h3><p>{m.description}</p><div className="module-bottom"><span>{liveEnabled?'Відкрити SQL-аналітику':isDemo?'Макет візуалізації':'Очікує перевірки'}</span><ChevronRight size={15}/></div></button>})}</div></section>}
function ModuleView({id}:{id:string}){
 let data:{name:string;value:number;share?:number}[];let title:string;let unit:string;
 switch(id){case 'conversion-funnel':data=[{name:'Сесії',value:10000},{name:'Кошик',value:4700},{name:'Оформлення',value:3700},{name:'Покупка',value:3240}];title='Етапи воронки';unit='Сесій';break;
 case 'abandoned-carts':data=[{name:'До оформлення',value:1000},{name:'Під час оформлення',value:460}];title='Етапи покидання кошика';unit='Сесій';break;
 case 'traffic-sources':data=traffic;title='Частка джерел у виручці';unit='%';break;
 case 'rfm-analysis':data=[{name:'Champions',value:136},{name:'Loyal Customers',value:298},{name:'New Customers',value:604},{name:'At Risk',value:244},{name:'Others',value:904}];title='Сегменти клієнтів';unit='Клієнтів';break;
 case 'discount-analysis':data=[{name:'Без знижки',value:120000},{name:'0–10%',value:143000},{name:'10–20%',value:110000},{name:'20–30%',value:92500}];title='Виручка за групами знижок';unit='USD';break;
 case 'price-margin':data=[{name:'Budget',value:42000},{name:'Economy',value:84000},{name:'Mid-range',value:160000},{name:'Premium',value:110000},{name:'Luxury',value:69500}];title='Виручка за ціновими сегментами';unit='USD';break;
 default:data=[{name:'Товар 01',value:40000,share:40},{name:'Товар 02',value:25000,share:65},{name:'Товар 03',value:18000,share:83},{name:'Товар 04',value:10000,share:93},{name:'Товар 05',value:7000,share:100}];title='Діаграма Парето';unit='USD';
 }
 if(id==='cohort-analysis')return <><section className="panel"><div className="panel-heading"><div><h2>Утримання клієнтів за когортами</h2><p>Макет теплової карти · місяці від першої покупки</p></div></div><div className="table-scroll"><table className="heatmap"><thead><tr><th>Когорта</th>{Array.from({length:7},(_,i)=><th key={i}>M{i}</th>)}</tr></thead><tbody>{['Січень','Лютий','Березень','Квітень','Травень','Червень'].map((m,i)=><tr key={m}><th>{m}</th>{Array.from({length:7},(_,j)=>{const future=j>6-i;const v=j===0?100:Math.max(8,45-j*5+i*2);return <td key={j} style={{background:future?'#f6f8fc':`rgba(53,104,237,${v/100})`,color:v>55?'white':'#214996'}}>{future?'—':`${v}%`}</td>})}</tr>)}</tbody></table></div></section><div className="notice"><Info size={18}/><span>Це лише приклад вигляду матриці. Автоматичний висновок з’явиться після виконання SQL на обраному датасеті.</span></div></>;
 return <><section className="panel"><div className="panel-heading"><div><h2>{title}</h2><p>Макет візуалізації · {unit}</p></div><span className="pill neutral">Приклад</span></div><AnalyticsChart points={data} kind={id==='abc-analysis'?'pareto':id==='conversion-funnel'?'funnel':'bar'} label={unit} percent={unit==='%'} /></section><section className="panel result-table"><h2>Таблиця результатів <span className="pill neutral">Макет</span></h2><div className="table-scroll"><table><thead><tr><th>Категорія</th><th>{unit}</th>{id==='abc-analysis'&&<th>Накопичувальна частка</th>}</tr></thead><tbody>{data.map(d=><tr key={d.name}><td>{d.name}</td><td>{number(d.value)}</td>{id==='abc-analysis'&&<td>{d.share}%</td>}</tr>)}</tbody></table></div></section><div className="notice"><Info size={18}/><span>Автоматичний висновок буде сформовано за результатами SQL. Макетні значення не використовуються для аналітичних висновків.</span></div></>
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App/></React.StrictMode>);





