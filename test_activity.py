import json
import sqlite3
import unittest

from gui.activity import activity


class ActivityTest(unittest.TestCase):
    def test_only_terminal_calls_and_plan_counts_are_displayed(self):
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.execute('CREATE TABLE events(seq INTEGER PRIMARY KEY,task_id TEXT,kind TEXT,payload TEXT)')
        def emit(**args):
            db.execute("INSERT INTO events(task_id,kind,payload) VALUES('one','audit',?)", (json.dumps(args),))
        emit(event='model_request',phase='planner',messages=['hidden'])
        emit(event='planning_validation_error',phase='planner')
        emit(event='tool_started',tool='terminal',call_id='a',timestamp='2026-12-21T00:00:00Z',
             arguments={'command':'write_file','path':'demo.py','content':'print(42)'})
        emit(event='tool_finished',tool='terminal',call_id='a',result={'stdout':'42','stderr':'token=hidden'})
        view = activity(db,'one')
        self.assertEqual((view['attempts'],view['failures']), (1,1))
        self.assertNotIn('hidden',str(view))
        self.assertEqual(view['terminal'][0]['source'],'demo.py\nprint(42)')
        self.assertIn('stdout: 42', view['terminal'][0]['output'])
        self.assertEqual(activity(db,'two')['terminal'],[])
