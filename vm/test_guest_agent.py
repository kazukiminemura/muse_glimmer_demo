"""Run with .local/NOCA/agent/.venv/bin/python -m unittest vm.test_guest_agent."""
import unittest
from unittest.mock import AsyncMock, patch

from pydantic_ai import ModelRetry, Tool
from vm.guest_agent import GuestClients, GuestOrchestrator, ServiceClients


class GuestTests(unittest.IsolatedAsyncioTestCase):
    def test_auto_only(self):
        for auto in (True, False):
            runner = GuestOrchestrator(None, None, None, approve_tools=auto,
                                       approval_required=lambda *_: not auto)
            self.assertEqual(runner.unattended, auto)

    async def test_browser_preflight(self):
        client = object.__new__(GuestClients)
        self.assertIn('url', Tool(client.browser).function_schema.json_schema['properties'])
        with patch.object(ServiceClients, 'browser', new_callable=AsyncMock) as send:
            for cmd in ('navigate', 'new_tab'):
                with self.assertRaises(ModelRetry):
                    await client.browser(cmd, url='file:///home/nocalab/site/index.html')
            send.assert_not_awaited()
            url = 'http://127.0.0.1:8765/test/index.html'
            await client.browser('navigate', url=url)
            send.assert_awaited_once_with('navigate', url)

    async def test_missing_parent(self):
        client = object.__new__(GuestClients)
        with patch.object(ServiceClients, 'terminal', new_callable=AsyncMock) as send:
            send.return_value = {'output': 'False'}
            with self.assertRaises(ModelRetry):
                await client.terminal('write_file', path='/missing/test.html', content='test')
            send.assert_awaited_once_with('is_directory', path='/missing')
