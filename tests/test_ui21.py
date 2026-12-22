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
                app.mixers21();root.update_idletasks()
                self.assertTrue(app.mixer_window.winfo_exists())
                app.mixer_window.grab_release();app.mixer_window.destroy()
                app.update_window21();root.update_idletasks()
                self.assertTrue(app.update_window.winfo_exists())
                self.assertEqual(root.nametowidget(root.cget('menu')).index('end'),3)
            finally:root.destroy()

if __name__=='__main__':unittest.main()
