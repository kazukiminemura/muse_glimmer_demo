"""Local NOCA operator console. No shell command or forwarding target comes from HTTP."""
import asyncio
import json
import os
import re
import shlex
import secrets
import socket
import sqlite3
from contextlib import closing
from activity import activity
from pathlib import Path

from aiohttp import ClientSession, ClientError, WSMsgType, web

ROOT = Path(__file__).resolve().parent.parent
REMOTE = os.getenv('NOCA_REMOTE')
PORT = 19301 if REMOTE else 19300
REMOTE_GPU = REMOTE and os.getenv('NOCA_REMOTE_GPU') == '1'
MODEL_PORT = 18931 if REMOTE_GPU else 18930
VM_DIR = Path(os.environ['NOCA_VM_DIR']) if REMOTE else ROOT / '.local/vm'
DB = VM_DIR / 'tasks/tasks.sqlite3'
GUI = ROOT / 'gui'
HOST = f'127.0.0.1:{PORT}'


BRIDGE = os.getenv('NOCA_BRIDGE') == '1'


def host_command(command):
    if BRIDGE:
        return ['./vm/link', command]
    return ['ssh', '-T', '-S', os.environ['NOCA_SSH_SOCKET'], '-p', os.environ['NOCA_REMOTE_PORT'],
            '-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ForwardAgent=no',
            '-o', 'ConnectTimeout=6', REMOTE, command]


def guest_command(arg):
    if not REMOTE:
        return ['./vm/ssh', arg]
    if BRIDGE:
        return host_command('live' if arg == '--vnc' else 'network')
    return host_command('cd ~/noca-lab && exec ./vm/ssh ' + shlex.quote(arg))



running = {}
errors = {}
metrics = {'inference_host': os.environ['NOCA_REMOTE_LABEL'] if REMOTE_GPU else socket.gethostname(),
           'manager': socket.gethostname()}
lock = asyncio.Lock()


@web.middleware
async def local(request, handler):
    if request.host != HOST or request.headers.get('Sec-Fetch-Site') == 'cross-site':
        raise web.HTTPForbidden()
    monitor_origin = 'http://127.0.0.1:19300'
    origin = request.headers.get('Origin')
    dual = request.path == '/dual-control'
    if dual and origin != monitor_origin:
        raise web.HTTPForbidden()
    if not dual and (request.method != 'GET' or request.path == '/live'):
        if origin != 'http://' + HOST and not (request.path == '/live' and origin == monitor_origin):
            raise web.HTTPForbidden()
    if dual and request.method == 'OPTIONS':
        response = web.Response(status=204, headers={'Access-Control-Allow-Methods': 'POST',
                                                    'Access-Control-Allow-Headers': 'Content-Type'})
    else:
        try:
            response = await handler(request)
        except web.HTTPException as exc:
            if not dual:
                raise
            response = web.Response(status=exc.status, text=exc.text)
    if (dual or request.path == '/overview') and origin == monitor_origin:
        response.headers['Access-Control-Allow-Origin'] = monitor_origin
    peer = ' http://127.0.0.1:19301 ws://127.0.0.1:19301' if request.path == '/dual' else ''
    response.headers.update({'Cache-Control': 'no-store', 'X-Frame-Options': 'DENY',
                             'Content-Security-Policy': f"default-src 'self'; connect-src 'self' ws://{HOST}{peer}; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; frame-ancestors 'none'"})
    return response


async def live(request):
    ws = web.WebSocketResponse(protocols=('binary',), heartbeat=20)
    await ws.prepare(request)
    proc = await asyncio.create_subprocess_exec(*guest_command('--vnc'), stdin=-1, stdout=-1)

    async def receive():
        async for message in ws:
            if message.type == WSMsgType.BINARY:
                proc.stdin.write(message.data)
                await proc.stdin.drain()

    async def send():
        while chunk := await proc.stdout.read(65536):
            await ws.send_bytes(chunk)

    pipes = [asyncio.create_task(f()) for f in (receive, send)]
    try:
        await asyncio.wait(pipes, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for pipe in pipes:
            pipe.cancel()
        await asyncio.gather(*pipes, return_exceptions=True)
        if proc.returncode is None:
            proc.terminate()
        await proc.wait()
        await ws.close()
    return ws


def snapshot(selected):
    if not DB.exists():
        return [], None
    with closing(sqlite3.connect(f'file:{DB}?mode=ro', uri=True, timeout=1)) as db:
        db.row_factory = sqlite3.Row
        tasks = [dict(r) for r in db.execute('SELECT id,query,status FROM tasks ORDER BY rowid DESC LIMIT 60')]
        if not tasks or selected == 'new':
            return tasks, None
        tid = selected or tasks[0]['id']
        row = db.execute('SELECT id,query,status,used_requests,final FROM tasks WHERE id=?', (tid,)).fetchone()
        if not row:
            return tasks, None
        task = dict(row)
        task['final'] = (json.loads(task['final'] or '{}') or {}).get('conclusion')
        task['requests'] = [dict(id=r[0], **json.loads(r[1])) for r in db.execute(
            "SELECT id,payload FROM requests WHERE task_id=? AND kind='input' AND status='pending'", (tid,))]
        log = []
        for raw, in db.execute("""SELECT payload FROM events WHERE task_id=? AND kind='audit'
                 AND json_extract(payload,'$.event') IN ('model_request','tool_started','tool_finished')
                 ORDER BY seq DESC LIMIT 120""", (tid,)):
            e = json.loads(raw)
            args = e.get('arguments') or {}
            if e['event'] == 'model_request' and e['phase'] == 'executor':
                continue
            if e['event'] == 'tool_finished':
                continue
            action = args.get('command') or args.get('action') or ', '.join(
                a.get('action','') for a in args.get('actions',[]) if isinstance(a,dict))
            log.append([e['timestamp'], e.get('tool') or e['phase'], str(action)[:140]])
        task['activity'] = activity(db,tid)
        task['log'] = log
        return tasks, task


async def state(request):
    tasks, task = await asyncio.to_thread(snapshot, request.query.get('id'))
    return web.json_response(dict(target=os.getenv("NOCA_REMOTE_LABEL") or REMOTE or "noca-lab", tasks=tasks, task=task, metrics=metrics, busy=list(running), errors=errors))


def available(tasks):
    return bool(metrics.get('online') and metrics.get('network') in ('online','offline')
                and not running and (not tasks or tasks[0]['status'] in ('succeeded','failed','stopped'))
                and not any(t['status'] in ('running','planning','assessing') for t in tasks))


async def overview(request):
    selected = next(iter(running), None)
    tasks, task = await asyncio.to_thread(snapshot, selected)
    if task:
        task = {key: task[key] for key in ('id', 'query', 'status', 'log', 'requests', 'final', 'activity')}
        task['log'] = task['log'][:4]
    return web.json_response(dict(metrics=metrics, task=task, busy=bool(running), available=available(tasks),
                                  error=bool(task and task['id'] in errors)))


async def cli(cmd, tid, *args):
    proc = await asyncio.create_subprocess_exec('./vm/agent', cmd, '--task-id', tid, *args, stdout=-1, stderr=-1)
    out, err = await proc.communicate()
    if proc.returncode:
        raise RuntimeError((err or out).decode(errors='replace')[-600:])


async def execute(tid, cmd, args):
    try:
        if cmd == 'respond':
            await cli(cmd, tid, *args)
            cmd, args = 'resume', []
        await cli(cmd, tid, *args)
    except Exception as exc:
        errors[tid] = str(exc)
    finally:
        running.pop(tid, None)


async def control(request):
    if request.content_type != 'application/json':
        raise web.HTTPBadRequest()
    data = await request.json()
    cmd = data.get('cmd')
    if request.path == '/dual-control':
        if cmd not in ('run', 'respond') or data.get('auto') or data.get('port') != PORT:
            raise web.HTTPBadRequest(text='操作先と指示内容を確認してください')
    tid = data.get('id')
    args = []
    async with lock:
        tasks, task = await asyncio.to_thread(snapshot, tid or 'new')
        if cmd == 'run':
            query = data['query'].strip()
            if not 0 < len(query) <= 8000:
                raise web.HTTPBadRequest(text='指示は1〜8000文字で入力してください')
            if 'dispatch_id' in data:
                tid = data['dispatch_id']
                if request.path != '/control' or not re.fullmatch(r'web-[0-9a-f]{16}',tid):
                    raise web.HTTPBadRequest()
                if not available(tasks):
                    raise web.HTTPConflict(text='処理中です')
                if (await asyncio.to_thread(snapshot,tid))[1]:
                    raise web.HTTPBadRequest(text='受付済みです')
            else:
                tid = 'web-' + secrets.token_hex(5)
            args = ['--mode', 'sequential', '--query=' + query]
            if data.get('auto') is True:
                args.append('--approve-tools')
        elif not task or tid != task['id']:
            raise web.HTTPNotFound()
        elif cmd in ('pause','stop'):
            try:
                await cli(cmd, tid)
            except RuntimeError as exc:
                raise web.HTTPConflict(text=str(exc))
            return web.json_response({'id': tid})
        elif cmd == 'respond':
            pending = next((r for r in task['requests'] if r['id'] == data['request']), None)
            if not pending:
                raise web.HTTPConflict(text='リクエストは処理済みです')
            args = ['--request-id', pending['id']]
            if pending.get('approvals'):
                if data['value'] not in ('approve', 'deny'):
                    raise web.HTTPBadRequest()
                args += ['--decision', data['value']]
            else:
                args += ['--answer=' + data['value']]
        elif cmd != 'resume':
            raise web.HTTPBadRequest()
        if running or any(t['status'] in ('running','planning','assessing') and t['id'] != tid for t in tasks):
            raise web.HTTPConflict(text='別のタスクを実行中です')
        errors.pop(tid, None)
        running[tid] = asyncio.create_task(execute(tid, cmd, args))
        return web.json_response({'id': tid})


async def network_probe():
    # Check from the guest, independently of the local inference endpoint.
    while True:
        p = await asyncio.create_subprocess_exec(
            *guest_command('curl -4 -s --max-time 6 -o /dev/null -w "%{http_code}" https://www.google.com/generate_204'),
            stdout=-1, stderr=-3)
        try:
            out, _ = await asyncio.wait_for(p.communicate(), 14)
            metrics['network'] = 'unknown' if p.returncode == 255 else ('online' if out == b'204' else 'offline')
        except TimeoutError:
            metrics['network'] = 'unknown'
        finally:
            if p.returncode is None:
                p.kill()
                await p.wait()
        await asyncio.sleep(45)


async def gpu_sample():
    cmd = ['nvidia-smi', '-i', '0', '--query-gpu=name,memory.used,memory.total,utilization.gpu',
           '--format=csv,noheader,nounits']
    if REMOTE_GPU:
        cmd = host_command('gpu' if BRIDGE else shlex.join(cmd) + ' && tail -c 32768 ~/noca-lab/.local/server.log')
    proc = await asyncio.create_subprocess_exec(*cmd, stdout=-1, stderr=-3)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), 6)
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    row, _, log = out.partition(b'\n')
    name, used, total, load = row.decode().strip().split(', ')
    metrics.update(gpu=name, used=int(used), total=int(total), load=int(load))
    if not REMOTE_GPU:
        path = ROOT / '.local/server.log'
        if path.exists():
            with path.open('rb') as f:
                f.seek(max(0, path.stat().st_size - 32768))
                log = f.read()
    speeds = re.findall(rb'\btg =\s*([\d.]+) t/s', log)
    if speeds:
        metrics['speed'] = float(speeds[-1])


async def monitor(app):
    async def sample():
        async with ClientSession() as client:
            while True:
                try:
                    async with client.get(f'http://127.0.0.1:{MODEL_PORT}/health',timeout=1) as r:
                        metrics['online'] = r.status == 200
                except (ClientError, TimeoutError):
                    metrics['online'] = False
                try:
                    await gpu_sample()
                except (OSError, ValueError, TimeoutError):
                    for key in ('gpu', 'used', 'total', 'load', 'speed'):
                        metrics.pop(key, None)
                await asyncio.sleep(2)
    jobs = [asyncio.create_task(sample()), asyncio.create_task(network_probe())]
    yield
    for job in jobs:
        job.cancel()
    await asyncio.gather(*jobs, return_exceptions=True)


app = web.Application(middlewares=[local], client_max_size=65536)
app.cleanup_ctx.append(monitor)
app.router.add_get('/live', live)
app.router.add_get('/state', state)
app.router.add_get('/overview', overview)
if not REMOTE:
    import dispatch
    dispatch.install(app)

    # Both NOCA task databases live on the manager. Keep the monitor usable
    # even when restarting the other Studio would interrupt a running task.
    async def remote_activity(request):
        tid = request.query.get('id','')
        if not re.fullmatch(r'web-[a-f0-9]{10,16}', tid):
            raise web.HTTPBadRequest()
        path = ROOT/'.local/remotes/intel@localhost-2222/tasks/tasks.sqlite3'
        def read():
            with closing(sqlite3.connect(f'file:{path}?mode=ro',uri=True,timeout=1)) as db:
                return activity(db,tid)
        return web.json_response(await asyncio.to_thread(read))
    app.router.add_get('/remote-activity', remote_activity)

    async def dual(request):
        return web.FileResponse(GUI/'dual.html')
    app.router.add_get('/dual', dual)
app.router.add_post('/control', control)
app.router.add_post('/dual-control', control)
app.router.add_options('/dual-control', control)
for url, path in {'/activity.js': GUI/'activity.js', '/activity.css': GUI/'activity.css', '/dual.js': GUI/'dual.js', '/dual.css': GUI/'dual.css', '/': GUI/'index.html', '/app.js': GUI/'app.js', '/style.css': GUI/'style.css',
                  '/rfb.js': ROOT/'.local/NOCA/internal/vmdashboard/assets/vendor/novnc/core/rfb.js'}.items():
    async def asset(request, file=path):
        return web.FileResponse(file)
    app.router.add_get(url, asset)
if __name__ == '__main__':
    web.run_app(app, host='127.0.0.1', port=PORT, access_log=None)
