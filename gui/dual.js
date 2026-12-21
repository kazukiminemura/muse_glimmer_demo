const labels={planning:'計画中',running:'実行中',assessing:'検証中',awaiting_input:'応答待ち',pausing:'一時停止処理中',paused:'一時停止中',interrupted:'中断',succeeded:'完了',failed:'失敗',stopped:'停止済み',created:'準備中'};
const actions={navigate:'ページを開く',state:'画面を確認',content:'ページの内容を確認',input:'文字を入力',click:'クリック',planner:'実行計画を作成',assessment:'結果を検証',screenshot:'画面を取得'};
function updateCount(){
  const n=document.querySelectorAll('.live.on').length;
  const count=document.querySelector('#count');
  count.textContent='ライブ '+n+' / 2';
  count.className=n===2?'on':'';
}
function monitor(i){
  const host='127.0.0.1:'+(19300+i);
  const base='http://'+host;
  const card=document.querySelector('template').content.firstElementChild.cloneNode(true);
  const el=sel=>card.querySelector(sel);
  document.querySelector('main').append(card);
  el('b').textContent=(i+1)+'台目';
  el('a').href=base+'/';
  function connect(){
    const rfb=new RFB(el('.canvas'),'ws://'+host+'/live');
    rfb.viewOnly=true;
    rfb.scaleViewport=true;
    rfb.background='#151d2b';
    rfb.addEventListener('connect',()=>{
      el('.cover').hidden=true;
      el('.live').classList.add('on');
      el('.live').textContent='LIVE';
      updateCount();
    });
    rfb.addEventListener('disconnect',()=>{
      el('.cover').hidden=false;
      el('.live').classList.remove('on');
      el('.live').textContent='再接続中';
      updateCount();
      setTimeout(connect,3000);
    });
  }
  let sending=false, current='', ready=false;
  function buttons(){
    for(const b of card.querySelectorAll('.pending button'))b.disabled=sending||!ready;
  }
  async function respond(id,request,value){
    if(sending||!ready||!value.trim())return;
    sending=true;buttons();
    el('.notice').textContent='送信中…';
    try{
      await post(base+'/dual-control',{cmd:'respond',port:19300+i,id,request,value});
      ready=false;
      el('.notice').textContent='';
      el('.pending').replaceChildren();
      current='';
    }catch(e){el('.notice').textContent=e.message;}
    finally{sending=false;buttons();}
  }
  function requests(t){
    const key=JSON.stringify([t?.id,t?.requests]);
    if(current===key)return;
    current=key;
    const box=el('.pending');
    box.replaceChildren();
    for(const req of t?.requests||[]){
      const title=document.createElement('strong'), controls=document.createElement('div');
      controls.className='controls';
      title.textContent=(i+1)+'台目 · '+(req.approvals?.length?'次の操作を許可しますか？':req.question);
      box.append(title);
      const add=(label,answer,cls)=>{
        const b=document.createElement('button');
        b.textContent=label;b.className=cls;
        b.onclick=()=>respond(t.id,req.id,answer());
        controls.append(b);
      };
      if(req.approvals?.length){
        for(const call of req.approvals){
          const pre=document.createElement('pre');
          pre.textContent=call.tool+' / '+(actions[call.args?.command]||call.args?.command||call.profile||'')+'\n'+JSON.stringify(call.args,null,2);
          box.append(pre);
        }
        add('承認して続行',()=> 'approve','approve');
        add('拒否',()=> 'deny','deny');
      }else{
        const input=document.createElement('textarea');
        input.placeholder='回答を入力';
        controls.append(input);
        add('回答して続行',()=>input.value,'reply');
      }
      box.append(controls);
    }
  }
  async function refresh(){
    try{
      const response=await fetch(base+'/overview',{signal:AbortSignal.timeout(4000)});
      if(!response.ok)throw Error();
      const {metrics:m,task:t,busy,error}=await response.json();
      if(i===1&&t&&!t.activity){
        try{
          const trace=await fetch('/remote-activity?id='+encodeURIComponent(t.id),{signal:AbortSignal.timeout(2000)});
          if(trace.ok)t.activity=await trace.json();
        }catch{}
      }
      renderActivity(el('.activity'),t,busy);
      ready=!busy&&m.online;
      if(!sending)requests(t);
      buttons();
      el('.answer').textContent=t?.final||'';
      el('.host').textContent=m.inference_host;
      el('.model').textContent=m.online?'推論オンライン':'モデル未接続';
      el('.model').classList.toggle('bad',!m.online);
      el('.net').textContent=({online:'VM オンライン',offline:'外部接続失敗'})[m.network]||'通信確認中';
      el('.net').classList.toggle('bad',m.network!=='online');
      el('.gpu').textContent=m.total?'GPU '+m.load+'%　VRAM '+(m.used/1024).toFixed(1)+' / '+(m.total/1024).toFixed(1)+' GB':'GPU 情報なし';
      const s=t?.status;
      el('h2').textContent=busy?'実行中の指示':'直近の指示';
      el('.status').textContent=error?'実行エラー':busy&&s!=='planning'?'実行中':labels[s]||s||'待機中';
      el('.status').className='status '+(error||s==='failed'?'bad':busy?'work':s==='succeeded'?'ok':s==='awaiting_input'?'wait':'');
      el('p').textContent=t?.query||'まだ指示はありません';
      el('ol').replaceChildren(...(t?.log||[]).map(([date,tool,action])=>{
        const item=document.createElement('li'),time=document.createElement('time');
        time.textContent=new Date(date).toLocaleTimeString('ja-JP',{hour12:false});
        time.title=new Date(date).toLocaleString('ja-JP');
        item.append(time,actions[action||tool]||action||tool);
        return item;
      }));
    }catch{
      ready=false;buttons();
      el('.status').className='status bad';
      el('.status').textContent='情報の取得を再試行中';
      for(const sel of ['.model','.gpu','.net','p','ol'])el(sel).replaceChildren();
    }finally{setTimeout(refresh,1500)}
  }
  connect();
  refresh();
}
monitor(0);
monitor(1);
async function post(url,data){
  const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data),signal:AbortSignal.timeout(10000)});
  if(!r.ok)throw Error(await r.text());
  return r.json();
}
const form=document.querySelector('#dispatch'),feedback=document.querySelector('#feedback');
const input=form.querySelector('textarea'),submit=form.querySelector('button');
let lastJobs='';
form.onsubmit=async e=>{
  e.preventDefault();
  const query=input.value.trim();
  if(!query||submit.disabled)return;
  submit.disabled=true;
  try{
    const {ids}=await post('/queue',{query,target:Number(form.querySelector('select').value)});
    if(input.value.trim()===query)input.value='';
    feedback.textContent=ids?.length===2?'2件に分割し、1台目と2台目にそれぞれ登録しました。':'受け付けました。下の一覧で割り当て先と進行状況を確認できます。';
    feedback.className='';
    input.focus();
    await listJobs();
  }catch(err){feedback.className='bad';feedback.textContent='受付状況を確認してください。 '+err.message;}
  finally{submit.disabled=false;}
};
input.onkeydown=e=>{
  if(!e.isComposing&&(e.ctrlKey||e.metaKey)&&e.key==='Enter'){e.preventDefault();form.requestSubmit();}
};
async function listJobs(){
  try{
    const r=await fetch('/queue',{signal:AbortSignal.timeout(4000)});
    if(!r.ok)throw Error();
    const jobs=await r.json();
    const key=JSON.stringify(jobs);
    if(key===lastJobs)return;
    lastJobs=key;
    const box=document.querySelector('#jobs');
    box.replaceChildren();
    const active=jobs.filter(j=>!['stopped','failed','succeeded'].includes(j.state));
    const done=jobs.filter(j=>!active.includes(j)).reverse().slice(0,3);
    for(const j of [...active,...done]){
      const row=document.createElement('div'),q=document.createElement('span'),status=document.createElement('b');
      row.className='job';row.dataset.id=j.id;
      q.textContent=j.query;q.title=j.query;
      status.textContent=({queued:'順番待ち',dispatching:'割り当て中',unknown:'実行状況を要確認'})[j.state]||labels[j.state]||j.state;
      row.append(status,q);
      if(j.port){
        const a=document.createElement('a');
        a.href='http://127.0.0.1:'+j.port+'/?task='+j.id;
        a.textContent=(j.port-19299)+'台目 ↗';a.target='_blank';a.rel='noopener';
        row.append(a);
      }else{
        const cancel=document.createElement('button');
        cancel.textContent='待機を取消'+(j.target?'（'+(j.target-19299)+'台目）':'');
        cancel.onclick=async()=>{
          const result=await fetch('/queue/'+j.id,{method:'DELETE'});
          if(!result.ok)feedback.textContent=await result.text();
          await listJobs();
        };
        row.append(cancel);
      }
      box.append(row);
    }
  }catch{feedback.textContent='割り当て状況を取得できません。再接続中です。';}
}
listJobs();setInterval(listJobs,1500);
