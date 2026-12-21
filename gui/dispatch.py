"""Persistent FIFO on the manager. Never replay an ambiguous submission."""
import asyncio
import logging
import re
import secrets
import sqlite3
from pathlib import Path

from aiohttp import ClientSession, ClientTimeout, web

DB = Path(__file__).resolve().parents[1] / '.local/dispatch.sqlite3'
PORTS = (19300, 19301)
TERMINAL = {'succeeded', 'failed', 'stopped'}


HEADER = re.compile(
    r'^[ \t]*(?:#{1,4}[ \t]*)?(【)?[ \t]*(?:サーバー?[ \t]*([12１２])|([12１２])台目)'
    r'[ \t]*(?(1)(?:[:：]([^】\n]*))?】|[:：])[ \t]*', re.M)
COMMON = re.compile(r'^[ \t]*(?:【共通(?:条件)?】|共通(?:条件)?[:：])[ \t]*', re.M)


def route(query, target):
    if target:
        return [(target, query)]
    query = query.replace('\r\n', '\n')
    headers = list(HEADER.finditer(query))
    if not headers:
        return [(0, query)]
    prefix = query[:headers[0].start()].strip()
    roles = {}
    shared = ''
    for i, h in enumerate(headers):
        n = int(h[2] or h[3])
        body = query[h.end():headers[i+1].start() if i+1 < len(headers) else None].strip()
        if i == len(headers)-1:
            marker = COMMON.search(body)
            if marker:
                shared, body = body[marker.end():].strip(), body[:marker.start()].strip()
            elif len(headers) == 2:
                # The original two-role template ends with a separate shared paragraph.
                parts = re.split(r'\n[ \t]*\n', body, maxsplit=1)
                if len(parts) == 2:
                    body, shared = parts
        role = '\n'.join(filter(None, [(h[4] or '').strip(), body]))
        if not role or n in roles:
            raise ValueError('各サーバーの見出しは1回ずつ書き、担当内容を入力してください。')
        roles[n] = role
    jobs = []
    for n, role in roles.items():
        text = f'【{n}台目の担当】{role}'
        if prefix or shared:
            text += '\n【共通条件】\n' + '\n'.join(filter(None, [prefix, shared]))
        text += '\n自分のVMで上記の担当だけを実行してください。他のVMの操作や他の担当の代行はしないでください。'
        if len(text) > 8000:
            raise ValueError('共通条件と担当内容を短くしてください。')
        jobs.append((PORTS[n-1], text))
    return jobs


async def enqueue(request):
    if request.content_type != 'application/json':
        raise web.HTTPBadRequest()
    data = await request.json()
    if not isinstance(data, dict):
        raise web.HTTPBadRequest()
    query, target = data.get('query'), data.get('target')
    if not isinstance(query, str) or not 0 < len(query.strip()) <= 8000 or target not in (0, *PORTS):
        raise web.HTTPBadRequest(text='指示と割り当て先を確認してください')
    try:
        jobs = route(query.strip(), target)
    except ValueError as exc:
        raise web.HTTPBadRequest(text=str(exc))
    rows = [('web-' + secrets.token_hex(8), text, port) for port, text in jobs]
    db = request.app[conn]
    with db:
        db.execute('BEGIN')
        db.executemany("INSERT INTO jobs VALUES(?,?,?,NULL,'queued')", rows)
    return web.json_response({'id': rows[0][0], 'ids': [r[0] for r in rows]})


async def listing(request):
    rows = request.app[conn].execute("""SELECT * FROM jobs WHERE state NOT IN ('succeeded','failed','stopped')
        OR rowid IN (SELECT rowid FROM jobs ORDER BY rowid DESC LIMIT 10) ORDER BY rowid""")
    return web.json_response([dict(row) for row in rows])


async def cancel(request):
    result = request.app[conn].execute("DELETE FROM jobs WHERE id=? AND state='queued'", (request.match_info['tid'],))
    if not result.rowcount:
        raise web.HTTPConflict(text='すでに割り当てが始まっています')
    return web.Response(status=204)


async def assign(db, client, job, port):
    # Reserve before POST. A timeout may mean the worker already started the VM action.
    tid = job['id']
    if not db.execute("UPDATE jobs SET port=?,state='dispatching' WHERE id=? AND state='queued'", (port,tid)).rowcount:
        return
    base = f'http://127.0.0.1:{port}'
    async with client.post(base+'/control', headers={'Origin':base}, allow_redirects=False,
                           json={'cmd':'run','auto':True,'dispatch_id':tid,'query':job['query']}) as r:
        if r.status in (409,503):
            db.execute("UPDATE jobs SET port=NULL,state='queued' WHERE id=?", (tid,))
        elif r.status == 200 and (await r.json())['id'] == tid:
            db.execute("UPDATE jobs SET state='running' WHERE id=?", (tid,))
        else:
            db.execute("UPDATE jobs SET state='unknown' WHERE id=?", (tid,))


async def tick(db, client):
    last = db.execute("SELECT port FROM jobs WHERE port IS NOT NULL ORDER BY rowid DESC LIMIT 1").fetchone()
    ports = PORTS[::-1] if last and last[0] == PORTS[0] else PORTS
    for port in ports:
        active = db.execute("""SELECT id FROM jobs WHERE port=? AND state NOT IN
                             ('succeeded','failed','stopped') LIMIT 1""", (port,)).fetchone()
        if not active and not db.execute("SELECT 1 FROM jobs WHERE state='queued' AND target IN (0,?)", (port,)).fetchone():
            continue
        try:
            async with client.get(f'http://127.0.0.1:{port}/overview', allow_redirects=False) as res:
                if res.status != 200:
                    continue
                info = await res.json()
            task = info.get('task')
            if active:
                tid = active[0]
                if not task or task['id'] != tid:
                    async with client.get(f'http://127.0.0.1:{port}/state?id={tid}', allow_redirects=False) as r:
                        state = await r.json()
                    if tid in state['busy']:
                        continue
                    task = state['task']
                status = task['status'] if task else 'unknown'
                db.execute('UPDATE jobs SET state=? WHERE id=?', (status,tid))
                if status not in TERMINAL:
                    continue
            if not info['available']:
                continue
            job = db.execute("SELECT * FROM jobs WHERE state='queued' AND target IN (0,?) ORDER BY rowid LIMIT 1", (port,)).fetchone()
            if job:
                await assign(db,client,job,port)
        except (OSError, asyncio.TimeoutError, ValueError, KeyError):
            continue


conn = web.AppKey('queue', sqlite3.Connection)


async def lifecycle(app):
    db = sqlite3.connect(DB, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,query TEXT,target INTEGER,port INTEGER,state TEXT)')
    app[conn] = db

    async def run():
        async with ClientSession(timeout=ClientTimeout(total=4)) as client:
            while True:
                try:
                    await tick(db,client)
                except Exception:
                    logging.exception('Queue check failed')
                await asyncio.sleep(1)
    worker = asyncio.create_task(run())
    yield
    worker.cancel()
    await asyncio.gather(worker, return_exceptions=True)
    db.close()


def install(app):
    app.cleanup_ctx.append(lifecycle)
    app.router.add_get('/queue', listing)
    app.router.add_post('/queue', enqueue)
    app.router.add_delete('/queue/{tid}', cancel)
