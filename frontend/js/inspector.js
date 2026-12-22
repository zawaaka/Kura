// Инспектор: выделенная папка, ИИ-анализ, действия
let pick=null; // {path, name, size, count, safety}
const aiCache=new Map(); // path -> 'wait' | ответ ask_ai

const STATUS={safe:['bg-mint','Безопасно очищать'],warn:['bg-peach','Проверьте перед удалением'],system:['bg-red-400','Системная, удаление заблокировано']};
const VERDICT={safe:['bg-mint','Безопасно'],caution:['bg-peach','Осторожно'],danger:['bg-red-400','Опасно']};
const badge=([dot,text])=>`<span class="inline-flex items-center gap-2 text-sm"><i class="w-2 h-2 rounded-full ${dot}"></i>${text}</span>`;

// Только меняет подсветку: перерисовка сломала бы двойной клик
function select(item){
  pick=item;
  document.querySelectorAll('#folders [data-row]').forEach(b=>b.classList.toggle('sel',b.dataset.row===item?.path));
  document.querySelectorAll('#mapBox [data-path]').forEach(b=>b.classList.toggle('sel',b.dataset.path===item?.path));
  renderInspector();
}

function aiBlock(){
  const r=aiCache.get(pick.path);
  const ask=text=>`<button class="btn w-full" data-ins="ai">✨ ${text}</button>`;
  if(!r) return ask('ИИ-анализ');
  if(r==='wait') return '<p class="text-sm text-mute">✨ ИИ анализирует папку…</p>';
  if(!r.ok) return `<p class="text-sm break-words">Анализ не удался: ${esc(r.error)}</p>${ask('Повторить')}`;
  const off=pick.safety==='system'?'disabled':'';
  const action={clean_contents:`<button class="btn w-full" data-ins="clean" ${off}>Рекомендовано: очистить содержимое</button>`,
    trash_folder:`<button class="btn w-full" data-ins="trash" ${off}>Рекомендовано: удалить папку</button>`,
    keep:'<p class="text-sm font-semibold">Рекомендация: оставить</p>'}[r.recommended_action]||'';
  return `${badge(VERDICT[r.verdict]||VERDICT.caution)}<p class="text-sm font-bold">${esc(r.app)}</p>
    <p class="text-sm text-mute">${esc(r.summary)}</p>${action}<p class="text-xs text-mute">Это подсказка ИИ, а не гарантия.</p>`;
}

function renderInspector(){
  if(!pick){ $('inspector').innerHTML='<h2 class="font-bold">Инспектор</h2><p class="text-sm text-mute">Щёлкните по папке в списке или на карте. Двойной щелчок открывает её.</p>'; return }
  const off=pick.safety==='system'?'disabled':'';
  $('inspector').innerHTML=`<div class="space-y-2">
      <h2 class="font-bold text-lg break-words">${esc(pick.name)}</h2>
      <p class="text-xs text-mute break-all">${esc(pick.path)}</p>
      <p class="text-2xl font-bold">${size(pick.size)}</p>
      ${pick.count!=null?`<p class="text-xs text-mute">Файлов: ${pick.count.toLocaleString('ru')}</p>`:''}
      ${badge(STATUS[pick.safety]||['bg-zinc-500','Без метки'])}</div>
    <div class="border-y border-line py-3 space-y-2">${aiBlock()}</div>
    <div class="space-y-2">
      <button class="btn w-full" data-ins="clean" ${off}>Очистить содержимое в Корзину</button>
      <button class="btn w-full" data-ins="trash" ${off}>Удалить папку в Корзину</button>
      ${pick.safety==='safe'?'<p class="text-xs text-mute">У безопасного кэша удаляется только содержимое, папка остаётся.</p>':''}
      <button class="btn w-full" data-ins="reveal">Открыть в Проводнике</button></div>`;
}

async function insAsk(path){
  aiCache.set(path,'wait'); renderInspector();
  try{ aiCache.set(path, await pywebview.api.ask_ai(path)) }
  catch(e){ aiCache.set(path,{ok:false,error:e.message||String(e)}) }
  renderInspector();
}

$('inspector').addEventListener('click', e=>{
  const el=e.target.closest('[data-ins]'); if(!el||!pick) return;
  const act=el.dataset.ins, item={path:pick.path, safety:pick.safety};
  if(act==='ai') insAsk(item.path);
  if(act==='reveal') pywebview.api.reveal(item.path);
  if(act==='clean') moveToTrash([item], el, true);
  if(act==='trash') moveToTrash([item], el);
});
