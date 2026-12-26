(()=>{
// Close the native navigation on initial narrow view; desktop remains expanded.
const menu=document.querySelector('.r53-menu');if(menu&&matchMedia('(max-width:650px)').matches)menu.open=false;
// Filter only the 50 already authorized rows, without loading any hidden records.
const q=document.getElementById('r53-search'),source=document.getElementById('r53-source'),result=document.getElementById('r53-result');
if(q&&source&&result){const rows=[...document.querySelectorAll('.r53-table tbody tr')],norm=s=>s.normalize('NFKC').replace(/[\u064B-\u065F\u0670\u0640]/g,'').replace(/[أإآ]/g,'ا').replace(/ى/g,'ي').toLowerCase().trim();function filter(){let n=0;for(const r of rows){r.hidden=!(norm(r.textContent).includes(norm(q.value))&&(!source.value||source.value===r.dataset.source));if(!r.hidden)n++;}result.textContent=`${n} من ${rows.length} بند معروض`;}q.addEventListener('input',filter);source.addEventListener('change',filter);filter();}

})();
