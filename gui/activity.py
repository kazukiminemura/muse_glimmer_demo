"""Build display data only from tool events. Never expose model messages."""
import json
import re


def clean(text):
    text = str(text or '')
    text = re.sub(r'(?i)(bearer\s+|(?:token|password|api[_-]?key|secret)\s*[=:]\s*)[^\s,;]+', r'\1[非表示]', text)
    text = re.sub(r'-----BEGIN [^-]*PRIVATE KEY-----.*?(?:-----END [^-]*PRIVATE KEY-----|$)', '[非表示]', text, flags=re.S)
    return text if len(text) <= 12000 else text[:6000]+'\n… 中略 …\n'+text[-6000:]


def activity(db, tid):
    rows = db.execute("""SELECT payload FROM events WHERE task_id=? AND kind='audit'
        AND json_extract(payload,'$.tool')='terminal'
        AND json_extract(payload,'$.event') IN ('tool_started','tool_finished')
        ORDER BY seq DESC LIMIT 20""", (tid,)).fetchall()
    calls = {}
    for row in reversed(rows):
        event = json.loads(row[0])
        key = event.get('call_id')
        if event['event'] == 'tool_started':
            a = event.get('arguments') or {}
            cmd = a.get('command', '')
            source = a.get('shell_command') or a.get('path') or ''
            if cmd == 'write_file':
                source += '\n' + str(a.get('content') or '')
            calls[key] = dict(time=event['timestamp'], command=cmd, source=clean(source), output=None)
        elif key in calls:
            result = event.get('result')
            if isinstance(result,dict):
                result = {k:v for k,v in result.items() if k in (
                    'stdout','stderr','output','result','content','return_code','error','status','success','path','data')}
                result = '\n'.join(f'{k}: {v}' for k,v in result.items() if v is not None)
            calls[key]['output'] = clean(result)
    counts = db.execute("""SELECT count(*), sum(json_extract(payload,'$.event')='planning_validation_error')
        FROM events WHERE task_id=? AND kind='audit' AND json_extract(payload,'$.phase')='planner'
        AND json_extract(payload,'$.event') IN ('model_request','planning_validation_error')""",(tid,)).fetchone()
    failures = counts[1] or 0
    return dict(terminal=list(calls.values())[::-1][:6], attempts=counts[0]-failures, failures=failures)
