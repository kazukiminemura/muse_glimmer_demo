"""Opt-in browser test for the running studio and its isolated local form."""
import os
import secrets
from pathlib import Path

from playwright.sync_api import sync_playwright

remote = os.environ.get('NOCA_TEST_REMOTE') == '1'
base = 'http://127.0.0.1:19301' if remote else 'http://127.0.0.1:19300'
reference = 'LAB-' + secrets.token_hex(3).upper()
with sync_playwright() as driver:
    browser = driver.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
    page = browser.new_page(viewport={'width': 1440, 'height': 960})
    page.goto(base + '/')
    page.get_by_text('LIVE', exact=True).wait_for()
    page.click('#new')
    assert page.is_checked('#auto')
    page.uncheck('#auto')  # Exercise the per-task manual approval path.
    page.fill('#query', f'browser_use のみで http://127.0.0.1:8765/ を開き、Test reference に {reference} を入力して Confirm をクリックし、確認メッセージを報告してください。URL の直接編集は禁止です。')
    page.click('#submit')
    page.wait_for_function('()=>document.querySelector("#status").textContent==="応答待ち"', timeout=90000)
    previous = None
    frames = set()
    for _ in range(180):
        page.wait_for_timeout(1000)
        state = page.request.get(base + '/state').json()
        task = state['task']
        assert reference in task['query'], '別のタスクが開始されました'
        frames.add(page.locator('#viewer canvas').screenshot())
        if task['status'] in ('succeeded','failed','stopped'):
            break
        if task['requests'] and not state['busy']:
            request = task['requests'][0]
            if request['id'] == previous:
                continue
            for call in request['approvals']:
                args = call['args']
                assert call['tool'] == 'browser'
                assert args['command'] in ('navigate','state','content','input','click')
                if args['command'] == 'navigate':
                    assert args['url'] == 'http://127.0.0.1:8765/'
                if args['command'] == 'input':
                    assert args['text'] == reference
            assert request['approvals']
            page.get_by_text('承認して続行', exact=True).click(timeout=8000)
            previous = request['id']
        if any(entry[2] == 'click' for entry in task['log']):
            page.screenshot(path=Path('.local/remote-test.png' if remote else '.local/gui-test.png'))
    assert task['status'] == 'succeeded', task['status']
    assert reference.lower() in task['final'].lower()
    assert {'input','click'} <= {entry[2] for entry in task['log']}
    assert len(frames) >= 3
    print(task['id'], reference, len(frames), 'distinct frames')
    browser.close()
