"""Orbit Pop — two isolated browser clients, one authoritative match."""
import asyncio
import json
import random
import secrets
import time
from pathlib import Path

from aiohttp import web, WSMsgType

ROOT = Path(__file__).parent
W, H, TURNS = 7, 12, 44
PERIOD = .7
ORIGIN = 'http://127.0.0.1:19440'


def neighbors(x, y):
    return ((x-1,y),(x+1,y),(x,y-1),(x,y+1))


def place(board, pair, move):
    """Columns grow upwards. Resolve connected groups, then apply gravity."""
    x, rot = move
    cells = [(x,pair[0]), (x+(rot == 1)-(rot == 3),pair[1])]
    if rot == 2:
        cells.reverse()
    for col, color in cells:
        board[col].append(color)
    waves = []
    while True:
        seen, hits = set(), set()
        for x,col in enumerate(board):
            for y,color in enumerate(col):
                if not color or (x,y) in seen:
                    continue
                group, todo = set(), [(x,y)]
                while todo:
                    a,b = todo.pop()
                    if (a,b) in group or not (0 <= a < W and 0 <= b < len(board[a])) or board[a][b] != color:
                        continue
                    group.add((a,b))
                    todo.extend(neighbors(a,b))
                seen.update(group)
                if len(group) >= 4:
                    hits.update(group)
        if not hits:
            return waves
        waves.append([(a,b,board[a][b]) for a,b in hits])
        rubble = {(x,y) for a,b in hits for x,y in neighbors(a,b)
                  if 0 <= x < W and 0 <= y < len(board[x]) and board[x][y] == 0}
        for x,y in sorted(hits | rubble,reverse=True):
            board[x].pop(y)


class Match:
    def __init__(self):
        self.clients = {}
        self.number = 0
        self.reset()

    def reset(self):
        self.number += 1
        self.seed = secrets.randbits(32)
        self.rng = random.Random(self.seed)
        self.pairs = [[self.rng.randint(1,4) for _ in range(2)] for _ in range(TURNS+4)]
        initial = [[(x*3+1)%4+1, (x+2)%4+1] for x in range(W)]
        self.players = [dict(board=[c[:] for c in initial],score=0,chain=0,attack=0,
                             waves=[],move=[3,0],sent=0,inputs=0) for _ in range(2)]
        self.turn = 0
        self.phase = 'waiting'
        self.winner = None
        self.until = 0
        self.history = []
        self.run_id = secrets.token_hex(6)
        self.received = set()

    def present(self):
        return [i in self.clients.values() for i in range(2)]

    def packet(self):
        return dict(players=self.players,turn=self.turn,limit=TURNS,number=self.number,
                    phase=self.phase,winner=self.winner,online=self.present(),seed=self.seed,
                    locked=[i in self.received for i in range(2)],run_id=self.run_id,last=self.history[-1] if self.history else None,pair=self.pairs[self.turn:self.turn+3],
                    remaining=max(0,self.until-time.monotonic()),period=PERIOD)

    async def broadcast(self):
        data = json.dumps(self.packet(),separators=(',',':'))
        await asyncio.gather(*(ws.send_str(data) for ws in list(self.clients)),return_exceptions=True)

    def finish_turn(self):
        assert self.received == {0,1}
        self.history.append([p['move'][:] for p in self.players])
        outgoing = []
        for i,p in enumerate(self.players):
            if i in self.received:
                p['inputs'] += 1
            waves = place(p['board'],self.pairs[self.turn],p['move'])
            p['waves'] = waves
            p['chain'] = len(waves)
            p['score'] += sum(25*len(w)*(k+1) for k,w in enumerate(waves))
            outgoing.append(sum(len(w)-3+2*k for k,w in enumerate(waves)))
        for i,p in enumerate(self.players):
            n = min(W,max(0,outgoing[i]-outgoing[1-i]))
            p['sent'] += n
            p['attack'] = n
            for x in self.rng.sample(range(W),n):
                self.players[1-i]['board'][x].append(0)
            p['move'] = [3,0]
        self.turn += 1
        self.received.clear()
        dead = [max(map(len,p['board']))>H for p in self.players]
        if any(dead) or self.turn == TURNS:
            a,b = self.players
            self.winner = (int(dead[0]) if dead[0]!=dead[1] else
                           -1 if a['score']==b['score'] else int(b['score']>a['score']))
            self.phase = 'done'
            print('RESULT',self.number,self.seed,self.winner,[(p['score'],p['inputs'],p['sent']) for p in self.players],flush=True)

    def handle(self,ws,msg):
        cmd = msg.get('cmd')
        i = msg.get('side')
        if cmd == 'again' and self.phase=='done' and msg.get('number')==self.number:
            self.reset()
            return True
        if type(i)!=int or i not in (0,1):
            return False
        if self.phase!='play' or msg.get('turn')!=self.turn or msg.get('number')!=self.number:
            return False
        if cmd!='confirm' or self.clients.get(ws)!=i or i in self.received:
            return False
        x,r = msg.get('x'),msg.get('r')
        if type(x)!=int or type(r)!=int or not 0<=r<4 or not 0<=x<W or not 0<=x+(r==1)-(r==3)<W:
            return False
        self.players[i]['move']=[x,r]
        self.received.add(i)
        if len(self.received)==2:
            self.phase='fall'
            self.until=time.monotonic()+PERIOD
        return True

    async def loop(self):
        while True:
            await asyncio.sleep(.05)
            now=time.monotonic()
            if self.phase=='done':
                continue
            if self.phase=='fall' and now>=self.until:
                self.finish_turn()
                if self.phase!='done':
                    self.phase='play'
            elif self.phase=='fall':
                continue
            elif not all(self.present()):
                if self.phase=='waiting':
                    continue
                self.phase='waiting'
            elif self.phase=='waiting':
                self.phase='countdown'
                self.until=now+3
            elif self.phase=='countdown' and now>=self.until:
                self.phase='play'
            else:
                continue
            await self.broadcast()


match=Match()


async def socket(request):
    if request.headers.get('Origin')!=ORIGIN:
        raise web.HTTPForbidden()
    if request.query.get('mode')!='vision':
        raise web.HTTPConflict()
    seat={'1':0,'2':1}.get(request.query.get('seat'))
    ws=web.WebSocketResponse(heartbeat=15,max_msg_size=1024)
    await ws.prepare(request)
    if seat is not None and seat in match.clients.values():
        seat=None
    match.clients[ws]=seat
    await ws.send_json({'seat':seat})
    await match.broadcast()
    try:
        async for message in ws:
            if message.type!=WSMsgType.TEXT:
                break
            data=json.loads(message.data)
            if isinstance(data,dict) and match.handle(ws,data):
                await match.broadcast()
    finally:
        match.clients.pop(ws,None)
        await match.broadcast()
    return ws


async def lifecycle(app):
    task=asyncio.create_task(match.loop())
    driver=await asyncio.create_subprocess_exec(str(ROOT.parent/'.local/NOCA/agent/.venv/bin/python'),'-u',str(ROOT/'vision.py'))
    yield
    if driver.returncode is None:
        driver.terminate()
        await driver.wait()
    task.cancel()
    await asyncio.gather(task,return_exceptions=True)


@web.middleware
async def local(request,handler):
    if request.host!='127.0.0.1:19440':
        raise web.HTTPForbidden()
    return await handler(request)


app=web.Application(middlewares=[local])
app.cleanup_ctx.append(lifecycle)
app.router.add_get('/ws',socket)
for filename in ('index.html','game.js','style.css'):
    async def asset(request,name=filename):
        return web.FileResponse(ROOT/name,headers={'Cache-Control':'no-store','X-Frame-Options':'DENY',
            'Content-Security-Policy':"default-src 'self'; connect-src 'self' ws://127.0.0.1:19440"})
    app.router.add_get('/' if filename=='index.html' else '/'+filename,asset)
async def status(request):
    return web.json_response(dict(match.packet(),history=match.history))
app.router.add_get('/status',status)
if __name__=='__main__':
    web.run_app(app,host='127.0.0.1',port=19440,access_log=None)
