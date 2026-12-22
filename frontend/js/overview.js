// «Комбайн»: диски, крошки, список папок, удаление
const pct = d => d.total ? Math.round(d.used/d.total*100) : 0;

function donut(d, px){
  return `<svg width="${px}" height="${px}" viewBox="0 0 36 36" class="shrink-0" aria-hidden="true">
    <circle cx="18" cy="18" r="15" fill="none" stroke="#2f2f38" stroke-width="4"/>
    <circle cx="18" cy="18" r="15" fill="none" stroke="#d4d4d8" stroke-width="4" pathLength="100" stroke-dasharray="${pct(d)} 100" transform="rotate(-90 18 18)"/>
    <text x="18" y="21" text-anchor="middle" font-size="8" fill="#f4f4f5">${pct(d)}%</text></svg>`;
}

function renderDrives(){
  $('drives').innerHTML=drives.map(d=>{
    const on=d.path===selected, name=`${esc(d.label||'Диск')} (${esc(d.path.slice(0,2))})`;
    return `<div class="card shrink-0 flex items-center gap-3 px-4 ${on?'!border-zinc-400 !bg-line/60':'cursor-pointer'}" data-drive="${esc(d.path)}" tabindex="0">
      ${donut(d, on?68:44)}
      <div><p class="text-sm font-bold">${name}</p>
        <p class="text-xs text-mute">${on?`Занято ${size(d.used)} / свободно ${size(d.free)}`:`Свободно ${size(d.free)}`}</p>
        ${on?`<button class="btn scan !py-1 mt-1" data-act="scan" ${scanning?'disabled':''}>Сканировать</button>`:''}</div></div>`;
  }).join('');
}

function renderLists(){
  const cur=stack.at(-1);
  $('crumbs').innerHTML=stack.map((f,i)=>`${i?'<span class="text-mute">›</span>':''}<button class="rounded px-1 hover:bg-line" data-crumb="${i}">${esc(i?f.path.split('\\').filter(Boolean).pop():f.path)}</button>`).join('');
  $('cleanSafe').disabled=!data?.candidates.some(x=>x.safety==='safe');
  const items=cur?[...cur.children].sort((a,b)=>b.size-a.size):[];
  const max=items[0]?.size||1;
  $('folders').innerHTML=items.map(x=>`<button class="row ${pick?.path===x.path?'sel':''}" data-row="${esc(x.path)}">
      <span class="w-2/5 truncate text-sm">${esc(x.name)}</span>
      <span class="flex-1 h-1.5 rounded bg-line overflow-hidden"><span class="block h-full bg-zinc-400" style="width:${x.size/max*100}%"></span></span>
      <span class="w-20 text-right text-sm whitespace-nowrap">${size(x.size)}</span></button>`).join('')
    || `<p class="text-mute text-sm p-3">${scanning?'Идёт сканирование…':cur?'Здесь нет подпапок':'Выберите диск и нажмите «Сканировать»'}</p>`;
  renderInspector();
}

let busy = false;
// items: [{path, safety}], el: нажатая кнопка или блок карты
// contents: очистить одну папку, оставив её саму. Возвращает true, если удаление запускалось
async function moveToTrash(items, el, contents=false){
  if(busy) return toast('Дождитесь окончания предыдущего удаления');
  if(scanning) return toast('Дождитесь конца сканирования');
  if(items.some(x=>x.safety==='system')) return toast('Системная папка: удаление заблокировано');
  const risky = items.filter(x=>x.safety!=='safe');
  if(risky.length && !confirm(`${contents?'Переместить в Корзину всё содержимое папки?':'Переместить в Корзину?'}\n\n${risky.map(x=>x.path).join('\n')}`)) return;
  busy = true;
  const html = el?.innerHTML;
  let timer;
  try {
    if(el){
      el.disabled = true;
      el.classList.add('opacity-50');
      el.innerHTML = '<span class="inline-block w-3 h-3 border-2 border-current border-t-transparent rounded-full animate-spin"></span>';
    }
    toast('Перемещаю в Корзину…');
    await bridge; // Python должен стоять на выбранном диске
    // страховка: интерфейс разблокируется, даже если мост так и не ответит
    const r = await Promise.race([
      contents ? pywebview.api.clean_contents(items[0].path) : pywebview.api.trash(items.map(x=>x.path)),
      new Promise((_, no)=>{ timer = setTimeout(()=>no(new Error('нет ответа 90 секунд')), 90000) })
    ]);
    let stale = '';
    try { await refreshAfterTrash() }
    catch(e) { console.error(e); stale = 'Список не обновился: '+(e.message||e) }
    const ok = r.deleted.length ? `Освобождено ${size(r.freed)}. Очистите Корзину, чтобы вернуть место` : '';
    const more = r.errors.length>1 ? ` (и ещё ${r.errors.length-1})` : '';
    const fail = r.errors.length ? r.errors[0].error+more : '';
    toast([ok, fail, stale].filter(Boolean).join('. ') || 'Удалять нечего');
  } catch(e) {
    console.error(e);
    toast('Не удалось удалить: '+(e.message||e));
  } finally {
    clearTimeout(timer);
    busy = false;
    if(el){ el.disabled = false; el.classList.remove('opacity-50'); el.innerHTML = html }
  }
  return true;
}

// Перечитывает открытые уровни, чтобы остаться в той же папке
async function refreshAfterTrash(){
  const fresh = await pywebview.api.results();
  if(!fresh) return;
  const levels=[];
  for(const f of stack){
    const level = await pywebview.api.folder(f.path);
    if(!level) break;
    levels.push(level);
  }
  data = fresh;
  stack = levels.length ? levels : [fresh.tree];
  pick = stack.at(-1).children.find(x=>x.path===pick?.path) || null;
  aiCache.clear();
  remember();
  renderLists(); renderTreemap(stack.at(-1));
}

// Разметку инспектора и ответа ИИ строят другие модули: оформляем её после отрисовки
function polish(){
  for(const b of document.querySelectorAll('#inspector button, #aiBody button, #cleanSafe')){
    if(/Проводник/.test(b.textContent)) b.classList.add('btn-quiet');
    else if(/Корзин|Удалить|Очистить/i.test(b.textContent)) b.classList.add('btn-danger');
  }
  const text=pick && aiCache.get(pick.path)?.summary;
  if(text) for(const el of $('inspector').querySelectorAll('p,div,span'))
    if(el.textContent.trim()===text.trim()) el.classList.add('ai-box');
}
for(const id of ['inspector','aiBody']) new MutationObserver(polish).observe($(id),{childList:true,subtree:true});

document.addEventListener('click', e => {
  const all = e.target.closest('[data-clean-safe]');
  if(all) moveToTrash(data.candidates.filter(x=>x.safety==='safe'), all);
});
