import {useRef,useState} from 'react';
import {UploadCloud,X} from 'lucide-react';
import type {ValidationReport} from './api';

export type FileChoice={file:File;table:string};

export function addChoices(files:File[], tables:string[], previous:FileChoice[]):FileChoice[]{
 const merged=new Map(previous.map(choice=>[choice.file.name,choice]));
 for(const file of files){
  const stem=file.name.replace(/\.csv$/i,'').toLowerCase();
  merged.set(file.name,{file,table:tables.includes(stem)?stem:''});
 }
 return [...merged.values()];
}

export function choiceError(choices:FileChoice[]):string{
 if(choices.some(({file})=>!file.name.toLowerCase().endsWith('.csv')||file.size>2*1024*1024))return 'Обери CSV-файли розміром до 2 МіБ кожен.';
 if(choices.some(choice=>!choice.table))return 'Обери таблицю для кожного файлу.';
 if(new Set(choices.map(choice=>choice.table)).size!==choices.length)return 'Для кожної таблиці обери лише один CSV.';
 return '';
}

export function CSVDropzone({disabled,onFiles}:{disabled:boolean;onFiles:(files:File[])=>void}){
 const input=useRef<HTMLInputElement>(null);
 const depth=useRef(0);
 const [dragging,setDragging]=useState(false);
 return <div className={`csv-dropzone${dragging&&!disabled?' is-dragging':''}`} aria-disabled={disabled}
  onDragEnter={event=>{event.preventDefault();if(event.dataTransfer.types.includes('Files')){depth.current++;setDragging(true)}}}
  onDragOver={event=>{event.preventDefault();event.dataTransfer.dropEffect=disabled?'none':'copy'}}
  onDragLeave={event=>{event.preventDefault();depth.current=Math.max(0,depth.current-1);if(!depth.current)setDragging(false)}}
  onDrop={event=>{event.preventDefault();depth.current=0;setDragging(false);if(!disabled)onFiles(Array.from(event.dataTransfer.files))}}>
  <UploadCloud size={28} aria-hidden="true"/>
  <strong>Перетягніть CSV-файли сюди</strong>
  <button type="button" className="secondary" disabled={disabled} onClick={()=>input.current?.click()}>Обрати файли</button>
  <small>CSV у UTF-8 · до 2 МіБ на файл, 10 МіБ на набір</small>
  <input ref={input} type="file" multiple accept=".csv,text/csv" hidden disabled={disabled}
   onChange={event=>{onFiles(Array.from(event.currentTarget.files??[]));event.currentTarget.value=''}}/>
 </div>;
}

export function FileChoices({choices,tables,disabled,onChange}:{choices:FileChoice[];tables:string[];disabled:boolean;onChange:(choices:FileChoice[])=>void}){
 if(!choices.length)return null;
 return <ul className="csv-choices">{choices.map((choice,index)=><li key={choice.file.name}>
  <span>{choice.file.name} <small>({(choice.file.size/1024).toFixed(1)} КіБ)</small></span>
  <select aria-label={`Таблиця для ${choice.file.name}`} value={choice.table} disabled={disabled}
   onChange={event=>onChange(choices.map((item,i)=>i===index?{...item,table:event.target.value}:item))}>
   <option value="">Обери таблицю</option>{tables.map(table=><option key={table}>{table}</option>)}
  </select>
  <button className="secondary" type="button" aria-label={`Прибрати ${choice.file.name}`} disabled={disabled}
   onClick={()=>onChange(choices.filter((_,i)=>i!==index))}><X size={16}/></button>
 </li>)}</ul>;
}

export function CSVValidation({report}:{report:ValidationReport}){
 return <section className="csv-validation" aria-label="Результат перевірки">
  <div className={`csv-message ${report.valid?'success':'error'}`} role={report.valid?'status':'alert'}>
   <strong>{report.valid?'Дані пройшли перевірку':'Потрібно виправити дані'}</strong>
   <span>{report.row_count} записів · {report.error_count} помилок</span>
  </div>
  {report.missing_tables.length>0&&<p className="csv-message">
   Незавантажені таблиці можуть обмежити аналітику: {report.missing_tables.map(table=>`${table}.csv`).join(', ')}.
  </p>}
  {report.errors_truncated&&<p>Показано перші 200 помилок. Виправ їх і перевір файли повторно.</p>}
  {report.errors.length>0&&<div className="table-scroll"><table>
   <thead><tr><th>Файл</th><th>Рядок</th><th>Колонка</th><th>Помилка</th></tr></thead>
   <tbody>{report.errors.map((error,i)=><tr key={i}><td>{error.file||error.table||'Набір'}</td>
    <td>{error.row??'—'}</td><td>{error.column??'—'}</td><td>{error.message}</td></tr>)}</tbody>
  </table></div>}
 </section>;
}
