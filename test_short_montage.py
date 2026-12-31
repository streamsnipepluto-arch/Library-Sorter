"""Picture-only remapping must preserve source bounds, duration and the original cut."""
from copy import deepcopy
import unittest
import short_montage as montage


def shots():
    return [dict(start=i*3000,end=(i+1)*3000,trim=i*200,item={'id':i}) for i in range(4)]


def bed(mode=1,**kw):
    return dict(dict(montage=montage.MODES[mode],phase=120,offset=120,length=15000,period=500),**kw)


class MontageTests(unittest.TestCase):
    def test_build(self):
        rows = shots()
        original = deepcopy(rows)
        take = montage.assemble(rows,bed())
        self.assertEqual([r['start'] for r in take],[0,2000,4000,5000,6000,7000,*range(8000,12000,500)])
        self.assertTrue(all(a['item']!=b['item'] for a,b in zip(take,take[1:])))
        self.assertEqual(rows,original)
        self.assertEqual(take,montage.assemble(rows,bed()))
        self.assertNotEqual(take,montage.assemble(rows,bed(variant=1)))
        self.assertIs(rows,montage.assemble(rows,None))
        self.assertIs(rows,montage.assemble(rows,bed(0)))

    def test_coverage(self):
        rows = shots()
        for period in (333.33,468.75,500,833.33,1000):
            for mode in range(1,5):
                for variant in range(3):
                    result = montage.assemble(rows,bed(mode,period=period,offset=40,variant=variant))
                    at = 0
                    for shot in result:
                        self.assertEqual(shot['start'],at)
                        if at: self.assertLessEqual(abs((at-80)/period-round((at-80)/period))*period,.51)
                        parent = rows[shot['source_index']]
                        self.assertGreaterEqual(shot['trim'],parent['trim'])
                        self.assertLessEqual(shot['trim']+shot['end']-at,parent['trim']+3000)
                        at = shot['end']
                    self.assertEqual(at,12000)

    def test_early_end_and_single_source(self):
        result = montage.assemble(shots(),bed(2,length=4620))
        self.assertEqual(result[-3]['start'],4500)
        self.assertEqual(result[-3]['trim'],1700)
        single = montage.assemble(shots()[:1],bed(2))
        self.assertEqual([r['trim'] for r in single],list(range(2500,-1,-500)))

    def test_reject(self):
        for spec in (bed(period=0),bed(length=300),bed(variant=7)):
            self.assertRaises(ValueError,montage.assemble,shots(),spec)
        rows = shots()
        rows[1]['item'] = None
        self.assertRaises(ValueError,montage.assemble,rows,bed())
