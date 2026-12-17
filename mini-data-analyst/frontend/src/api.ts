export type Availability='available'|'partial'|'unavailable';
export type Value=string|number|boolean|null;
export interface MissingData {table:string;columns:string[];reason:string}
export interface Metric {id:string;label:string;value:number|null;unit:'USD'|'percent'|'count'|'days';status:Availability;missing:MissingData[]}
export interface ResultBlock {id:string;title:string;source:string;status:Availability;missing:MissingData[];columns:{key:string;label:string;type:'string'|'number'|'date'}[];rows:Record<string,Value>[];truncated:boolean;row_limit:number;chart?:{kind:'bar'|'line'|'pie'|'funnel'|'heatmap'|'pareto';x?:string;y?:string;fields?:string[];line?:string}|null}
export interface AnalysisResponse {dataset_id:string;module_id:string;status:Availability;is_mock:false;generated_at:string;metrics:Metric[];blocks:ResultBlock[];insight:string|null}
export interface DashboardResponse {dataset_id:string;is_mock:false;generated_at:string;metrics:Metric[];revenue_trend:ResultBlock;traffic_sources:ResultBlock;modules:{id:string;status:'not_checked'|Availability;missing:MissingData[]}[];notes:string[]}
export const liveEnabled=Boolean(import.meta.env.VITE_API_URL?.trim());
const base=(import.meta.env.VITE_API_URL?.trim()||'/api').replace(/\/$/,'');
async function request<T>(path:string,signal?:AbortSignal):Promise<T>{
 const response=await fetch(`${base}${path}`,{signal,cache:'no-store',headers:path.startsWith('/datasets/demo/')?{}:{Authorization:`Bearer ${browserAccess()}`}});
 let body:unknown;
 try{body=await response.json()}catch{throw new Error('Backend повернув не JSON. Перевір VITE_API_URL — він має завершуватися на /api.')}
 if(!response.ok){const detail=typeof body==='object'&&body!==null&&'detail' in body?String(body.detail):`Помилка API: ${response.status}`;throw new Error(detail)}
 return body as T;
}
export const api={
 dashboard:(id:string,signal?:AbortSignal)=>request<DashboardResponse>(`/datasets/${encodeURIComponent(id)}/dashboard`,signal),
 analysis:(id:string,module:string,signal?:AbortSignal)=>request<AnalysisResponse>(`/datasets/${encodeURIComponent(id)}/analytics/${encodeURIComponent(module)}`,signal),
};


export interface StoredDataset {
 id:string;name:string;is_demo:boolean;status:'draft'|'ready';created_at?:string;updated_at?:string;row_count?:number;
 file_count:number;validation_status:string;available_module_count:number|null;
}
function browserAccess():string {
 const key='mda-owner-access-v1';
 try {
  let token=localStorage.getItem(key);
  if(!token||!/^[0-9a-f]{64}$/.test(token)){
   token=Array.from(crypto.getRandomValues(new Uint8Array(32)),b=>b.toString(16).padStart(2,'0')).join('');
   localStorage.setItem(key,token);
  }
  return token;
 } catch {throw new Error('Для збереження доступу до наборів дозволь сховище браузера.');}
}
async function datasetRequest<T>(path:string,method='GET',body?:unknown):Promise<T>{
 const response=await fetch(`${base}/datasets${path}`,{
  method,cache:'no-store',headers:{Authorization:`Bearer ${browserAccess()}`,...(body===undefined?{}:{'Content-Type':body instanceof Blob?'text/csv':'application/json'})},
  body:body===undefined?undefined:body instanceof Blob?body:JSON.stringify(body),
 });
 if(response.status===204)return undefined as T;
 let result:unknown;
 try{result=await response.json()}catch{throw new Error('Backend не повернув JSON. Перевір адресу API.');}
 if(!response.ok){
  const detail=(result as {detail?:unknown})?.detail;
  throw new Error(typeof detail==='string'?detail:response.status===422?'Перевір параметри запиту: назву, файл і вибрану таблицю.':`Помилка API: ${response.status}`);
 }
 return result as T;
}
export const datasetApi={
 list:()=>datasetRequest<StoredDataset[]>(''),
 create:(name:string,requestId:string)=>datasetRequest<StoredDataset>('','POST',{name,request_id:requestId}),
 remove:(id:string)=>datasetRequest<void>(`/${encodeURIComponent(id)}`,'DELETE'),
};

export interface CSVFileInfo {table:string;filename:string;size:number;row_count:number;columns:string[];preview:Record<string,string>[];parse_error:string|null;expires_at:string}
export interface ValidationReport {revision:number;valid:boolean;error_count:number;errors_truncated:boolean;row_count:number;missing_tables:string[];errors:{table:string;file:string;row:number|null;column:string|null;message:string}[]}
export interface CSVState {revision:number;files:CSVFileInfo[];validation:ValidationReport|null}
export const csvApi={
 import:(id:string,revision:number)=>datasetRequest<{id:string;status:'ready';row_count:number}>(`/${encodeURIComponent(id)}/import?expected_revision=${revision}`,'POST'),
 format:()=>datasetRequest<{tables:{name:string;columns:{name:string;type:string;required:boolean}[]}[]}>('/csv-format'),
 files:(id:string)=>datasetRequest<CSVState>(`/${encodeURIComponent(id)}/files`),
 upload:(id:string,table:string,file:File,revision:number)=>datasetRequest<{revision:number;file:CSVFileInfo}>(`/${encodeURIComponent(id)}/files/${encodeURIComponent(table)}?filename=${encodeURIComponent(file.name)}&expected_revision=${revision}`,'POST',file),
 remove:(id:string,table:string,revision:number)=>datasetRequest<{revision:number}>(`/${encodeURIComponent(id)}/files/${encodeURIComponent(table)}?expected_revision=${revision}`,'DELETE'),
 validate:(id:string,revision:number)=>datasetRequest<ValidationReport>(`/${encodeURIComponent(id)}/validate?expected_revision=${revision}`,'POST'),
};


export interface EditState {
 name:string;revision:number;
 files:{table_name:string;filename:string;row_count:number;size_bytes:number}[];
}
export interface EditPlan {name:string;replace:string[];remove:string[]}
export const editApi={
 state:(id:string)=>datasetRequest<EditState>(`/${encodeURIComponent(id)}/edit`),
 upload:(path:string,table:string,file:File,revision:number)=>datasetRequest<void>(
  `${path}/files/${encodeURIComponent(table)}?filename=${encodeURIComponent(file.name)}&expected_revision=${revision}`,'POST',file),
 validate:(path:string,plan:EditPlan,revision:number)=>datasetRequest<ValidationReport>(
  `${path}/validate?expected_revision=${revision}`,'POST',plan),
 save:(path:string,plan:EditPlan,revision:number)=>datasetRequest<StoredDataset|{validation:ValidationReport}>(
  `${path}/save?expected_revision=${revision}`,'POST',plan),
 cancel:(path:string)=>datasetRequest<void>(path,'DELETE'),
};
