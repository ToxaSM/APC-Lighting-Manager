import os, sys, tempfile, unittest, tkinter as tk
from unittest.mock import patch
from pathlib import Path
import manager
from test_mixers21 import RAW

@unittest.skipUnless(sys.platform=='win32' or os.environ.get('DISPLAY'), 'GUI requires desktop')
class UI(unittest.TestCase):
    def test_open_app_mixer_updates(self):
        with tempfile.TemporaryDirectory() as t, patch.object(manager,'load',return_value=manager.defaults()), patch.object(manager.mido,'get_input_names',return_value=[]), patch.object(manager.mido,'get_output_names',return_value=[]):
            root=tk.Tk()
            try:
                app=manager.App(root)
                path=Path(t)/'fixture.cq5';path.write_bytes(RAW)
                app.load_project14(str(path))
                self.assertIn('A',app.buttons[57].cget('text'))
                root.update_idletasks()
                sizes={(b.winfo_width(),b.winfo_height()) for b in app.buttons.values()}
                self.assertEqual(len(sizes),1)
                self.assertGreater(app.buttons[0].winfo_width(),40)
                app.buttons[57].invoke()
                self.assertEqual(app.sel,57)
                with patch.object(app,'store'):
                    app.theme20()
                    self.assertEqual(app.d['theme'],'light')
                app.live20();app.live_tick20();root.update_idletasks()
                self.assertEqual(len(app.live_buttons),64)
                app.live_window.destroy()
                app.mixers21();root.update_idletasks()
                self.assertTrue(app.mixer_window.winfo_exists())
                app.mixer_window.grab_release();app.mixer_window.destroy()
                app.update_window21();root.update_idletasks()
                self.assertTrue(app.update_window.winfo_exists())
                self.assertEqual(root.nametowidget(root.cget('menu')).index('end'),3)
            finally:root.destroy()

if __name__=='__main__':unittest.main()
