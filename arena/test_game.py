import unittest
from server import Match, place


class Rules(unittest.TestCase):
    def test_chain_removes_adjacent_rock(self):
        board=[[1,1,1,2],[2,2,2,1],[0],[],[],[],[]]
        waves=place(board,[1,3],[2,1])
        self.assertEqual(waves,[])
        board=[[2,1,1,1],[2,1],[2],[0],[],[],[]]
        waves=place(board,[2,4],[0,0])
        self.assertEqual([len(w) for w in waves],[4,4])
        self.assertEqual(board,[[4],[],[],[],[],[],[]])

    def test_turn_and_seat(self):
        m=Match()
        m.clients['a']=0
        m.phase='play'
        move=dict(cmd='confirm',side=0,number=m.number,turn=0,x=0,r=1)
        self.assertFalse(m.handle('a',dict(move,side=1)))
        self.assertFalse(m.handle('a',dict(move,r=3)))
        self.assertTrue(m.handle('a',move))
        self.assertFalse(m.handle('a',move))
        self.assertEqual(m.phase,'play')
        self.assertEqual(m.turn,0)
        m.clients['b']=1
        self.assertFalse(m.handle('b',dict(move,side=1,cmd='bot')))
        self.assertTrue(m.handle('b',dict(move,side=1)))
        self.assertEqual(m.phase,'fall')
        m.finish_turn()
        self.assertFalse(m.handle('a',move))

    def test_overflow(self):
        m=Match()
        m.received={0,1}
        m.players[0]['board'][3]=[0]*12
        m.finish_turn()
        self.assertEqual(m.winner,1)
