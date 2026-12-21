'use strict';
const $=s=>document.querySelector(s), sides=[$('#p0'),$('#p1')];
const colors=['#77839d','#50efd1','#ff708c','#ffce56','#ac91ff'];
const query=new URLSearchParams(location.search), wanted=query.get('seat')||'';
let ws,seat=null,state,deadline=0,dir=null;
function send(data){if(ws.readyState===1)ws.send(JSON.stringify(data))}
function coords(x,r){return r===1?x+1:r===3?x-1:x}
function cells(b,pair,x,r){
  const y=coords(x,r);
  return [[x,b[x].length+(r===2?1:0),pair[0]],[y,b[y].length+(r===0?1:0),pair[1]]];
}
for(const [i,node] of sides.entries()){
  node.append($('template').content.cloneNode(true));
  node.querySelector('.badge').textContent='0'+(i+1);
  node.querySelector('b').textContent=i?'NOVA':'AQUA';
}
function connect(){
  ws=new WebSocket('ws://'+location.host+'/ws?mode=vision&seat='+encodeURIComponent(wanted));
  ws.onclose=()=>{
    dir=null;
    $('#connection').textContent='再接続中';setTimeout(connect,1700);
  };
  ws.onmessage=e=>{
    const s=JSON.parse(e.data);
    if('seat' in s){seat=s.seat;return}
    if(!state||state.turn!==s.turn||state.number!==s.number||s.phase!=='play')dir=null;
    state=s;deadline=performance.now()+s.remaining*1000;
    $('#role').textContent=seat===null?'観戦モード　/　SPECTATOR':'サーバー '+(seat+1)+'　/　'+(seat?'NOVA':'AQUA');
    $('#connection').textContent='●　'+s.online.filter(Boolean).length+' / 2　ONLINE';
    $('#num').textContent=String(s.number).padStart(2,'0');
    $('#turn').textContent='TURN '+String(Math.min(s.turn+(s.phase==='done'?0:1),s.limit)).padStart(2,'0')+' / '+s.limit;
    $('#again').hidden=s.phase!=='done';
    $('#phase').textContent=({waiting:'接続待ち',countdown:'準備中',play:'AI 思考中',fall:'同時に落下',done:s.winner<0?'引き分け':(s.winner?'NOVA':'AQUA')+' 勝利'})[s.phase];
    for(const [i,p] of s.players.entries()){
      const get=q=>sides[i].querySelector(q);
      get('strong').textContent=String(p.score).padStart(4,'0');
      get('small').textContent='SERVER '+(i+1)+' / '+(!s.online[i]?'OFFLINE':'MUSE-GLIMMER 30B');
      get('.tops').replaceChildren(...p.board.map((col,x)=>{
        const cell=document.createElement('span');
        cell.textContent=String(col.length)+('X'+'MRYV')[col.at(-1)??0];
        cell.className='c'+(col.at(-1)??0);
        return cell;
      }));
      get('.attack').textContent='送った障害物　'+p.sent;
      const move=s.last?.[i];
      get('.switch').textContent=s.locked[i]?'入力確定 ✓':move?'前の手　'+(move[0]+1)+' 列 '+'↑→↓←'[move[1]]:'画面認識';
      get('.switch').classList.toggle('locked',s.locked[i]);
    }
  };
}
$('#again').onclick=()=>send({cmd:'again',number:state.number});
window.addEventListener('keydown',e=>{
  if(!e.isTrusted||e.repeat||seat===null||state?.phase!=='play'||state.locked[seat])return;
  const k=e.key.toLowerCase();
  if(['u','r','d','l'].includes(k)){dir='urdl'.indexOf(k);return}
  if(dir===null||!/[1-7]/.test(k)||k.length!==1)return;
  const x=Number(k)-1;
  if(coords(x,dir)<0||coords(x,dir)>=7)return;
  send({cmd:'confirm',number:state.number,side:seat,turn:state.turn,x,r:dir});
  dir=null;
});
function orb(g,x,y,c,r=34){
  g.save();g.translate(x,y);g.scale(r/34,r/34);
  const grad=g.createRadialGradient(-10,-16,1,1,4,38);
  grad.addColorStop(0,c?'#fffdf2':'#a9b9d7');grad.addColorStop(.4,colors[c]);grad.addColorStop(.82,colors[c]);grad.addColorStop(1,c?['','#147d88','#af365b','#f4862d','#6344be'][c]:'#3a465e');
  g.fillStyle=grad;g.beginPath();
  if(c===0)g.roundRect(-32,-32,64,64,12);else g.arc(0,0,34,0,Math.PI*2);
  g.fill();g.strokeStyle='#ffffff42';g.lineWidth=2;g.stroke();
  g.fillStyle='#172036';
  for(const dx of [-10,10]){
    g.beginPath();g.ellipse(dx,3,3.4,c===3?3:6,0,0,Math.PI*2);g.fill();
  }
  g.beginPath();g.strokeStyle='#172036';g.lineWidth=3;g.lineCap='round';
  if(c===0){g.moveTo(-7,16);g.lineTo(7,16)}
  else {g.moveTo(-6,13);g.quadraticCurveTo(0,c===2?24:18,6,13)}
  g.stroke();g.restore();
}
function render(now){
  requestAnimationFrame(render);
  if(!state)return;
  const s=state,left=Math.max(0,(deadline-now)/1000),t=Math.min(1,Math.max(0,1-left/s.period));
  $('#progress').style.transform='scaleX('+(s.turn/s.limit)+')';
  const next=$('#next').getContext('2d');next.clearRect(0,0,300,140);
  s.pair[0].forEach((c,k)=>{
    orb(next,91+k*118,51,c,44);
    next.font='bold 30px monospace';next.fillStyle=colors[c];next.textAlign='center';
    next.fillText(' MRYV'[c],91+k*118,130);
  });
  for(const [i,p] of s.players.entries()){
    const g=sides[i].querySelector('canvas').getContext('2d');
    g.fillStyle='#0a1126';g.fillRect(0,0,560,960);
    for(let x=0;x<7;x++){
      if(x%2===0){g.fillStyle='#ffffff04';g.fillRect(80*x,0,80,960)}
      for(let y=0;y<12;y++){
        g.fillStyle='#344363';g.beginPath();g.arc(x*80+40,920-y*80,2.3,0,7);g.fill();
      }
      p.board[x].forEach((c,h)=>orb(g,40+80*x,920-h*80,c));
    }
    if(s.phase==='play'||s.phase==='fall'){
      if(s.phase==='play'){
        g.font='bold 36px monospace';g.textAlign='center';g.fillStyle='#e6eeff';
        for(let a=0;a<7;a++)g.fillText(a+1,40+a*80,44);
      }
      const [x,r]=p.move,targets=cells(p.board,s.pair[0],x,r);
      const fall=s.phase==='play'?0:Math.min(1,Math.max(0,(t-.08)/.83))**1.6;
      if(s.phase==='fall'||s.locked[i])for(const [a,h,c] of targets){
        const px=40+80*a,py=920-h*80;
        g.beginPath();g.arc(px,py,32,0,7);g.strokeStyle=colors[c]+'88';g.lineWidth=3;g.stroke();
        const start=(r===0||r===2)?(h===p.board[a].length?114:40):48;
        orb(g,px,start+(py-start)*fall,c);
      }
      if(t<.42){
        g.save();g.globalAlpha=1-t/.42;
        for(const wave of p.waves)for(const [a,h,c] of wave){
          g.strokeStyle=colors[c];g.lineWidth=5;g.beginPath();g.arc(a*80+40,920-h*80,30+t*90,0,7);g.stroke();
        }
        g.restore();
      }
    }
    const m=sides[i].querySelector('.message');
    let msg='';
    if(s.phase==='done')msg=s.winner===-1?'DRAW':s.winner===i?'WINNER':'FINISH';
    if(s.phase==='countdown')msg=String(Math.ceil(left)||1);
    if(s.phase==='fall'&&p.chain&&t<.42)msg=p.chain>1?p.chain+' CHAIN!':'POP!';
    if(m.textContent!==msg)m.textContent=msg;
    m.hidden=!msg;
  }
}
connect();requestAnimationFrame(render);
