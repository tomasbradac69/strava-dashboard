import importlib.util
import os
import sys
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'app'))

@unittest.skipUnless(os.name=='nt' or os.environ.get('DISPLAY'),'GUI needs desktop or Xvfb')
class GuiTest(unittest.TestCase):
    def test_window_constructs_with_explicit_file_and_output_controls(self):
        path=ROOT/'app/gui.py'
        self.assertTrue(path.exists(),'GUI not implemented')
        import tkinter as tk
        spec=importlib.util.spec_from_file_location('gui',path)
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        root=tk.Tk();root.withdraw()
        try:
            app=mod.Application(root);root.update()
            self.assertEqual(root.title(),'Strava · lokální sportovní přehled')
            self.assertEqual(app.source.get(),'')
            self.assertFalse(app.busy)
            self.assertTrue(app.output.get())
            self.assertEqual(str(app.build_button['state']),'normal')
        finally:root.destroy()

if __name__=='__main__':unittest.main()
