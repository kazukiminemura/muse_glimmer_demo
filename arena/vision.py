import asyncio,base64,json,fcntl
from pathlib import Path
from noca_agent.config import load_settings
from noca_agent.clients import ServiceClients
from noca_agent.interaction_models import Action
from pydantic import TypeAdapter
import httpx

ROOT=Path(__file__).resolve().parents[1]
def client(i):
    vm=ROOT/'.local'/('vm' if not i else 'remotes/intel@localhost-2222')
    env={'NOCA_AGENT_SERVICES__'+k:v for k,v in dict(BASE_HOST='127.0.0.1',COMPUTER_USE_PORT=str(19023+100*i),CA_FILE=str(vm/'server.pem'),AUTH_TOKEN=(vm/'token').read_text().strip()).items()}
    return ServiceClients(load_settings(ROOT/'agent.toml',environ=env))

async def observe(c):
    roots=(await c.interaction.accessibility('roots'))['data']['roots']
    root=next((r for r in roots if r['kind']=='window' and r['focused'] and r.get('title','').startswith('Orbit Pop ·') and r.get('app_name')=='Chromium'),None)
    if not root:
        raise RuntimeError('Orbit Pop is not focused in the guest')
    return (await c.interaction.computer(root_id=root['root_id']))['data']['state']

async def press(c,state,keys):
    actions=[TypeAdapter(Action).validate_python({'action':'key_press','target':{'focused':True},'key':k}) for k in keys]
    return (await c.interaction.computer_action(state['header']['state_id'],actions))['data']

BASE='http://127.0.0.1:19440'
MOVES=[r+str(x) for r in 'URDL' for x in range(1,8) if (r,x) not in [('R',7),('L',1)]]
SCHEMA={'type':'object','properties':{
    'colors':{'type':'string','enum':[a+b for a in 'MRYV' for b in 'MRYV']},
    'move':{'type':'string','enum':MOVES}},
    'required':['colors','move'],'additionalProperties':False}

async def decide(http,i,screenshot):
    side=('LEFT, AQUA','RIGHT, NOVA')[i]
    prompt=f"""Play Orbit Pop. You control the {side} board ONLY. The screenshot is your only game input.
Read the two letters immediately beneath the two orbs under NOW, from left to right (M mint, R pink, Y yellow, V purple). Return these in colors.
Below YOUR grid there are seven labels. Each digit is column HEIGHT, followed by TOP color (X means rock or empty). Read them in order. Choose among LOW columns with a matching top; avoid placing on high stacks. Pick the best placement to connect groups of at least four identical colors orthogonally, clearing them. Gray rocks are obstacles. Keep stacks low; avoid tall columns. Match the bottom piece to top colors, combine clusters and plan chains.
Columns 1-7 left to right. Move is one direction and one column for the FIRST orb. U means first orb lands under second. D means first above second. R means second lands in next column to right, L to left. Horizontal orbs fall independently. Inspect the actual heights and colors before choosing. Output the NOW letters, a space, seven height+color labels for your grid from left to right separated by spaces, a space, then the chosen move. Do not default to center. Prioritize survival and then scoring."""
    base=f'http://127.0.0.1:{18930+i}'
    body=dict(model='muse-glimmer',messages=[dict(role='user',content=[
        dict(type='image_url',image_url={'url':'data:image/png;base64,'+screenshot}),dict(type='text',text=prompt)]),
        dict(role='assistant',content='Answer: ')],continue_final_message='content',add_generation_prompt=False,
        temperature=.53,max_tokens=55,grammar='root ::= [MRYV] [MRYV] (" " ([0-9] | "1" [0-3]) [MRYVX]){7} " " ('+' | '.join(json.dumps(m) for m in MOVES)+')')
    resp=await http.post(base+'/v1/chat/completions',json=body)
    resp.raise_for_status()
    payload=resp.json()
    text=payload['choices'][0]['message']['content'].removeprefix('Answer:').strip()
    result=dict(colors=text[:2],move=text[-2:])
    if result.get('move') not in MOVES or result.get('colors') not in SCHEMA['properties']['colors']['enum']:
        raise ValueError('invalid response')
    return dict(move=result['move'],colors=result['colors'],labels=text.split()[1:-1],tokens=payload['usage']['prompt_tokens'],generated=payload['usage']['completion_tokens'],model_port=18930+i)

async def reload_game(i):
    async with client(i) as c:
        s=await observe(c)
        r=await press(c,s,['f5'])
        print('reload',i+1,r['results'][0]['execution']['status'])

async def snapshot(http):
    response=await http.get(BASE+'/status')
    response.raise_for_status()
    return response.json()

async def think(c,http,i,folder,turn):
    s=await observe(c)
    raw=base64.b64decode(s['screenshot'])
    (folder/f'{turn+1:02d}-{i+1}.png').write_bytes(raw)
    answer=await decide(http,i,s['screenshot'])
    answer['seat']=i+1
    answer['observation']=s['header']['state_id']
    return answer

async def play(c,answer):
    keys=answer['move'].lower()
    state=await observe(c)
    event=await press(c,state,keys)
    answer['transaction']=event['transaction_id']
    answer['dispatched']=[a['execution']['status'] for a in event['results']]
    if answer['dispatched']!=['dispatched','dispatched']:
        raise RuntimeError('NOCA key delivery incomplete')

async def run():
    async with client(0) as a,client(1) as b,httpx.AsyncClient(timeout=50,trust_env=False) as http:
        clients=[a,b]
        while True:
            await asyncio.sleep(.18)
            status=await snapshot(http)
            if status['phase']!='play' or not all(status['online']):
                continue
            turn=status['turn']
            folder=ROOT/'.local/orbit'/status['run_id']
            folder.mkdir(parents=True,exist_ok=True)
            pending=[i for i in range(2) if not status['locked'][i]]
            # Capture after the previous animation. No numeric game state goes to decide().
            await asyncio.sleep(.24)
            results=await asyncio.gather(*(think(clients[i],http,i,folder,turn) for i in pending))
            check=await snapshot(http)
            if (check['run_id'],check['turn'],check['phase'],check['locked']) != (status['run_id'],turn,'play',status['locked']):
                raise RuntimeError('Match changed during inference')
            await asyncio.gather(*(play(clients[i],r) for i,r in zip(pending,results)))
            await asyncio.sleep(.2)
            confirmed=await snapshot(http)
            actual=confirmed['history'][turn] if confirmed['turn']>turn else [p['move'] for p in confirmed['players']]
            for i,r in zip(pending,results):
                r['accepted']='URDL'[actual[i][1]]+str(actual[i][0]+1)
                if r['accepted']!=r['move'] or (confirmed['turn']==turn and not confirmed['locked'][i]):
                    raise RuntimeError('Move was not confirmed. Check browser focus before resuming.')
            # Compare the colors after the move only, for the match report.
            record=dict(turn=turn+1,actual_colors=''.join(' MRYV'[c] for c in status['pair'][0]),answers=results)
            with (folder/'actions.jsonl').open('a') as out:
                print(json.dumps(record),file=out)
            print(status['run_id'],turn+1,record['actual_colors'],[(r['colors'],r['move'],r['accepted']) for r in results],flush=True)

if __name__=='__main__':
    with (ROOT/'.local/orbit.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        asyncio.run(run())
