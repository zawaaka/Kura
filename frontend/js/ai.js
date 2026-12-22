// Карточка ответа ИИ. Кнопка действия идёт через обычный moveToTrash
const VERDICT = {safe:['text-mint','Безопасно'], caution:['text-peach','Осторожно'], danger:['text-red-400','Не трогать']};
let aiSeq = 0, aiPlan = null;

function closeAi(){ aiSeq++; aiPlan=null; $('ai').classList.add('hidden') }

async function openAi(path, safetyMark){
  const seq = ++aiSeq;  // ответ на закрытую или старую карточку игнорируем
  aiPlan = null;
  $('ai').classList.remove('hidden');
  $('aiBody').innerHTML = `<p class="text-sm text-mute break-all">Изучаю папку ${esc(path)}…</p>`;
  $('aiClose').focus();
  let r;
  try { r = await pywebview.api.ask_ai(path) }
  catch(e) { r = {ok:false, error:e.message||String(e)} }
  if(seq!==aiSeq) return;
  if(!r.ok){ $('aiBody').innerHTML = `<p class="text-peach">${esc(r.error)}</p>`; return }
  const [color, label] = VERDICT[r.verdict];
  // safe-папку и так только очищаем (так устроен trash): подпись должна это отражать
  const contents = r.recommended_action==='clean_contents' || safetyMark==='safe';
  const off = r.verdict==='danger' || r.recommended_action==='keep' || safetyMark==='system';
  aiPlan = off ? null : {path, safety:safetyMark, contents};
  $('aiBody').innerHTML = `
    <span class="inline-block text-xs font-semibold rounded-full bg-line px-3 py-1 ${color}">${label}</span>
    <h2 class="text-xl font-bold break-words">${esc(r.app)}</h2>
    <p class="text-sm">${esc(r.summary)}</p>
    <p class="text-xs text-mute break-all">${esc(path)}</p>
    ${r.recommended_action==='keep' ? '<p class="text-sm text-mute">ИИ советует оставить эту папку.</p>' : ''}
    <button id="aiAct" class="btn main w-full disabled:opacity-40" ${off?'disabled':''}>
      ${contents?'Очистить содержимое в Корзину':'Удалить папку в Корзину'}</button>
    <p class="text-xs text-mute">ИИ может ошибаться: проверьте путь перед удалением.</p>`;
}

document.addEventListener('click', async e => {
  const ask = e.target.closest('[data-ai]');
  if(ask) return openAi(ask.dataset.ai, ask.dataset.safety);
  if(e.target.id==='ai' || e.target.closest('#aiClose')) return closeAi();
  const act = e.target.closest('#aiAct');
  if(act && aiPlan){
    const seq = aiSeq, {path, safety, contents} = aiPlan;
    if(await moveToTrash([{path, safety}], act, contents) && seq===aiSeq) closeAi();
  }
});
document.addEventListener('keydown', e => { if(e.key==='Escape') closeAi() });
