import unittest
from multicam import groups,bounds


class GroupTests(unittest.TestCase):
    def test_bridge_conflict_and_disconnected_recordings(self):
        edges = [(.8,0,1,500),(.9,1,2,-750),(.4,0,2,0),(.7,3,4,200)]
        result = groups(6,edges)
        self.assertEqual(result,[[[0,0],[1,-500],[2,250]],[[3,0],[4,-200]],[[5,0]]])
        self.assertEqual(bounds(result[0],[3000,3000,4000]),(-500,4250))
        self.assertEqual(groups(2,[]),[[[0,0]],[[1,0]]])
