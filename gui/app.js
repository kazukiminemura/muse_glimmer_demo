const $ = id => document.getElementById(id);
const currentNode = $('nodes').querySelector(location.port==='19301'?'a:nth-child(2)':'a:first-child');
currentNode?.setAttribute('aria-current','page');
currentNode?.removeAttribute('href');
const paths = {
  chat:'M4 4h16v13H9l-5 4z M8 9h8 M8 13h5',
  history:'M3 11a9 9 0 1 1 2 7 M3 5v6h6 M12 7v5l3 2',
  plus:'M12 4v16 M4 12h16', send:'M12 20V4 M5 11l7-7 7 7',
  full:'M4 9V4h5 M15 4h5v5 M20 15v5h-5 M9 20H4v-5',
  monitor:'M3 4h18v13H3z M12 17v3 M8 20h8',
  logs:'M3 5h18v14H3z M7 9l3 3-3 3 M13 15h4'
};
document.querySelectorAll('[data-icon]').forEach(el=>{
  el.innerHTML='<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="'+paths[el.dataset.icon]+'"/></svg>';
});
function connect(){
  const rfb=new RFB($('viewer'),'ws://'+location.host+'/live');
  rfb.viewOnly=true; rfb.scaleViewport=true; rfb.background='#171d29';
  rfb.addEventListener('connect',()=>{ $('live').textContent='LIVE'; $('live').className='on'; });
  rfb.addEventListener('disconnect',()=>{ $('live').textContent='再接続中'; $('live').className=''; setTimeout(connect,3000); });
}
connect();
$('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():$('screen').requestFullscreen();
const labels={running:'実行中',planning:'計画中',awaiting_input:'応答待ち',paused:'一時停止中',interrupted:'中断',succeeded:'完了',stopped:'停止済み',failed:'失敗',assessing:'検証中',created:'準備中'};
const actions={planner:'実行計画を作成',assessment:'結果を検証',navigate:'ページを開く',state:'画面の状態を確認',input:'テキストを入力',click:'クリック',content:'ページの内容を確認',screenshot:'画面を取得',type_text:'文字を入力',hotkey:'ショートカットを実行'};
function element(parent,tag,text,cls=''){
  const el=document.createElement(tag); el.className=cls; el.textContent=text; parent.append(el); return el;
}
let id=new URLSearchParams(location.search).get('task')||'', state={}, last='', sending=false;
const dialog=document.querySelector('dialog');
$('history').onclick=()=>{
  $('list').replaceChildren();
  for(const task of state.tasks||[]){
    const btn=element($('list'),'button',task.query.slice(0,110));
    element(btn,'div',task.id+' · '+(labels[task.status]||task.status),'tag');
    btn.onclick=()=>{id=task.id; dialog.close(); refresh();};
  }
  dialog.showModal();
};
$('close').onclick=()=>dialog.close();
$('new').onclick=()=>{id='new'; $('query').value=''; $('auto').checked=true; refresh(); $('query').focus();};
async function control(cmd,extra={}){
  if(sending)return;
  sending=true; $('alert').textContent='';
  $('submit').disabled=true;
  $('sendInfo').textContent='送信中…';
  try{
    const r=await fetch('/control',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({cmd,id,...extra})});
    if(!r.ok)throw Error(await r.text());
    id=(await r.json()).id;
    if(cmd==='run'){ if($('query').value===extra.query)$('query').value=''; $('auto').checked=true; }
    last=''; await refresh();
  }catch(e){$('alert').textContent=e.message;}
  finally{sending=false; refresh();}
}
$('routeLabel').hidden=location.port!=='19300';
$('route').onchange=()=>{
  $('auto').checked=true;
  $('auto').disabled=$('route').checked;
  refresh();
};
$('form').onsubmit=async e=>{
  e.preventDefault();
  if(sending||$('submit').disabled)return;
  const query=$('query').value;
  if(!$('route').checked)return control('run',{query,auto:$('auto').checked});
  sending=true;
  $('submit').disabled=true;
  try{
    const response=await fetch('/queue',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({query,target:0})});
    if(!response.ok)throw Error(await response.text());
    location.assign('/dual');
  }catch(error){
    sending=false;
    $('alert').textContent=error.message;
    refresh();
  }
};
$('query').onkeydown=e=>{if(!e.isComposing&&(e.ctrlKey||e.metaKey)&&e.key==='Enter'&&!$('submit').disabled)$('form').requestSubmit();};
$('stop').onclick=()=>control('stop');
$('pause').onclick=()=>control($('pause').textContent==='再開'?'resume':'pause');
function question(req){
  if(req.approvals?.length)return '次の操作を許可しますか？';
  if(!req.question.startsWith('Recovery required'))return req.question;
  const step=req.question.match(/Interrupted steps: ([^.]+)/)?.[1];
  return '操作結果を確認できなかったため、中断しました。'+(step?'対象の手順は「'+step+'」です。':'')+
    '\n\nライブ画面と実行ログで、前の処理が終了したことを確認してください。完了した操作、不明な点、次に許可する操作を入力すると、計画を立て直して再開します。操作には再度承認が必要です。結果が不明な操作は繰り返さないでください。';
}
function messages(task,status){
  const box=$('messages'); box.replaceChildren();
  if(task)element(box,'div',task.query,'msg me');
  const author=element(box,'div','','author'); element(author,'span','✦','avatar'); element(author,'span','Muse-Glimmer');
  if(!task && status!=='待機中'){element(box,'div',status,'msg');return;}
  if(!task){
    element(box,'div','VM で実行するタスクを入力してください。','msg');
    for(const q of ['デスクトップに表示されている内容を日本語で説明してください。','ブラウザで http://127.0.0.1:8765/ を開き、Test reference に DEMO-42 と入力して Confirm をクリックし、結果を報告してください。']){
      element(box,'button',q,'example').onclick=()=>{ $('query').value=q; $('query').focus(); };
    }
  }else{
    element(box,'div',task.final||status,'msg');
    for(const req of task.requests){
      element(box,'div',question(req),'msg');
      const respond=value=>control('respond',{request:req.id,value});
      if(req.approvals?.length){
        for(const item of req.approvals){
          element(box,'strong',item.tool+'  /  '+(actions[item.args?.command]||item.args?.command||item.profile));
          element(box,'pre',JSON.stringify(item.args,null,2));
        }
        const buttons=element(box,'div','','choices');
        element(buttons,'button','承認して続行','primary').onclick=()=>respond('approve');
        element(buttons,'button','拒否').onclick=()=>respond('deny');
      }else{
        const input=element(box,'input','','reply');input.placeholder='回答を入力';
        element(box,'button','回答して続行','primary').onclick=()=>input.value.trim()&&respond(input.value);
      }
    }
    if(task.requests.length)box.scrollTop=0;
  }
}
async function refresh(){
  const selected=id;
  try{
    const response=await fetch('/state?id='+encodeURIComponent(selected));
    if(!response.ok)throw Error('接続エラー');
    const data=await response.json();
    if(selected!==id)return;
    state=data;
    $('target').textContent=(data.target||'noca-lab')+'　/　Debian 12';
    const {task,metrics:m,busy,errors}=data;
    if(task)id=task.id;
    $('net').className=m.network||'';
    $('net').textContent=({online:'VM オンライン',offline:'外部接続失敗',unknown:'VM 接続不明'})[m.network]||'通信確認中';
    document.querySelector('i').className=m.online?'on':'';
    const host=m.inference_host||'';
    document.title=host?'NOCA Studio · '+host:'NOCA Studio';
    $('gpu').textContent=m.total?(host?host+'   ·   ':'')+'GPU '+m.load+'%   ·   VRAM '+(m.used/1024).toFixed(1)+' / '+(m.total/1024).toFixed(1)+' GB':'';
    $('gpu').title=(m.gpu||'')+'　NOCA 管理元 '+(m.manager||'');
    $('speed').textContent=m.online?(m.speed?m.speed.toFixed(1)+' tok/s':''):'モデル未接続';
    const s=task?.status, active=busy.includes(id);
    window.renderActivity?.(document.querySelector('.activity'),task,active);
    const status=active&&!s?'起動中':labels[s]||s||'待機中';
    $('status').textContent=status; $('status').className=s==='succeeded'?'done':active?'work':'';
    const automatic=$('route').checked;
    $('submit').disabled=sending||(!automatic&&(!!busy.length||!m.online));
    $('sendInfo').textContent=sending?'送信中…':automatic?'サーバー1：とサーバー2：で分割、通常は1台':!m.online?'モデルの接続を待っています':busy.length?'タスク実行中です。終了後に次の指示を送れます。':currentNode?.textContent+' に指示を送信';
    $('submit').textContent=!automatic&&busy.length?'実行中':'送信';
    const paused=['paused','interrupted'].includes(s);
    $('pause').textContent=paused?'再開':'一時停止';
    $('pause').disabled=paused?active:!['running','planning','assessing'].includes(s);
    $('stop').disabled=!task||['stopped','failed','succeeded'].includes(s);
    if(errors[id])$('alert').textContent=errors[id];
    else if($('alert').textContent==='サーバーに接続できません。')$('alert').textContent='';
    const key=JSON.stringify([id,status,task?.final,task?.requests]);
    if(key!==last){messages(task,status);last=key;}
    const log=$('log'), items=task?.log||[];
    if(log.dataset.key!==id+JSON.stringify(items)){
      log.dataset.key=id+JSON.stringify(items);log.replaceChildren();
      if(!items.length)element(log,'div',active?'エージェントを起動しています…':'実行するとここに操作が表示されます。','row');
      for(const [time,tool,action] of items){
        const row=element(log,'div','','row');
        element(row,'time',new Date(time).toLocaleTimeString('ja-JP',{hour12:false}));
        element(row,'span',tool,'tag'); element(row,'span',actions[action]||actions[tool]||action||tool);
      }
    }
  }catch(e){$('submit').disabled=true; $('alert').textContent='サーバーに接続できません。';}
}
refresh();setInterval(refresh,1000);
