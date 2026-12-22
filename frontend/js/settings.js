// Вкладка «Настройки»
const CFG_FIELDS = {ai_base_url:'cfgUrl', ai_api_key:'cfgKey', ai_model:'cfgModel'};

function fillConfig(cfg){ for(const [k,id] of Object.entries(CFG_FIELDS)) $(id).value = cfg[k] }

async function loadConfig(){
  $('cfgSave').disabled = true;  // пока не загрузили, не даём затереть ключ пустым
  try { fillConfig(await pywebview.api.get_config()); $('cfgSave').disabled = false }
  catch(e) { toast('Не удалось прочитать настройки: '+(e.message||e)) }
}

async function saveConfig(){
  const data = Object.fromEntries(Object.entries(CFG_FIELDS).map(([k,id])=>[k,$(id).value]));
  try {
    const r = await pywebview.api.save_config(data);
    if(r.ok) fillConfig(r.config);
    toast(r.ok ? 'Настройки сохранены' : r.error);
  } catch(e) { toast('Не удалось сохранить: '+(e.message||e)) }
}

document.addEventListener('click', e => {
  if(e.target.closest('[data-tab="Настройки"]')) loadConfig();
  const preset = e.target.closest('[data-preset]');
  if(preset) $('cfgUrl').value = preset.dataset.preset;
  if(e.target.closest('#cfgSave')) saveConfig();
  if(e.target.closest('#cfgShow')){
    const hidden = $('cfgKey').type==='password';
    $('cfgKey').type = hidden ? 'text' : 'password';
    $('cfgShow').textContent = hidden ? 'Скрыть' : 'Показать';
  }
}, true);

async function checkUpdatesManual() {
  const btn = $('btnCheckUpd'), st = $('updStatus'), inst = $('btnInstallUpd');
  btn.disabled = true;
  st.textContent = 'Проверяю GitHub…';
  try {
    const r = await pywebview.api.check_update();
    if (!r.ok) { st.textContent = r.msg || 'Ошибка проверки'; return; }
    if (r.new) {
      st.textContent = `Доступна версия v${r.version}`;
      inst.dataset.url = r.auto ? r.url : r.page;
      inst.dataset.auto = r.auto ? '1' : '0';
      inst.classList.remove('hidden');
    } else {
      st.textContent = `Установлена актуальная версия v${r.version}`;
      inst.classList.add('hidden');
    }
  } catch (e) {
    st.textContent = 'Ошибка: ' + (e.message || e);
  } finally {
    btn.disabled = false;
  }
}

document.addEventListener('click', async e => {
  if (e.target.closest('#btnCheckUpd')) checkUpdatesManual();
  const inst = e.target.closest('#btnInstallUpd');
  if (inst && inst.dataset.url) {
    if (inst.dataset.auto === '1') {
      inst.disabled = true;
      $('updStatus').textContent = 'Скачиваю обновление…';
      const r = await pywebview.api.install_update(inst.dataset.url);
      if (!r.ok) { toast(r.msg || 'Ошибка установки'); inst.disabled = false; }
    } else {
      await pywebview.api.open_release(inst.dataset.url);
    }
  }
}, true);

