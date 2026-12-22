const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const size = b => { const u=['Б','КБ','МБ','ГБ','ТБ']; let i=0; while(b>=1024&&i<4){b/=1024;i++} return b.toFixed(i>2?1:0)+' '+u[i] };
const BADGE = {safe:['text-mint','кэш'], warn:['text-peach','проверьте'], system:['text-red-300','системная']};
function toast(t){ $('toast').textContent=t; $('toast').classList.remove('hidden'); setTimeout(()=>$('toast').classList.add('hidden'),3000) }

