import {useEffect,useRef,useState} from 'react';
import {csvApi,datasetApi,type StoredDataset,type CSVState,type ValidationReport} from './api';
import {addChoices,choiceError,CSVDropzone,CSVValidation,FileChoices,type FileChoice} from './CSVControls';
export function CSVUpload({draft,onBack,onOpen,onImported}:{draft:StoredDataset|null;onBack:()=>void;onOpen:(row:StoredDataset)=>void;onImported:(row:StoredDataset)=>void}){
 const requestId=useRef<string|null>(null);
 const [current,setCurrent]=useState(draft);
 const [name,setName]=useState(draft?.name??'');
 const [completed,setCompleted]=useState<StoredDataset|null>(null);
 const id=current?.id;
 const [state,setState]=useState<CSVState>({revision:0,files:[],validation:null});
 const [tables,setTables]=useState<string[]>([]);const [choices,setChoices]=useState<FileChoice[]>([]);
 const [busy,setBusy]=useState(false);const [loading,setLoading]=useState(true);const [error,setError]=useState('');const [progress,setProgress]=useState('');
 const [report,setReport]=useState<ValidationReport|null>(null);
 useEffect(()=>{
  let active=true;
  Promise.all([draft?csvApi.files(draft.id):null,csvApi.format()]).then(([saved,format])=>{
   if(!active)return;
   if(saved){setState(saved);setReport(saved.validation)}
   setTables(format.tables.map(table=>table.name));setLoading(false);
  }).catch(error=>{if(active){setError(error.message);setLoading(false)}});
  return ()=>{active=false};
 },[draft]);
 async function reload(datasetId:string){const s=await csvApi.files(datasetId);setState(s);setReport(s.validation);return s;}
 async function send(){
  if(busy||!name.trim()||!choices.length)return;
  const problem=choiceError(choices);
  if(problem){setError(problem);return;}
  const replacements=choices.filter(c=>state.files.some(f=>f.table===c.table));
  if(replacements.length&&!confirm(`Замінити файли таблиць: ${replacements.map(c=>c.table).join(', ')}? Попередню перевірку буде скасовано.`))return;
  setBusy(true);setError('');
  let sent=0;
  let datasetId=id;
  try{
   if(!datasetId){
    requestId.current??=crypto.randomUUID();
    const created=await datasetApi.create(name.trim(),requestId.current);
    datasetId=created.id;setCurrent(created);setName(created.name);
   }
   let revision=state.revision;
   for(const [i,c] of choices.entries()){
    setProgress(`Завантаження ${i+1} із ${choices.length}: ${c.file.name}`);
    const result=await csvApi.upload(datasetId,c.table,c.file,revision);revision=result.revision;sent++;
    setReport(null);
   }
   setChoices([]);await reload(datasetId);setProgress('Файли збережено. Запусти перевірку даних.');
  }catch(e){setChoices(prev=>prev.slice(sent));setError((e instanceof Error?e.message:'Помилка завантаження.')+` Успішно завантажено: ${sent}.`);try{if(datasetId)await reload(datasetId)}catch{/* keep original failure */}}
  finally{setBusy(false)}
 }
 async function validate(){if(!id)return;setBusy(true);setError('');setProgress('Перевірка структури, значень та зв’язків…');try{const result=await csvApi.validate(id,state.revision);const current=await reload(id);if(current.revision===result.revision){setReport(result);setProgress('Перевірку завершено.')}else{setError('Файли змінено після перевірки. Запусти її повторно.');}}catch(e){setError(e instanceof Error?e.message:'Помилка перевірки.');try{await reload(id)}catch{}}finally{setBusy(false)}}
 async function remove(table:string){if(!id||!confirm(`Видалити файл таблиці ${table}?`))return;setBusy(true);setError('');try{await csvApi.remove(id,table,state.revision);await reload(id);setProgress('Файл видалено. Потрібна повторна перевірка.')}catch(e){setError(e instanceof Error?e.message:'Помилка видалення.');try{await reload(id)}catch{}}finally{setBusy(false)}}
 async function importData(){
  if(busy||!current||!report?.valid||choices.length)return;
  setBusy(true);setError('');setProgress('Імпорт даних у PostgreSQL… Не закривай сторінку.');
  try{
   const result=await csvApi.import(current.id,state.revision);
   const ready={...current,status:'ready' as const,file_count:state.files.length,row_count:result.row_count,validation_status:'valid'};
   setCompleted(ready);onImported(ready);
  }
  catch(e){setError(e instanceof Error?e.message:'Імпорт не завершено. Повтори запит: записи не дублюються.');}
  finally{setBusy(false)}
 }
 if(completed)return <section className="panel csv-panel">
  <h1>Імпорт завершено</h1>
  <p role="status">Набір «{completed.name}» збережено. Імпортовано {completed.row_count} записів.</p>
  <div className="actions"><button className="primary" onClick={()=>onOpen(completed)}>Відкрити аналітику</button>
   <button className="secondary" onClick={onBack}>Мої набори</button></div>
 </section>;
 return <section className="panel csv-panel">
  <h1>{draft?'Продовжити імпорт':'Завантажити CSV'}</h1>
  <label className="field">Назва набору
   <input value={name} maxLength={100} required readOnly={Boolean(current)} disabled={busy} onChange={event=>setName(event.target.value)}/>
  </label>
  <p>Завантаж одну або кілька таблиць за шаблонами. Доступні розрахунки залежать від файлів і колонок набору. Порядок колонок довільний. Для таблиці без записів залиш тільки заголовок. margin_usd обчислюється автоматично і не завантажується.</p>
  <p>Формат: UTF-8, роздільник — кома, крапка з комою або табуляція. До 2 МіБ на файл, 10 МіБ і 50 000 записів на набір. Тимчасові файли зберігаються 24 години.</p>
  <details><summary>Шаблони CSV та тестовий набір</summary><p><a href="/csv-templates/templates.zip" download>Завантажити всі шаблони</a> · <a href="/csv-templates/example-valid.zip" download>Тестовий набір із прикладом даних</a></p><div style={{display:'flex',gap:12,flexWrap:'wrap'}}>{tables.map(t=><a key={t} href={`/csv-templates/${t}.csv`} download>{t}.csv</a>)}</div></details>
  {error&&<p role="alert" className="csv-message error">{error}</p>}
  {(loading||progress)&&<p role="status" className="csv-message">{loading?'Завантаження файлів набору…':progress}</p>}
  <CSVDropzone disabled={busy||loading} onFiles={files=>{setChoices(old=>addChoices(files,tables,old));setError('')}}/>
  <FileChoices choices={choices} tables={tables} disabled={busy||loading} onChange={setChoices}/>
  <div className="csv-actions">
   <button className="secondary" disabled={busy||loading||!choices.length||!name.trim()} onClick={send}>Завантажити файли</button>
   <button className="secondary" disabled={busy||loading||!state.files.length||choices.length>0} onClick={validate}>Перевірити дані</button>
   <button className="primary" disabled={busy||loading||!report?.valid||choices.length>0}
    onClick={importData}>Імпортувати набір</button>
  </div>
  <h2>Збережені файли: {state.files.length} / 14</h2>
  {state.files.map(f=><article key={f.table} style={{borderTop:'1px solid #e2e8f0',padding:'16px 0',minWidth:0}}><h3>{f.table} — {f.filename}</h3><p>{f.row_count} записів · {(f.size/1024).toFixed(1)} КіБ · зберігання до {new Date(f.expires_at).toLocaleString('uk-UA')}</p>{f.parse_error&&<p role="alert">{f.parse_error}</p>}<button className="secondary" disabled={busy} onClick={()=>remove(f.table)}>Видалити файл</button>{f.columns.length>0&&<details><summary>Перші 5 записів</summary><div style={{overflowX:'auto',maxWidth:'100%'}}><table><thead><tr>{f.columns.map(c=><th key={c}>{c}</th>)}</tr></thead><tbody>{f.preview.map((r,i)=><tr key={i}>{f.columns.map(c=><td key={c} style={{maxWidth:260,overflowWrap:'anywhere'}}>{r[c]||'—'}</td>)}</tr>)}</tbody></table></div>{!f.row_count&&<p>Лише заголовок — таблиця без записів.</p>}<p>Довгі значення в перегляді скорочено до 160 символів; перевірка використовує повні дані.</p></details>}</article>)}
  {report&&<CSVValidation report={report}/>}
 </section>;
}

