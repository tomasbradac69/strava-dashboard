import hashlib,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'app'))
from builder import build_export,load_output,set_hero
from fixtures import make_export

class PipelineTest(unittest.TestCase):
    def test_czech_and_english_zip_to_html_photos_and_gps(self):
        for language in ['cs','en']:
            with self.subTest(language=language),tempfile.TemporaryDirectory() as temp:
                root=Path(temp);source=make_export(root/'source.zip',language)
                original=hashlib.sha256(source.read_bytes()).hexdigest()
                target=build_export(source,root/'result',progress=lambda _:None)
                data=load_output(target.parent)
                self.assertEqual(len(data['activities']),2)
                self.assertEqual(sum(a['km'] for a in data['activities']),3.25)
                self.assertEqual(data['ownerName'],'Example')
                ride=next(a for a in data['activities'] if a['id']=='1001')
                self.assertEqual(ride['route']['status'],'ok')
                self.assertEqual(len(ride['photos']),1)
                self.assertTrue((target.parent/ride['photos'][0]['src']).exists())
                self.assertEqual(data['heroPhotos'],[])
                set_hero(target.parent,[{'activityId':'1001','src':ride['photos'][0]['src']}])
                self.assertEqual(len(load_output(target.parent)['heroPhotos']),1)
                self.assertIn('Example \\u003cride\\u003e',target.read_text(encoding='utf-8'))
                self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(),original)
                self.assertTrue((target.parent/'Spustit-prehled.cmd').exists())
                self.assertTrue((target.parent/'viewer/local_server.py').exists())
                before=target.read_bytes()
                with self.assertRaises(ValueError):build_export(source,target.parent,progress=lambda _:None)
                self.assertEqual(target.read_bytes(),before)

    def test_failed_build_does_not_publish_partial_folder(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);source=make_export(root/'source.zip')
            with patch('enrich_assets.enrich',side_effect=RuntimeError('test interruption')):
                with self.assertRaises(RuntimeError):build_export(source,root/'result',progress=lambda _:None)
            self.assertFalse((root/'result').exists())
            self.assertFalse(list(root.glob('.strava-build-*')))
            self.assertTrue(source.exists())

if __name__=='__main__':unittest.main()
