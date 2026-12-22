let drives=[], selected=null, data=null, stack=[], scanning=false;

const NAV_ICONS={'Комбайн':'<svg width="20" height="20" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" class="shrink-0" aria-hidden="true"><path d="M2 2h5v12H2zM9 2h5v5H9zM9 9h5v5H9z"/></svg>',
  'Дубликаты':'<svg width="20" height="20" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" class="shrink-0" aria-hidden="true"><path d="M5 5h9v9H5zM11 5V2H2v9h3"/></svg>'};
// Память окна: диск -> {data, stack, note}
const driveCache={};
let bridge=Promise.resolve(); // cached(root) меняет дерево в Python, поэтому такие вызовы идут по очереди
const queue=job=>bridge=bridge.then(job).catch(e=>console.error(e));
function remember(){ if(data) driveCache[selected]={data,stack,note:$('note').textContent} }
function applyDrive(e){ data=e.data; stack=e.stack; $('note').textContent=e.note; show() }
function fadeIn(...els){ for(const el of els){ el.classList.remove('fade'); void el.offsetWidth; el.classList.add('fade') } }

function nav(tab='Комбайн'){
  $('nav').innerHTML=['Комбайн','Дубликаты']
    .map(n=>`<button class="nav ${n===tab?'on':''}" data-tab="${n}">${NAV_ICONS[n]}${n}</button>`).join('');
  document.querySelector('[data-tab="Настройки"]').classList.toggle('on',tab==='Настройки');
  $('title').textContent=tab;
  $('combine').classList.toggle('hidden',tab!=='Комбайн');
  $('dups').classList.toggle('hidden',tab!=='Дубликаты');
  $('settings').classList.toggle('hidden',tab!=='Настройки');
  for(const el of [$('sub'),$('note'),document.querySelector('[data-act="refresh"]')])
    el.classList.toggle('invisible',tab!=='Комбайн');
  if(tab==='Дубликаты') renderDup();
  if(tab==='Комбайн') renderMap();
}

function show(){ renderLists(); renderMap() }
function reset(){ data=null; stack=[]; pick=null; aiCache.clear(); $('note').textContent=''; renderDrives(); show() }

async function refresh(){
  drives=await pywebview.api.drives();
  if(!drives.some(d=>d.path===selected)) selected=[...drives].sort((a,b)=>pct(b)-pct(a))[0]?.path;
  $('sub').textContent=`Дисков: ${drives.length} · обновлено ${new Date().toLocaleTimeString('ru',{hour:'2-digit',minute:'2-digit'})}`;
  renderDrives(); renderLists();
  if(!scanning){ await loadCached(); preload() }
}

// Переключает Python на диск и обновляет память. Вызывать только через queue
async function fetchDrive(root){
  const c=await pywebview.api.cached(root);
  if(!c) return;
  const d=await pywebview.api.results();
  if(!d) return;
  const old=driveCache[root];
  return driveCache[root]={data:d, stack:old?.stack||[d.tree],
    note:old?.note||`Сохранённые данные от ${new Date(c.time*1000).toLocaleString('ru')}`};
}

function loadCached(){
  const root=selected;
  return queue(async()=>{
    if(scanning || root!==selected) return;
    const e=await fetchDrive(root);
    if(e && !scanning && root===selected) applyDrive(e);
  });
}

// Фоновая подгрузка остальных дисков; после каждого возвращаем Python на выбранный
function preload(){
  for(const {path} of drives) queue(async()=>{
    if(scanning || path===selected || driveCache[path]) return;
    try { await fetchDrive(path) }
    finally { await pywebview.api.cached(selected) }
  });
}

// Процент оценочный: прочитанные байты от занятого места на диске
function scanProgress(text, part){
  $('scanBar').classList.toggle('collapsed',!scanning);
  $('progress').textContent=text;
  $('scanPct').textContent=`≈${part}%`;
  $('scanFill').style.width=part+'%';
}

async function poll(){
  const s=await pywebview.api.status();
  if(s.running){
    const used=drives.find(d=>d.path===selected)?.used;
    scanProgress(`Файлов: ${s.files.toLocaleString('ru')} · ${size(s.bytes)}`, used?Math.min(99,Math.round(s.bytes/used*100)):0);
    return setTimeout(poll,500);
  }
  scanning=false; $('scanBar').classList.add('collapsed'); renderDrives(); renderLists();
  if(s.error) return toast('Сканирование не удалось: '+s.error);
  data=await pywebview.api.results(); stack=[data.tree]; show();
  $('note').textContent=`${s.cancelled?'Остановлено, данные неполные':s.fast?'Готово (MFT)':'Готово (обычный обход)'}. Закрыто системой: ${s.denied} (это нормально)`;
  remember();
}

async function openPath(path){
  await bridge;
  if(!stack.length) return;
  const f=await pywebview.api.folder(path);
  if(!f) return;
  // с карты можно прыгнуть на несколько уровней: достраиваем крошки
  const levels=[stack[0]];
  let p=stack[0].path.replace(/\\$/,'');
  for(const part of path.slice(p.length).split('\\').filter(Boolean).slice(0,-1)){
    p+='\\'+part;
    const level=await pywebview.api.folder(p);
    if(level) levels.push(level);
  }
  stack=[...levels,f]; pick=null; show(); fadeIn($('folders'),$('mapBox'));
}

// Подсветка выбранной папки сразу, в фазе захвата: до обработчиков, которые ждут Python
document.addEventListener('click', e=>{
  const hit=e.target.closest('[data-row], #mapBox [data-path]'); if(!hit) return;
  const path=hit.dataset.row||hit.dataset.path;
  for(const el of document.querySelectorAll('[data-row], #mapBox [data-path]'))
    el.classList.toggle('sel',(el.dataset.row||el.dataset.path)===path);
}, true);

// QR грузим при открытии окна; после ошибки следующее открытие пробует снова
function loadQr(){
  const img=$('donateQr'), fail=$('donateQrFail');
  if(img.complete && img.naturalWidth) return;
  const showFail=on=>{ img.classList.toggle('hidden',on); fail.classList.toggle('hidden',!on); fail.classList.toggle('grid',on) };
  showFail(false);
  img.onerror=()=>showFail(true);
  img.src=img.dataset.src;
}

async function copyLink(text){
  try { await navigator.clipboard.writeText(text) }
  catch {
    const t=document.createElement('textarea'); t.value=text; document.body.append(t); t.select();
    const ok=document.execCommand('copy'); t.remove();
    if(!ok) return toast('Не удалось скопировать ссылку');
  }
  toast('Ссылка скопирована');
}

document.addEventListener('click', async e=>{
  const el=e.target.closest('button,[data-drive]'); if(!el) return;
  const q=el.dataset;
  if(q.tab) nav(q.tab);
  if(q.donate){ $('donate').classList.toggle('hidden',q.donate!=='open'); if(q.donate==='open') loadQr() }
  if(q.copyLink) copyLink(q.copyLink);
  if(q.act==='refresh') refresh();
  if(q.act==='scan' && !scanning && await bridge.then(()=>pywebview.api.scan(selected))){ scanning=true; delete driveCache[selected]; reset(); scanProgress('Начинаю сканирование…',0); poll() }
  if(q.act==='cancel') pywebview.api.cancel();
  if(q.drive && q.drive!==selected){ if(scanning) return toast('Дождитесь конца сканирования или остановите его'); if(busy||dupBusy) return toast('Дождитесь окончания удаления'); remember(); selected=q.drive; reset(); if(driveCache[selected]) applyDrive(driveCache[selected]); loadCached() }
  if(q.act==='reset-cache'){
    if(scanning||busy) return toast('Дождитесь окончания операции');
    for(const k in driveCache) delete driveCache[k];
    reset(); toast('Кэш в памяти сброшен');
  }
  if(q.crumb){ stack.length=Number(q.crumb)+1; pick=null; show(); fadeIn($('folders'),$('mapBox')) }
  if(q.row) select(stack.at(-1).children.find(x=>x.path===q.row));
});
document.addEventListener('dblclick', e=>{
  const el=e.target.closest('[data-row], #mapBox [data-path]');
  if(el) openPath(el.dataset.row||el.dataset.path);
});
document.addEventListener('keydown', e=>{
  if(e.key==='Enter' && e.target.dataset.drive) e.target.click();
  if(e.key==='ArrowRight' && e.target.dataset.row) openPath(e.target.dataset.row);
});

nav();
window.addEventListener('pywebviewready', refresh);
