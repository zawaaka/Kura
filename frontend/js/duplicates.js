// Вкладка «Дубликаты». selected берётся из app.js во время вызова
let dupFilter='all', dupGroups=[], dupRoot=null, dupRunning=false, dupBusy=false, dupMin=10;
const dupChoice=new Map(); // ручной выбор переживает перерисовку
const dupChecked=f=>dupChoice.get(f.path)??f.auto;

function renderDup(){
  $('dupDisk').textContent=dupRunning||dupRoot ? `Диск ${dupRoot}` : selected ? `Диск ${selected}` : 'Диск не выбран';
  $('dupStart').disabled=dupRunning||!selected;
  $('dupCancel').classList.toggle('hidden',!dupRunning);
  $('dupMin').disabled=dupRunning;
  const match={all:()=>true, safe:g=>g.files.slice(1).some(dupChecked), program:g=>g.files.some(f=>f.program)}[dupFilter];
  const shown=dupGroups.filter(match).slice(0,100);
  $('dupDelete').classList.toggle('hidden',!dupGroups.length||dupRunning);
  $('dupDelete').disabled=dupBusy;
  $('dupList').innerHTML=shown.map(g=>`<div class="card p-3 space-y-1">
    <div class="flex flex-wrap items-center gap-2 px-3 pb-1">
      <p class="text-sm font-bold">Копий: ${g.files.length}, по ${size(g.size)}</p>
      <span class="dup-badge hidden rounded-md border border-line text-mute text-xs px-2 py-0.5">Компоненты программ (не отмечены)</span>
    </div>
    ${g.files.map((f,i)=>`<div class="row duprow">
      ${i ? `<input type="checkbox" class="accent-red-400 shrink-0 w-16" data-path="${esc(f.path)}" data-size="${g.size}" ${f.program?'data-program':''} aria-label="Удалить ${esc(f.name)}" ${dupChecked(f)?'checked':''}>`
          : '<span class="shrink-0 w-16 text-center rounded-md border border-mint/40 bg-mint/10 text-mint text-xs py-0.5">Оставить</span>'}
      <div class="flex-1 min-w-0"><div class="truncate text-sm">${esc(f.name)}</div>
        <div class="text-xs text-mute break-all">${esc(f.path)} · ${new Date(f.mtime*1000).toLocaleDateString('ru')}</div></div>
      <button class="btn btn-quiet !px-2 !py-0.5 shrink-0" data-reveal="${esc(f.path)}" title="Открыть в Проводнике" aria-label="Открыть в Проводнике">↗</button>
    </div>`).join('')}
  </div>`).join('') || (dupGroups.length?'<p class="text-mute text-sm p-3">В этом фильтре нет групп</p>':'');
  dupCount();
}

// Считает только то, что удалит кнопка: отмеченные файлы на экране
function dupCount(){
  const checked=[...document.querySelectorAll('#dupList input:checked')];
  const bytes=checked.reduce((s,x)=>s+Number(x.dataset.size),0);
  $('dupSummary').textContent=dupGroups.length
    ? `Групп: ${dupGroups.length} · отмечено файлов: ${checked.length} · можно освободить ${size(bytes)}${dupFilter!=='all'?' · удаляются только отмеченные в этом фильтре':dupGroups.length>100?' · показаны 100 крупнейших':''}` : '';
  [...$('dupList').children].forEach(card=>card.querySelector('.dup-badge')
    ?.classList.toggle('hidden',!card.querySelector('input[data-program]:not(:checked)')));
}

async function dupStart(){
  const root=selected;
  if(!await pywebview.api.dup_start(root,dupMin)) return toast('Не удалось начать поиск');
  dupRoot=root; dupRunning=true; dupGroups=[]; dupChoice.clear(); renderDup(); dupPoll();
}

async function dupPoll(){
  const s=await pywebview.api.dup_status();
  if(s.running){
    $('dupProgress').textContent=s.text+(s.progress===null?'':` · ${Math.round(s.progress*100)}%`);
    return setTimeout(dupPoll,500);
  }
  dupGroups=await pywebview.api.dup_results()||[]; dupRunning=false;
  $('dupProgress').textContent=s.error ? 'Поиск не удался: '+s.error
    : s.cancelled ? 'Остановлено, список неполный' : dupGroups.length ? 'Поиск завершён' : 'Дубликатов не найдено';
  renderDup();
}

async function dupDelete(){
  if(dupBusy) return;
  const checked=[...document.querySelectorAll('#dupList input:checked')].map(x=>x.dataset.path);
  if(!checked.length) return toast('Ничего не отмечено');
  dupBusy=true; renderDup();
  try{
    // перепроверка: первую из оставшихся копий не удаляем никогда
    const fresh=await pywebview.api.dup_results()||[];
    const allowed=new Set(fresh.flatMap(g=>g.files.slice(1).map(f=>f.path)));
    const paths=checked.filter(p=>allowed.has(p));
    if(paths.length!==checked.length){ dupGroups=fresh; return toast('Файлы изменились. Проверьте список и нажмите ещё раз') }
    const r=await pywebview.api.trash(paths);
    dupGroups=await pywebview.api.dup_results()||[];
    if(dupRoot!==selected) delete driveCache[dupRoot];
    toast(`В Корзине: ${r.deleted.length} (${size(r.freed)})`+(r.errors.length?`. Ошибок: ${r.errors.length}, ${r.errors[0].error}`:''));
    if(r.deleted.length) await refreshAfterTrash(); // «Комбайн» тоже обновляется
  } finally { dupBusy=false; renderDup() }
}

document.querySelectorAll('[data-filter]').forEach(b=>b.onclick=()=>{
  dupFilter=b.dataset.filter;
  document.querySelectorAll('[data-filter]').forEach(x=>x.classList.toggle('on',x===b));
  renderDup();
});
$('dupStart').onclick=dupStart;
$('dupCancel').onclick=()=>pywebview.api.dup_cancel();
$('dupDelete').onclick=dupDelete;
$('dupMin').onchange=e=>dupMin=Number(e.target.value);
$('dupList').onchange=e=>{ const p=e.target.dataset.path; if(p){ dupChoice.set(p,e.target.checked); dupCount() } };
