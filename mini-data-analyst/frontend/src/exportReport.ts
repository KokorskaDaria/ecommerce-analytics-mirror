import reportStyles from './styles.css?inline';

export interface ReportOptions {
  content: HTMLElement;
  title: string;
  datasetName: string;
  isMock: boolean;
  generatedAt?: Date;
  tables?: {title:string;headers:string[];rows:(string|number)[][]}[];
}

/** Self-contained snapshot: inline CSS and SVG, no app scripts or network assets. */
export function buildReport(options: ReportOptions): string {
  const doc = document.implementation.createHTMLDocument(options.title);
  doc.documentElement.lang = 'uk';
  const meta = doc.createElement('meta'); meta.setAttribute('charset','UTF-8'); doc.head.prepend(meta);
  const viewport=doc.createElement('meta');viewport.name='viewport';viewport.content='width=device-width, initial-scale=1';doc.head.append(viewport);
  const policy=doc.createElement('meta');policy.httpEquiv='Content-Security-Policy';
  policy.content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; script-src 'unsafe-inline'; font-src 'none'; base-uri 'none'; form-action 'none'";
  doc.head.append(policy);
  const style = doc.createElement('style');
  style.textContent=reportStyles+`
    body{background:#f6f8fc;color:#202b43}main{max-width:1150px;padding:32px;margin:auto}
    .report-header{padding-bottom:24px;margin-bottom:24px;border-bottom:1px solid #dce3f0}
    .report-header h1{font-size:26px}.report-meta{color:#62728c;margin:10px 0;font-size:13px}
    .report-warning{padding:14px;border:1px solid #e7cd87;border-radius:8px;background:#fff8e3;color:#785e20;margin:14px 0}
    .report-print{padding:11px 16px;background:#3568ed;color:white;border:0;border-radius:7px;margin:10px 0}
    .report-content{padding:0;max-width:none}.report-content .prototype,.report-content .modules,.report-content footer,.report-content .back{display:none!important}
    .table-scroll{overflow:visible}table{width:100%}.recharts-responsive-container{min-width:0}
    .report-content .recharts-wrapper{max-width:100%;width:100%!important}
    .report-content svg.recharts-surface{max-width:100%;height:auto}
    .recharts-tooltip-wrapper{display:none!important}.result-table{margin-top:24px}
    @media screen and (max-width:650px){.report-content .table-scroll,.report-content .chart-scroll{overflow-x:auto}.report-content .chart-scroll .report-chart{min-width:520px}main{padding:18px}.charts{grid-template-columns:1fr}.stats{grid-template-columns:repeat(2,minmax(0,1fr))}}
    @page{size:A4 landscape;margin:12mm}
    @media print{body{background:white;-webkit-print-color-adjust:exact;print-color-adjust:exact}main{padding:0;max-width:none}.report-print{display:none}.panel,.stat{break-inside:avoid;box-shadow:none}.charts{display:block}.charts>.panel{margin-bottom:18px}.stats{grid-template-columns:repeat(4,minmax(0,1fr))}thead{display:table-header-group}tr{break-inside:avoid}h2{break-after:avoid}.report-header{break-after:avoid}.table-scroll{overflow:visible}}
  `;
  doc.head.append(style);
  const main=doc.createElement('main'); const header=doc.createElement('section');header.className='report-header';
  const heading=doc.createElement('h1');heading.textContent=options.title;header.append(heading);
  const metaText=doc.createElement('p');metaText.className='report-meta';
  metaText.textContent=`Набір даних: ${options.datasetName} · Сформовано: ${(options.generatedAt||new Date()).toLocaleString('uk-UA')}`;
  header.append(metaText);
  if(options.isMock){const warning=doc.createElement('div');warning.className='report-warning';warning.textContent='МАКЕТНИЙ ЗВІТ. Ці значення є прикладом інтерфейсу, а не результатами SQL або аналізу датасету. PostgreSQL ще не підключено.';header.append(warning)}
  const explanation=doc.createElement('p');explanation.textContent='Збережений знімок аналітики. Графіки статичні; для PDF натисни «Друк / PDF» і обери «Зберегти як PDF».';header.append(explanation);
  const print=doc.createElement('button');print.className='report-print';print.textContent='Друк / PDF';print.setAttribute('onclick','window.print()');header.append(print);main.append(header);
  const content=options.content.cloneNode(true) as HTMLElement;content.className='report-content';
  content.querySelectorAll('.recharts-responsive-container').forEach(container=>{
    const svg=container.querySelector('.recharts-wrapper > svg.recharts-surface')?.cloneNode(true) as SVGSVGElement|undefined;
    if(svg){svg.setAttribute('style','width:100%;height:auto;display:block');const wrapper=doc.createElement('div');wrapper.className='report-chart';wrapper.append(svg);const legend=container.querySelector('.recharts-legend-wrapper')?.cloneNode(true) as HTMLElement|undefined;if(legend){legend.style.position='static';legend.style.width='100%';legend.style.height='auto';wrapper.append(legend)}container.replaceWith(wrapper)}
  });
  content.querySelectorAll('.report-actions,.errors,button,input,select,textarea,script,iframe,object,embed,link,style,foreignObject,.modules,.prototype,footer,.back,.recharts-tooltip-wrapper').forEach(n=>n.remove());
  // Preserve text only for links; strip handlers and external references from the snapshot.
  content.querySelectorAll('a').forEach(a=>a.replaceWith(doc.createTextNode(a.textContent||'')));
  content.querySelectorAll('*').forEach(el=>{for(const attr of [...el.attributes]){
    if(/^on/i.test(attr.name)||['src','srcset','href','xlink:href'].includes(attr.name)){el.removeAttribute(attr.name);continue}
    if(attr.value.includes('url(')){
      const value=attr.value.replace(/url\(["']?[^)"']*#([^)'"\s]+)["']?\)/g,'url(#$1)');
      if(/url\((?!#)/.test(value))el.removeAttribute(attr.name);else el.setAttribute(attr.name,value);
    }
  }});
  main.append(content);
  for(const tableData of options.tables||[]){const section=doc.createElement('section');section.className='panel result-table';const title=doc.createElement('h2');title.textContent=tableData.title;section.append(title);const table=doc.createElement('table');const head=table.createTHead().insertRow();for(const label of tableData.headers){const th=doc.createElement('th');th.textContent=label;head.append(th)}const body=table.createTBody();for(const row of tableData.rows){const tr=body.insertRow();for(const value of row){tr.insertCell().textContent=String(value)}}section.append(table);main.append(section)}
  const footer=doc.createElement('p');footer.className='report-meta';footer.textContent='Міні дата-аналітик · HTML-звіт · Знімок поточного розділу';main.append(footer);doc.body.append(main);
  return '<!doctype html>\n'+doc.documentElement.outerHTML;
}

export function downloadReport(options:ReportOptions):void{
 const html=buildReport(options);const blob=new Blob([html],{type:'text/html;charset=utf-8'});const url=URL.createObjectURL(blob);
 const link=document.createElement('a');link.href=url;
 const name=options.datasetName.replace(/[^\p{L}\p{N}_-]+/gu,'-').slice(0,65)||'dataset';
 link.download=`mini-analyst-${name}-${new Date().toISOString().slice(0,10)}.html`;
 document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
}


