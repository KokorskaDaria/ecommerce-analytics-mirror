export const modules = [
 {id:'conversion-funnel',name:'Воронка конверсії',en:'Conversion Funnel',description:'Шлях від першого візиту до покупки',icon:'filter',file:'01_Conversion_funell.sql'},
 {id:'abandoned-carts',name:'Покинуті кошики',en:'Abandoned Carts',description:'На яких етапах ми втрачаємо покупців',icon:'cart',file:'02_abandoned_carts.sql'},
 {id:'traffic-sources',name:'Джерела трафіку',en:'Traffic Sources',description:'Внесок каналів у продажі та виручку',icon:'traffic',file:'03_traffic_sources.sql'},
 {id:'rfm-analysis',name:'RFM-аналіз',en:'RFM Analysis',description:'Сегментація та цінність клієнтів',icon:'users',file:'04_rfm_analysis.sql'},
 {id:'cohort-analysis',name:'Когортний аналіз',en:'Cohort Analysis',description:'Як клієнти повертаються до покупок',icon:'cohort',file:'05_cohort_analysis.sql'},
 {id:'discount-analysis',name:'Аналіз знижок',en:'Discount Analysis',description:'Знижки, середній чек і прибуток',icon:'discount',file:'06_discount_analysis.sql'},
 {id:'price-margin',name:'Ціни та маржа',en:'Price & Margin',description:'Цінові сегменти та маржинальність',icon:'price',file:'07_price_margin_analysis.sql'},
 {id:'abc-analysis',name:'ABC-аналіз',en:'ABC Analysis',description:'Товари з найбільшим внеском у виручку',icon:'abc',file:'08_abc_analysis.sql'},
];
// Виключно макетні приклади для перевірки UI. Не результати SQL або дані користувача.
export const revenue=[{name:'Січ',value:24100},{name:'Лют',value:28200},{name:'Бер',value:26700},{name:'Кві',value:34500},{name:'Тра',value:32100},{name:'Чер',value:39700},{name:'Лип',value:36300},{name:'Сер',value:44600},{name:'Вер',value:42100},{name:'Жов',value:50300},{name:'Лис',value:48700},{name:'Гру',value:58200}];
export const traffic=[{name:'Organic',value:38},{name:'Paid',value:27},{name:'Direct',value:21},{name:'Email',value:14}];
export const colors=['#3568ed','#7496ff','#adbdff','#dce5ff'];
export const demo={id:'demo',name:'Демонстраційний датасет'};
export const money=(n:number)=>new Intl.NumberFormat('uk-UA',{style:'currency',currency:'USD',maximumFractionDigits:0}).format(n);
export const number=(n:number)=>new Intl.NumberFormat('uk-UA').format(n);

