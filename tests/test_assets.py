import unittest, io, zipfile, tempfile, json, sys, gzip
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import enrich_assets as e

class AssetsTest(unittest.TestCase):
    def test_exact_csv_association(self):
        text='ID aktivity,Název souboru,Média,Typ aktivity,Datum aktivity,Název aktivity\n42,activities/a.gpx,media/a.jpg|media/b.jpg,Jízda,01. 01. 2020 10:00:00,Ride\n43,,,Virtuální jízda,02. 01. 2020 10:00:00,Ride\n'
        self.assertTrue(hasattr(e,'read_rows'), 'read_rows missing')
        rows=e.read_rows(text)
        self.assertEqual(rows[0]['media'],['media/a.jpg','media/b.jpg'])
        self.assertEqual(rows[1]['media'],[])
        self.assertTrue(rows[1]['virtual'])
        self.assertEqual(rows[0]['id'],'42')
        with self.assertRaises(ValueError): e.read_rows(text+'42,,,,,\n')

    def test_coordinates_units_and_invalid(self):
        self.assertTrue(hasattr(e,'coordinate'),'coordinate missing')
        self.assertEqual(e.coordinate(2**29,-2**30,'semicircles'),[45.0,-90.0])
        self.assertEqual(e.coordinate('49.1','16.2'),[49.1,16.2])
        for lat,lon in [(None,1),(91,1),(1,181),('nan',2),(0,0)]:
            self.assertIsNone(e.coordinate(lat,lon))
        with self.assertRaises(ValueError): e.coordinate(1,2,'unknown')

    def test_downsample_endpoints_corners_budget(self):
        self.assertTrue(hasattr(e,'downsample'),'downsample missing')
        segment=[[49+i/100000,16+((i%1000)/100000)] for i in range(6000)]
        result=e.downsample([segment,segment])
        self.assertLessEqual(sum(map(len,result)),2500)
        for s in result:
            self.assertLessEqual(len(s),1500)
            self.assertEqual(s[0],segment[0]); self.assertEqual(s[-1],segment[-1])
            self.assertIn(segment[999],s)

class RouteTest(unittest.TestCase):
    def test_xml_segments_and_discontinuities(self):
        self.assertTrue(hasattr(e,'parse_route'), 'parse_route missing')
        xml=b'<gpx><trk><trkseg><trkpt lat="49" lon="16"/><trkpt lat="49.001" lon="16.001"/><trkpt lat="nan" lon="16"/><trkpt lat="50" lon="17"/><trkpt lat="50.001" lon="17.001"/></trkseg><trkseg><trkpt lat="51" lon="18"/><trkpt lat="51.001" lon="18.001"/></trkseg></trk></gpx>'
        route=e.parse_route(xml,'gpx')
        self.assertEqual(len(route['segments']),3)
        self.assertEqual(route['points'],6)
        self.assertEqual(route['status'],'ok')
        self.assertEqual(e.parse_route(b'<gpx/>','gpx')['status'],'no-gps')
        with self.assertRaises(Exception): e.parse_route(b'broken','gpx')

class ExportQuirksTest(unittest.TestCase):
    def test_timezone_ambiguity_splits_route_without_guessing(self):
        data=b'<gpx><trk><trkseg><trkpt lat="49" lon="16"><time>2020-01-01T10:00:00</time></trkpt><trkpt lat="49.001" lon="16.001"><time>2020-01-01T10:01:00</time></trkpt><trkpt lat="49.002" lon="16.002"><time>2020-01-01T10:02:00Z</time></trkpt><trkpt lat="49.003" lon="16.003"><time>2020-01-01T10:03:00Z</time></trkpt></trkseg></trk></gpx>'
        route=e.parse_route(data,'gpx')
        self.assertEqual(len(route['segments']),2)
        self.assertEqual(route['points'],4)

    def test_leading_whitespace_before_tcx_xml_declaration(self):
        data=b'          <?xml version="1.0"?><TrainingCenterDatabase><Track><Trackpoint><Position><LatitudeDegrees>49</LatitudeDegrees><LongitudeDegrees>16</LongitudeDegrees></Position></Trackpoint><Trackpoint><Position><LatitudeDegrees>49.001</LatitudeDegrees><LongitudeDegrees>16.001</LongitudeDegrees></Position></Trackpoint></Track></TrainingCenterDatabase>'
        self.assertEqual(e.parse_route(data,'tcx')['points'],2)

class PipelineTest(unittest.TestCase):
    def test_archive_pipeline_integrity_photos_errors_resume(self):
        self.assertTrue(hasattr(e,'enrich'), 'enrich missing')
        from PIL import Image
        import hashlib
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); archive=base/'source.zip'; out=base/'web-src'
            photo=io.BytesIO(); im=Image.new('RGB',(1800,900),'green'); exif=Image.Exif(); exif[274]=6; exif[270]='private'; im.save(photo,format='JPEG',exif=exif)
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('activities.csv','ID aktivity,Název souboru,Média,Typ aktivity,Datum aktivity,Název aktivity\n1,activities/a.gpx,media/a.jpg|media/x.mp4,Jízda,01. 01. 2020,Ride\n2,activities/a.gpx,media/a.jpg,Virtuální jízda,01. 01. 2021,Ride\n3,activities/b.gpx,media/missing.jpg,Jízda,01. 01. 2022,Ride\n4,,,Chůze,01. 01. 2023,Empty\n')
                z.writestr('activities/a.gpx','<gpx><trk><trkseg><trkpt lat="49" lon="16"/><trkpt lat="49.001" lon="16.001"/></trkseg></trk></gpx>')
                z.writestr('activities/b.gpx','broken'); z.writestr('media/a.jpg',photo.getvalue()); z.writestr('media/x.mp4',b'video')
            before=hashlib.sha256(archive.read_bytes()).hexdigest()
            payload=e.enrich(archive,out)
            self.assertEqual(set(payload['byId']),{'1','2','3','4'})
            self.assertTrue(payload['byId']['2']['route']['virtual'])
            self.assertEqual(payload['byId']['3']['route']['status'],'error')
            self.assertEqual(payload['byId']['4']['route']['status'],'missing')
            self.assertEqual(payload['summary']['uniqueRouteFiles'],2)
            self.assertEqual(payload['summary']['uniquePhotos'],1)
            self.assertEqual(payload['summary']['videos'],1)
            p=payload['byId']['1']['photos'][0]
            self.assertEqual(p['source'],'media/a.jpg')
            for field,limit in [('src',1600),('thumb',360)]:
                with Image.open(out/p[field]) as image:
                    self.assertLessEqual(max(image.size),limit); self.assertLess(image.width,image.height); self.assertFalse(image.getexif())
            self.assertEqual(before,hashlib.sha256(archive.read_bytes()).hexdigest())
            self.assertEqual(e.enrich(archive,out),payload)

class ContactTest(unittest.TestCase):
    def test_contact_sheet_labels_associations(self):
        self.assertTrue(hasattr(e,'contact_sheet'),'contact_sheet missing')
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); (base/'assets/photos').mkdir(parents=True)
            Image.new('RGB',(100,80),'blue').save(base/'assets/photos/a.jpg')
            rows=[dict(id='42',sport='Jízda',date='1. 1. 2020',name='Ride')]
            payload={'byId':{'42':{'photos':[dict(src='assets/photos/a.jpg',thumb='assets/photos/a.jpg',source='media/a.jpg')]}}}
            manifest=e.contact_sheet(rows,payload,base,limit=40)
            self.assertEqual(len(manifest),1)
            self.assertEqual(manifest[0]['activityId'],'42')
            self.assertEqual(manifest[0]['photoKey'],'a')
            self.assertTrue((base/'assets/contact-sheet.jpg').exists())
            self.assertTrue((base/'assets/contact-manifest.json').exists())

class SafetyTest(unittest.TestCase):
    def test_supplied_rows_counts_progress_private_cache_and_recovery(self):
        from PIL import Image
        from contextlib import redirect_stdout
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); archive=base/'fixture.zip'; out=base/'output'
            photo=io.BytesIO(); Image.new('RGB',(16,16)).save(photo,format='PNG')
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('nested/photo.png',photo.getvalue()); z.writestr('broken.jpg',b'broken'); z.writestr('movie.mp4',b'video')
            rows=[dict(id='900',file='',media=['nested/photo.png','absent.jpg','broken.jpg','movie.mp4'],sport='Chůze',virtual=False,date='2024-01-01',name='Example')]
            messages=[]; stdout=io.StringIO()
            with redirect_stdout(stdout): payload=e.enrich(archive,out,rows=rows,progress=messages.append)
            item=payload['byId']['900']
            self.assertEqual((item['mediaMissing'],item['mediaErrors'],item['videos']),(1,1,1))
            self.assertEqual(stdout.getvalue(),''); self.assertTrue(messages)
            self.assertTrue((out/'assets/progress/enrichment.json').exists())
            thumb=out/item['photos'][0]['thumb']; thumb.unlink()
            self.assertEqual(e.enrich(archive,out,rows=rows,progress=messages.append),payload)
            self.assertTrue(thumb.exists())
            self.assertFalse((base/'assets').exists())

    def test_route_xml_entity_and_size_bounds(self):
        from unittest.mock import patch
        with self.assertRaisesRegex(ValueError,'DTD|entity'):
            e.parse_route(b'<!DOCTYPE gpx [<!ENTITY x "hello">]><gpx>&x;</gpx>','gpx')
        with patch.object(e,'MAX_ROUTE_BYTES',32,create=True), self.assertRaisesRegex(ValueError,'size'):
            e.parse_route(b'<gpx>'+b' '*100+b'</gpx>','gpx')

    def test_bounded_gzip_and_unsafe_supplied_reference(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            archive=Path(tmp)/'fixture.zip'; out=Path(tmp)/'output'
            with zipfile.ZipFile(archive,'w') as z: z.writestr('route.gpx.gz',gzip.compress(b'<gpx>'+b' '*4096+b'</gpx>'))
            rows=[dict(id='901',file='route.gpx.gz',media=[],sport='Jízda',virtual=False,date='2024-01-01',name='Example')]
            with patch.object(e,'MAX_ROUTE_BYTES',128,create=True):
                self.assertEqual(e.enrich(archive,out,rows=rows,progress=lambda _:None)['byId']['901']['route']['status'],'error')
            rows[0]['file']='../escape.gpx'
            with self.assertRaisesRegex(ValueError,'Unsafe'): e.enrich(archive,out,rows=rows)

if __name__=='__main__': unittest.main()
