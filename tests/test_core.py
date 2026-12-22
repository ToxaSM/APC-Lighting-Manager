import unittest
import mido, manager, project14, update20, extras20
class Core(unittest.TestCase):
    def test_feedback(self):
        pads=manager.defaults()['pads']; active=[False]*64
        self.assertEqual(manager.translate(mido.Message('note_on',channel=6,note=59,velocity=20),pads,active).bytes(),[0x96,59,3])
        self.assertTrue(active[59])
        self.assertEqual(manager.translate(mido.Message('note_on',channel=0,note=59,velocity=20),pads,active).bytes(),[0x90,59,3])
        self.assertFalse(active[59])
    def test_ports(self):
        self.assertEqual(manager.pick(['APC_TO_PRODMX 3'],'APC_TO_PRODMX 1'),'APC_TO_PRODMX 3')
    def test_pin(self):
        self.assertNotEqual(extras20.pin_hash('1234','00'*16),extras20.pin_hash('9999','00'*16))
    def test_version(self):
        self.assertGreater(update20.version('v2.1.0'),update20.version('2.0'))
    def test_cq5(self):
        raw=b'<LPFile><LPScene LPName="A"><LPMainTrigger LPMidiTrigger="1|0|1|64|127|0"/><SData SLvl="unchanged"/></LPScene><LPScene LPName="B"><LPMainTrigger LPMidiTrigger="1|0|2|64|127|0"/></LPScene></LPFile>'
        result=project14.patch(raw,{0:2,1:1},{},{0:[1]})
        self.assertIn(b'SLvl="unchanged"',result)
        self.assertEqual([x['note'] for x in project14.inspect(result)[0]],[2,1])
        with self.assertRaises(ValueError):project14.patch(raw,{0:2},{},{})
if __name__=='__main__':unittest.main()
