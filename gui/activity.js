function renderActivity(box,task,busy){
  const data=task?.activity;
  const calls=data?.terminal||[];
  const planning=task?.status==='planning';
  const key=JSON.stringify([task?.id,task?.status,busy,data]);
  if(box._key===key)return;
  box._key=key;
  box.replaceChildren();
  box.hidden=!calls.length&&!planning&&!data?.failures;
  if(box.hidden)return;
  const label=document.createElement('div');
  label.className='phase';
  if(planning){
    label.textContent='実行計画を作成中'+(data?.attempts?'（'+data.attempts+'回目）':'')+
      (data?.failures?'　計画の検証エラー '+data.failures+'回':'')+
      (calls.length?'':'　端末操作はまだありません');
  }else if(!calls.length){
    label.textContent='計画の検証エラー '+data.failures+'回　端末操作の記録はありません';
  }else{
    label.textContent='VM 端末・ファイル操作　直近 '+calls.length+'件';
  }
  box.append(label);
  for(const [i,call] of calls.entries()){
    const details=document.createElement('details');
    const summary=document.createElement('summary');
    const pre=document.createElement('pre');
    const title=({write_file:'ファイル書き込み',read_file:'ファイル読み込み',run:'コマンド',run_async:'非同期コマンド'})[call.command]||call.command;
    summary.textContent=new Date(call.time).toLocaleTimeString('ja-JP',{hour12:false})+'　'+title+
      (call.output===null?(busy?'　結果待ち':'　結果未確認'):'');
    pre.textContent=call.source+(call.output?'\n\n'+call.output:'');
    details.open=i===0;
    details.append(summary,pre);
    box.append(details);
  }
}
