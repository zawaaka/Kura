// Модалка доната. Впишите свои реквизиты в value
const DONATE=[{name:'Карта',value:''},{name:'СБП / телефон',value:''},{name:'Ссылка',value:''}];

$('donateList').innerHTML=DONATE.map((d,i)=>`<div class="flex items-center gap-2">
  <div class="flex-1 min-w-0"><p class="text-xs text-mute">${esc(d.name)}</p><p class="text-sm break-all">${esc(d.value||'Ещё не заполнено')}</p></div>
  <button class="btn" data-copy="${i}" ${d.value?'':'disabled'}>Скопировать</button></div>`).join('');

document.addEventListener('click', e=>{
  const act=e.target.closest('[data-donate]')?.dataset.donate;
  if(act||e.target.id==='donate') $('donate').classList.toggle('hidden',act!=='open');
  const i=e.target.closest('[data-copy]')?.dataset.copy;
  if(i!==undefined) navigator.clipboard.writeText(DONATE[i].value).then(()=>toast('Скопировано'),()=>toast('Не удалось скопировать'));
});
document.addEventListener('keydown', e=>{ if(e.key==='Escape') $('donate').classList.add('hidden') });
