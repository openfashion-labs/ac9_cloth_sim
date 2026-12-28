import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core.name_layout import automatic
from core.seam_labels import overlaps


def group(n,x=250,y=200,priority=3,force=False,footprint=(150,80)):
    return dict(id=n,anchor=(x,y),size=(90,20),footprint=footprint,priority=priority,force=force)


class AutomaticNames(unittest.TestCase):
    def test_local_crowding_does_not_remove_distant_names(self):
        gs=[group(str(i)) for i in range(30)]+[group('far',700,500)]
        shown,_=automatic(gs,(1000,700));ids={gs[i]['id'] for i,r in shown}
        self.assertIn('far',ids);self.assertLess(len(shown),10)
        rects=[r for i,r in shown]
        self.assertFalse(any(overlaps(a,b) for i,a in enumerate(rects) for b in rects[i+1:]))
    def test_focus_is_readable_even_for_a_tiny_off_piece(self):
        gs=[group('ordinary'),group('focus',priority=0,force=True,footprint=(1,1))]
        shown,_=automatic(gs,(1000,700));self.assertIn(1,[i for i,r in shown])
    def test_status_priority_reserves_space_for_work(self):
        gs=[group('off'+str(i),priority=4) for i in range(10)]+[group('frozen',priority=3)]
        shown,_=automatic(gs,(1000,700));self.assertIn(10,[i for i,r in shown])
    def test_all_selected_does_not_force_every_name(self):
        gs=[group(str(i),priority=1) for i in range(80)];gs[0]['force']=True;gs[0]['priority']=0
        shown,_=automatic(gs,(1000,700));self.assertIn(0,[i for i,r in shown]);self.assertLess(len(shown),10)
    def test_size_hysteresis_and_stable_pan_offset(self):
        g=group('A',footprint=(75,10));self.assertEqual(automatic([g],(1000,700))[0],[])
        old={'A':{'shown':True,'offset':(0,0)}}
        shown,h=automatic([g],(1000,700),old);self.assertEqual(len(shown),1)
        g['anchor']=(270,220);again,h=automatic([g],(1000,700),h)
        self.assertEqual(tuple(b-a for a,b in zip(shown[0][1],again[0][1])),(20.,20.,20.,20.))
        g['footprint']=(60,10);self.assertEqual(automatic([g],(1000,700),h)[0],[])
    def test_order_is_independent_of_input_order(self):
        gs=[group(n) for n in ('C','A','B','D')]
        names=lambda data:{data[i]['id']:r for i,r in automatic(data,(1000,700))[0]}
        self.assertEqual(names(gs),names(list(reversed(gs))))


if __name__=='__main__':unittest.main()
