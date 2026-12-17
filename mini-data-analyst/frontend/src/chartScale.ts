/** Presentation only: never transform the values returned by the API. */
export function finiteValues(values:unknown[]):number[]{return values.filter((v):v is number=>typeof v==='number'&&Number.isFinite(v));}
export function focusedDomain(values:unknown[],percent=false):[number,number]{
 const data=finiteValues(values);if(!data.length)return [0,1];
 const min=Math.min(...data),max=Math.max(...data),span=max-min;
 const padding=span>0?Math.max(span*.15,Math.max(Math.abs(min),Math.abs(max))*Number.EPSILON*4):Math.max(Math.abs(min)*.05,1);
 let low=min-padding,high=max+padding;
 const step=niceStep(high-low);
 if(step>0){
  low=Math.min(min,roundTick(Math.floor(low/step)*step));
  high=Math.max(max,roundTick(Math.ceil(high/step)*step));
 }
 if(percent&&min>=0&&max<=100){low=Math.max(0,low);high=Math.min(100,high);}
 return [low,high];
}
export function zeroDomain(values:unknown[],percent=false):[number,number]{
 const data=finiteValues(values);if(!data.length)return [0,1];
 const min=Math.min(0,...data),max=Math.max(0,...data);
 if(min===max)return [0,1];
 const span=max-min;
 return [min<0?min-span*.08:0,percent&&min>=0&&max<=100?Math.min(100,max+span*.12)||1:max>0?max+span*.12:0];
}
export function closeValues(values:unknown[]):boolean{
 const data=finiteValues(values);if(data.length<2)return false;
 const min=Math.min(...data),max=Math.max(...data),magnitude=Math.max(Math.abs(min),Math.abs(max));
 return magnitude>0&&max>min&&(max-min)/magnitude<.2;
}
function niceStep(span:number):number{
 if(!Number.isFinite(span)||span<=0)return 0;
 const target=span/5;
 const power=10**Math.floor(Math.log10(target));
 if(!power)return 0;
 return ([1,2,2.5,5,10].find(factor=>factor*power>=target)??10)*power;
}

function roundTick(value:number):number{
 return Number(value.toPrecision(15));
}

export function roundedTicks(domain:[number,number]):number[]|undefined{
 const [low,high]=domain;
 const step=niceStep(high-low);
 if(!step)return undefined;
 const first=Math.ceil(low/step-Number.EPSILON);
 const last=Math.floor(high/step+Number.EPSILON);
 if(!Number.isSafeInteger(first)||!Number.isSafeInteger(last)||last-first>8)return undefined;
 const ticks=Array.from({length:last-first+1},(_,i)=>roundTick((first+i)*step))
  .filter(value=>value>=low&&value<=high);
 return ticks.length>=2?ticks:undefined;
}
export function exactNumber(value:unknown):string{
 if(value===null||value===undefined)return '—';
 if(typeof value!=='number')return String(value);
 if(!Number.isFinite(value))return '—';
 if(value!==0&&Math.abs(value)<1e-8)return value.toExponential(6);
 return new Intl.NumberFormat('uk-UA',{maximumFractionDigits:12}).format(value);
}
export function axisNumber(value:number,domain:[number,number]):string{
 const span=domain[1]-domain[0];
 if(span>0&&span<.000001)return value.toExponential(3);
 const digits=span>0?Math.min(10,Math.max(0,Math.ceil(-Math.log10(span/5))+1)):2;
 return new Intl.NumberFormat('uk-UA',{maximumFractionDigits:digits}).format(value);
}

export function detailBarBase(domain:[number,number],values:unknown[]):number{
 const data=finiteValues(values);
 if(data.length&&data.every(v=>v>=0))return domain[0];
 if(data.length&&data.every(v=>v<=0))return domain[1];
 return 0;
}
export function barInterval(value:number|null,base:number):[number,number]|null{
 if(value===null||!Number.isFinite(value))return null;
 return [Math.min(base,value),Math.max(base,value)];
}
export function shareOfTotal(value:number|null,total:number):number|null{
 return typeof value==='number'&&Number.isFinite(value)&&value>=0&&total>0?100*value/total:null;
}
