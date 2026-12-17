import {useEffect,useState} from 'react';
import {csvApi,editApi,type EditState,type StoredDataset,type ValidationReport} from './api';
import {addChoices,choiceError,CSVDropzone,CSVValidation,FileChoices,type FileChoice} from './CSVControls';

export function DatasetEditor({id,onBack,onSaved}:{id:string;onBack:()=>void;onSaved:(row:StoredDataset)=>void}){
 const [editId]=useState(()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),byte=>byte.toString(16).padStart(2,'0')).join(''));
 const path=`/${encodeURIComponent(id)}/edit/${editId}`;
 const [state,setState]=useState<EditState|null>(null);
 const [name,setName]=useState('');
 const [tables,setTables]=useState<string[]>([]);
 const [choices,setChoices]=useState<FileChoice[]>([]);
 const [removed,setRemoved]=useState<string[]>([]);
 const [report,setReport]=useState<ValidationReport|null>(null);
 const [busy,setBusy]=useState(false);
 const [progress,setProgress]=useState('');
 const [error,setError]=useState('');
 const [staged,setStaged]=useState(false);
 useEffect(()=>{
  let mounted=true;
  Promise.all([editApi.state(id),csvApi.format()]).then(([current,format])=>{
   if(!mounted)return;
   setState(current);setName(current.name);setTables(format.tables.map(table=>table.name));
  }).catch(err=>{if(mounted)setError(err.message)});
  return ()=>{mounted=false};
 },[id]);
 const filesChanged=Boolean(choices.length||removed.length);
 const dirty=Boolean(state&&(name.trim()!==state.name||filesChanged));
 const plan={name:name.trim(),replace:choices.map(choice=>choice.table),remove:removed};
 function changeChoices(next:FileChoice[]){
  setChoices(next);setReport(null);setProgress('');setError('');
  const replacing=new Set(next.map(choice=>choice.table));
  setRemoved(old=>old.filter(table=>!replacing.has(table)));
 }
 async function run(action:'validate'|'save'|'cancel'){
  if(busy)return;
  setBusy(true);setError('');
  try{
   if(action==='cancel'){
    if(staged)await editApi.cancel(path);
    onBack();return;
   }
   if(!state||!name.trim())return;
   if(action==='validate'){
    const problem=choiceError(choices);
    if(problem){setError(problem);return;}
    if(choices.length)setStaged(true);
    for(const [index,choice] of choices.entries()){
     setProgress(`Завантаження ${index+1} із ${choices.length}: ${choice.file.name}`);
     await editApi.upload(path,choice.table,choice.file,state.revision);
    }
    setProgress('Перевірка файлів та зв’язків…');
    setReport(await editApi.validate(path,plan,state.revision));
   }else{
    setProgress('Оновлення набору…');
    const result=await editApi.save(path,plan,state.revision);
    if('validation' in result)setReport(result.validation);
    else onSaved(result);
   }
  }catch(err){
   setError(err instanceof Error?err.message:'Не вдалося виконати дію.');
  }finally{setProgress('');setBusy(false)}
 }
 return <section className="panel csv-panel">
  <h1>Редагування набору</h1>
  <p>Під час перевірки попередня версія набору залишається доступною.</p>
  {error&&<p role="alert" className="csv-message error">{error}</p>}
  {progress&&<p role="status" className="csv-message">{progress}</p>}
  {!state&&!error&&<p role="status">Завантажуємо набір…</p>}
  {state&&<>
   <label className="field">Назва набору
    <input value={name} maxLength={100} disabled={busy} onChange={event=>setName(event.target.value)}/>
   </label>
   <CSVDropzone disabled={busy} onFiles={files=>changeChoices(addChoices(files,tables,choices))}/>
   <FileChoices choices={choices} tables={tables} disabled={busy} onChange={changeChoices}/>
   <h2>Збережені файли</h2>
   <ul className="csv-choices">{state.files.map(file=>{
    const marked=removed.includes(file.table_name);
    const replacing=plan.replace.includes(file.table_name);
    return <li key={file.table_name}>
     <div><strong>{file.table_name}.csv</strong><br/><small>{marked?'Позначено до видалення':replacing?'Буде замінено':`${file.row_count} записів · ${file.filename}`}</small></div>
     <button className="secondary" disabled={busy||replacing} onClick={()=>{
      setRemoved(old=>marked?old.filter(table=>table!==file.table_name):[...old,file.table_name]);
      setReport(null);setError('');
     }}>{marked?'Повернути файл':'Видалити файл'}</button>
    </li>;
   })}</ul>
  </>}
  <div className="csv-actions">
   <button className="secondary" disabled={busy} onClick={()=>void run('cancel')}>Скасувати редагування</button>
   <button className="secondary" disabled={busy||!filesChanged||!name.trim()} onClick={()=>void run('validate')}>Перевірити дані</button>
   <button className="primary" disabled={busy||!dirty||!name.trim()||(filesChanged&&!report?.valid)}
    onClick={()=>void run('save')}>Зберегти зміни</button>
  </div>
  {report&&<CSVValidation report={report}/>}
 </section>;
}
