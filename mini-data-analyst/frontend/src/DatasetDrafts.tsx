import {useEffect,useState} from 'react';
import {datasetApi,editApi,type StoredDataset} from './api';
import {DatasetEditor} from './DatasetEditor';

const dateFormat=new Intl.DateTimeFormat('uk-UA',{dateStyle:'medium',timeStyle:'short'});

function datasetStatus(row:StoredDataset){
 if(row.status==='ready')return row.file_count===14?'Імпортовано':'Частково імпортовано';
 return row.validation_status==='invalid'?'Помилка перевірки':row.validation_status==='valid'?'Готово до імпорту':'Чернетка';
}

interface Props {
 rows:StoredDataset[];loading:boolean;loadError:string;notice:string;
 onRefresh:()=>void;onNew:()=>void;onResume:(row:StoredDataset)=>void;
 onOpen:(row:StoredDataset)=>void;onSaved:(row:StoredDataset)=>void;onRemoved:(row:StoredDataset)=>void;
}

export function DatasetDrafts({rows,loading,loadError,notice,onRefresh,onNew,onResume,onOpen,onSaved,onRemoved}:Props){
 const [selected,setSelected]=useState<StoredDataset|null>(null);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState('');
 async function remove(row:StoredDataset){
  if(busy||!confirm(`Видалити набір «${row.name}»?`))return;
  setBusy(true);setError('');
  try{await datasetApi.remove(row.id);onRemoved(row)}
  catch(err){setError(err instanceof Error?err.message:'Не вдалося видалити набір.')}
  finally{setBusy(false)}
 }
 if(selected?.status==='draft')return <DraftRename key={selected.id} row={selected}
  onBack={()=>setSelected(null)} onSaved={row=>{setSelected(null);onSaved(row)}}/>;
 if(selected)return <DatasetEditor key={selected.id} id={selected.id} onBack={()=>setSelected(null)}
  onSaved={row=>{setSelected(null);onSaved(row)}}/>;
 return <section className="panel csv-panel">
  <div className="page-heading"><div><h1>Мої набори</h1><p>Відкривай аналітику та керуй збереженими наборами.</p></div>
   <button className="primary" onClick={onNew}>Створити новий набір</button></div>
  {notice&&<p role="status" className="csv-message success">{notice}</p>}
  {(error||loadError)&&<p role="alert" className="csv-message error">{error||loadError}</p>}
  {loadError&&<button className="secondary" onClick={onRefresh}>Оновити список</button>}
  {loading&&<p role="status">Завантажуємо набори…</p>}
  {!loading&&!loadError&&!rows.length&&<div className="empty"><h2>Тут з’являться твої набори</h2><p>Завантаж CSV, щоб створити перший набір.</p></div>}
  <div className="dataset-list">{rows.map(row=><article key={row.id} className="dataset-card">
   <h2>{row.name}</h2><p>{datasetStatus(row)}</p>
   <dl className="dataset-details">
    <div><dt>Створено</dt><dd>{row.created_at?dateFormat.format(new Date(row.created_at)):'—'}</dd></div>
    <div><dt>Оновлено</dt><dd>{row.updated_at?dateFormat.format(new Date(row.updated_at)):'—'}</dd></div>
    <div><dt>Таблиці</dt><dd>{row.file_count} / 14</dd></div><div><dt>Записи</dt><dd>{row.row_count?.toLocaleString('uk-UA')??'—'}</dd></div>
   </dl>
   <div className="actions">{row.status==='ready'?<>
    <button className="primary" disabled={busy} onClick={()=>onOpen(row)}>Відкрити аналітику</button>
    <button className="secondary" disabled={busy} onClick={()=>setSelected(row)}>Редагувати набір</button>
   </>:<>
    <button className="secondary" disabled={busy} onClick={()=>onResume(row)}>Продовжити імпорт</button>
    <button className="secondary" disabled={busy} onClick={()=>setSelected(row)}>Перейменувати</button>
   </>}
    <button className="secondary" disabled={busy} onClick={()=>void remove(row)}>Видалити набір</button>
   </div>
  </article>)}</div>
 </section>;
}

function DraftRename({row,onBack,onSaved}:{row:StoredDataset;onBack:()=>void;onSaved:Props['onSaved']}){
 const [name,setName]=useState(row.name);
 const [revision,setRevision]=useState<number|null>(null);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState('');
 useEffect(()=>{
  let active=true;
  editApi.state(row.id).then(current=>{
   if(active){setName(current.name);setRevision(current.revision)}
  }).catch(error=>{if(active)setError(error.message)});
  return ()=>{active=false};
 },[row.id]);
 async function rename(event:React.FormEvent){
  event.preventDefault();
  if(busy||revision===null||!name.trim())return;
  setBusy(true);setError('');
  try{
   const result=await editApi.save(`/${row.id}/edit/${crypto.randomUUID()}`,{name:name.trim(),replace:[],remove:[]},revision);
   if('validation' in result)throw new Error('Не вдалося перейменувати чернетку.');
   onSaved(result);
  }catch(error){setError(error instanceof Error?error.message:'Не вдалося перейменувати чернетку.')}
  finally{setBusy(false)}
 }
 return <section className="panel csv-panel"><h1>Перейменувати чернетку</h1>
  {error&&<p role="alert" className="csv-message error">{error}</p>}
  <form onSubmit={rename}>
   <label className="field">Назва набору<input value={name} maxLength={100} required disabled={busy||revision===null} onChange={event=>setName(event.target.value)}/></label>
   <div className="actions"><button className="primary" disabled={busy||revision===null||!name.trim()}>Зберегти назву</button>
    <button className="secondary" type="button" disabled={busy} onClick={onBack}>Скасувати</button></div>
  </form>
 </section>;
}
