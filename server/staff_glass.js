document.addEventListener('DOMContentLoaded',()=>{
  const search=document.querySelector('#glass-search'), list=document.querySelector('.glass-list');
  const links=[...list.querySelectorAll('a')], results=document.createElement('div');
  results.className='glass-panel results'; results.hidden=true;
  search.closest('.glass-top').after(results);
  function update(){
    const q=search.value.trim().toLowerCase();
    results.replaceChildren();
    results.hidden=!q;
    if(!q)return;
    for(const link of links)if(link.dataset.label.toLowerCase().includes(q))results.append(link.cloneNode(true));
    if(!results.childElementCount)results.textContent='لا توجد مساحة مطابقة لهذا التكليف.';
  }
  search.addEventListener('input',update);
  document.addEventListener('keydown',ev=>{
    if((ev.ctrlKey||ev.metaKey)&&ev.code==='KeyK'){
      ev.preventDefault();location.hash='home';search.focus();search.select();
    }
    if(ev.key==='Escape'){search.value='';update()}
    if(ev.key==='Enter'&&ev.target===search)results.querySelector('a')?.click();
  });
  document.querySelectorAll('.glass-metric').forEach(card=>{
    const link=document.createElement('a');
    link.href=card.dataset.module;link.className='metric-link';card.replaceWith(link);link.append(card);
  });
  function select(){
    search.value='';update();
    const dest=document.getElementById(location.hash.slice(1));
    const active=dest?.closest('.view')||document.getElementById('home');
    document.querySelectorAll('.r53-links a').forEach(a=>{
      if(a.getAttribute('href')==='#'+active.id)a.setAttribute('aria-current','page');
      else a.removeAttribute('aria-current');
    });
    if(dest?.classList.contains('view'))window.scrollTo(0,0);
  }
  addEventListener('hashchange',select); select();
});
