import importlib.util
import sys
import unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'app'))

class BuilderTests(unittest.TestCase):
    def module(self):
        path=ROOT/'app/builder.py'
        self.assertTrue(path.exists(),'Portable builder missing')
        spec=importlib.util.spec_from_file_location('builder',path)
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        return mod

    def test_merge_preserves_metrics_and_validates_photo_ownership(self):
        b=self.module()
        original={'activities':[{'id':'sample-1','name':'Example','date':'2024-01-02','km':12}], 'warnings':[]}
        enriched={'byId':{'sample-1':{'route':{'status':'missing','segments':[]},'photos':[{'src':'assets/photos/example.jpg','thumb':'assets/thumbs/example.jpg'}]}},'summary':{}}
        result=b.merge_assets(original,enriched,'Example rider',[])
        self.assertEqual(result['ownerName'],'Example rider')
        self.assertEqual(result['activities'][0]['km'],12)
        self.assertNotIn('route',original['activities'][0])
        self.assertEqual(result['heroPhotos'],[])
        with self.assertRaises(ValueError):
            b.select_hero(result,[{'activityId':'sample-1','src':'assets/photos/unrelated.jpg'}])
        selected=b.select_hero(result,[{'activityId':'sample-1','src':'assets/photos/example.jpg'}])
        self.assertEqual(selected[0]['name'],'Example')
        with self.assertRaises(ValueError): b.merge_assets(original,{'byId':{}},'',[])

    def test_html_embedding_escapes_user_text_and_has_no_owner_constants(self):
        b=self.module()
        html=b.render({'activities':[], 'ownerName':'</script><img src=x>', 'heroPhotos':[], 'warnings':[]})
        self.assertIn('\\u003c/script',html)
        self.assertNotIn('</script><img src=x>',html)
        self.assertNotIn('D:/',html)
        self.assertNotIn('C:/Users/',html)
        self.assertNotIn('__STRAVA_DATA__',html)
        self.assertNotIn('__MEDIA_JS__',html)

if __name__=='__main__':unittest.main()
