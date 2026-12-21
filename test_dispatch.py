import unittest

from gui.dispatch import route


class RoutingTests(unittest.TestCase):
    def test_dashboard_template(self):
        jobs = route('テーマ：GPU監視\n\nサーバー1：\n管理者用\n\nサーバー2：\n未来的UI\n\n温度を表示', 0)
        self.assertEqual([port for port, _ in jobs], [19300, 19301])
        for (_, query), own, other in zip(jobs, ['管理者用', '未来的UI'], ['未来的UI', '管理者用']):
            self.assertIn(own, query)
            self.assertNotIn(other, query)
            self.assertIn('GPU監視', query)
            self.assertIn('温度を表示', query)

    def test_explicit_common(self):
        jobs = route('【サーバー２：調査】\n調べる\n1台目: 制作\n\n追加仕様\n【共通】\n非公開', 0)
        self.assertEqual([p for p, _ in jobs], [19301, 19300])
        self.assertNotIn('追加仕様', jobs[0][1])
        self.assertIn('追加仕様', jobs[1][1])
        self.assertTrue(all('非公開' in text for _, text in jobs))

    def test_single_and_manual(self):
        text = 'サーバー1とサーバー2の仕様を比較'
        self.assertEqual(route(text, 0), [(0, text)])
        text = 'サーバー1：A\nサーバー2：B'
        self.assertEqual(route(text, 19301), [(19301, text)])
        self.assertEqual(route('サーバー2：B', 0)[0][0], 19301)

    def test_invalid(self):
        for text in ['サーバー1：A\nサーバー1：B', 'サーバー1：\nサーバー2：B']:
            with self.assertRaises(ValueError):
                route(text, 0)


class AutoExecutionTests(unittest.IsolatedAsyncioTestCase):
    async def test_both_workers_receive_auto_approval(self):
        import sqlite3
        from unittest.mock import MagicMock
        from gui.dispatch import assign

        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('CREATE TABLE jobs(id TEXT, port INTEGER, state TEXT)')
        for port, query in route('サーバー1：計算\nサーバー2：翻訳', 0):
            tid = str(port)
            db.execute("INSERT INTO jobs VALUES(?,NULL,'queued')", (tid,))
            client = MagicMock()
            response = client.post.return_value.__aenter__.return_value
            response.status = 200
            response.json.return_value = {'id': tid}
            await assign(db, client, {'id': tid, 'query': query}, port)
            self.assertIs(client.post.call_args.kwargs['json']['auto'], True)
            self.assertEqual(client.post.call_args.args[0], f'http://127.0.0.1:{port}/control')
