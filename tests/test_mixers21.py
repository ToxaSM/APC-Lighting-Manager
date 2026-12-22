import unittest, queue, xml.etree.ElementTree as ET, tempfile, json
from pathlib import Path
import mido, manager, project14, mixers21

RAW=b'''<LPFile><LPPages><LPPage><LPScenes>
<LPScene LPName="A"><LPMainTrigger LPMidiTrigger="1|0|57|64|127|0"/><SData SLvl="unchanged"/></LPScene>
<LPScene LPName="B"><LPMainTrigger LPMidiTrigger="1|0|58|64|127|0"/></LPScene>
<LPScene LPName="C"><LPMainTrigger LPMidiTrigger="1|0|59|64|127|0"/></LPScene>
</LPScenes></LPPage></LPPages><LPCustomCtrl LPName="Dimmer" LPCustomType="3" LPPages="0|0" LPScenes="0|1" LPStart="10|20" LPStop="30|40" LPLevel="60|70"><LPMainTrigger LPMidiTrigger="2|0|48|0|127|0"/></LPCustomCtrl>
<LPCustomCtrl LPName="Speed" LPCustomType="4"><LPMainTrigger/></LPCustomCtrl></LPFile>'''

class Mixers(unittest.TestCase):
    def test_group_and_cc_roundtrip(self):
        out=project14.patch(RAW,{}, {0:49}, {}, {0:[1,2]})
        row=project14.inspect(out)[1][0]
        self.assertEqual(row['targets'],[1,2]);self.assertEqual(row['note'],49)
        e=ET.fromstring(out).find('LPCustomCtrl')
        self.assertEqual(e.get('LPStart'),'20|0');self.assertEqual(e.get('LPStop'),'40|0');self.assertEqual(e.get('LPLevel'),'70|50')
        self.assertIn(b'SLvl="unchanged"',out)
        self.assertEqual(project14.inspect(out)[1][1]['targets'],None)
    def test_unsupported_group(self):
        for index,ids in [(0,[]),(0,[9]),(0,[1,1]),(1,[0])]:
            with self.assertRaises(ValueError):project14.patch(RAW,{}, {}, {}, {index:ids})
        multi=RAW.replace(b'</LPPages>',b'<LPPage/></LPPages>')
        self.assertIsNone(project14.inspect(multi)[1][0]['targets'])
    def test_swap(self):
        self.assertEqual(mixers21.apply_mapping({0:48,1:49,2:None},48,1),{0:49,1:48,2:None})
        self.assertEqual(mixers21.apply_mapping({0:48,1:49,2:None},48,2),{0:None,1:49,2:48})
        self.assertEqual(mixers21.apply_mapping({0:48,1:49},48,None),{0:None,1:49})
    def test_learn(self):
        b=manager.Bridge(manager.defaults(),queue.Queue())
        b.arm_learn('fader')
        self.assertFalse(b.capture_learn(mido.Message('note_on',note=57,velocity=127)))
        self.assertTrue(b.capture_learn(mido.Message('control_change',control=48,value=20)))
        self.assertTrue(b.capture_learn(mido.Message('control_change',control=48,value=30)))
        self.assertEqual(b.events.qsize(),1)
        b.cancel_learn();self.assertFalse(b.capture_learn(mido.Message('control_change',control=48,value=40)))
        b.arm_learn('pad')
        self.assertTrue(b.capture_learn(mido.Message('note_on',note=59,velocity=127)))
        self.assertTrue(b.capture_learn(mido.Message('note_off',note=59)))
        self.assertFalse(b.capture_learn(mido.Message('note_on',note=59,velocity=127)))
    def test_legacy_config(self):
        d=manager.defaults();d.pop('profiles');d.pop('auto_updates');d['pads'][0].pop('active_level')
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'config.json';p.write_text(json.dumps(d),encoding='utf-8')
            result=manager.load(p)
        self.assertEqual(result['profiles'],{});self.assertEqual(result['pads'][0]['active_level'],6);self.assertTrue(result['auto_updates'])
if __name__=='__main__':unittest.main()
