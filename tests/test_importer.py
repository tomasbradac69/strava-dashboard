import csv, io, sys, tempfile, unittest, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import importer

class ImportTest(unittest.TestCase):
    def export(self, headers, rows, members=None, prefix=''):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        path = Path(temp.name) / 'synthetic.zip'
        text = io.StringIO(); writer = csv.writer(text); writer.writerow(headers); writer.writerows(rows)
        with zipfile.ZipFile(path, 'w') as archive:
            archive.writestr(prefix+'activities.csv', text.getvalue())
            for name, value in (members or {}).items(): archive.writestr(name, value)
        return importer.read_export(path)

    def test_english_duplicate_metrics_and_profile(self):
        result = self.export(['Activity ID','Activity Date','Activity Name','Activity Type','Distance','Distance','Elapsed Time','Elapsed Time','Moving Time','Average Speed','Elevation Gain','Average Heart Rate','Average Watts','Activity Gear','Filename','Media'], [['101','Dec 15, 2026, 4:12:34 PM','Sample ride','Ride','1.2','1250','600','610','500','2.5','30','120','90','Bike','activities/a.gpx','media/a.jpg']], {'profile.csv':'First Name,Last Name\nAlex,Private\n','activities/a.gpx':'<gpx/>','media/a.jpg':b'fake'})
        a = result.data['activities'][0]
        self.assertEqual((a['id'],a['date'],a['datetime'],a['sport']), ('101','2026-12-15','2026-12-15T16:12:34','Jízda'))
        self.assertEqual((a['km'],a['seconds'],a['elapsed'],a['speed']), (1.25,500,610,9))
        self.assertEqual(result.owner_name,'Alex')
        self.assertEqual(result.data['source'],'synthetic.zip')
        self.assertEqual(result.data['count'],1)
        self.assertEqual(result.media_rows[0]['file'],'activities/a.gpx')

    def test_nested_czech_export_exact_references_and_missing_metrics(self):
        result=self.export(['ID aktivity','Datum aktivity','Název aktivity','Typ aktivity','Vzdálenost','Vzdálenost','Název souboru','Média'], [['202','1. 5. 2024 08:15:00','Example','VirtualRide','2,5','','activities/route.gpx','media/photo.jpg|media/absent.jpg']], {'bundle/activities/route.gpx':'<gpx/>','bundle/media/photo.jpg':'fake','bundle/profile.csv':'Jméno,Příjmení\nDana,Private\n'}, prefix='bundle/')
        a=result.data['activities'][0]
        self.assertEqual(a['km'],2.5)
        self.assertIsNone(a['seconds'])
        self.assertEqual(result.owner_name,'Dana')
        self.assertEqual(result.media_rows[0]['file'],'bundle/activities/route.gpx')
        self.assertEqual(result.media_rows[0]['media'],['bundle/media/photo.jpg','media/absent.jpg'])
        self.assertTrue(result.media_rows[0]['virtual'])
        self.assertTrue(result.data['warnings'])

    def test_reject_unsafe_reference(self):
        with self.assertRaisesRegex(ValueError,'Unsafe'):
            self.export(['Activity ID','Activity Date','Activity Name','Activity Type','Filename'], [['303','2024-01-01','Example','Walk','../escape.gpx']])

    def test_required_values_and_errors(self):
        headers=['Activity ID','Activity Date','Activity Name','Activity Type']
        for row in [['','2024-01-01','Example','Ride'],['304','bad','Example','Ride'],['304','2024-01-01','','Ride'],['304','2024-01-01','Example',''],['304']]:
            with self.subTest(row=row), self.assertRaises(ValueError): self.export(headers,[row])
        with self.assertRaisesRegex(ValueError,'duplicate'): self.export(headers,[['304','2024-01-01','Example','Ride']]*2)
        with self.assertRaisesRegex(ValueError,'Empty'): self.export(headers,[])
        with self.assertRaisesRegex(ValueError,'locale'): self.export(['ID','Datum','Name','Sport'],[])

    def test_english_morning_and_unknown_sport(self):
        result=self.export(['Activity ID','Activity Date','Activity Name','Activity Type'],[['305','May 1, 2024, 08:15:00 AM','Example','Unfamiliar Sport']])
        self.assertEqual(result.data['activities'][0]['datetime'],'2024-05-01T08:15:00')
        self.assertEqual(result.data['activities'][0]['sport'],'Unfamiliar Sport')

    def test_numeric_validation_and_sport_aliases(self):
        headers=['Activity ID','Activity Date','Activity Name','Activity Type','Distance','Elapsed Time','Elapsed Time']
        for value in ('nan','inf','-2','oops'):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError,'row 2.*km'):
                self.export(headers,[['307','2024-01-01','Example','Run',value,'60','']])
        for english,czech in [('Run','Běh'),('Hike','Turistika'),('Swim','Plavání'),('Weight Training','Posilování'),('Nordic Ski','Běžecké lyžování')]:
            with self.subTest(sport=english):
                result=self.export(headers,[['307','2024-01-01','Example',english,'0','60','']])
                self.assertEqual(result.data['activities'][0]['sport'],czech)
                self.assertEqual(result.data['activities'][0]['elapsed'],60)

    def test_czech_metric_header_aliases(self):
        result=self.export(['ID aktivity','Datum aktivity','Název aktivity','Typ aktivity','Nastoupaná výška','Průměrný výkon ve wattech','Vybavení na aktivitu'],[['308','1. 1. 2024','Example','Jízda','12,5','80','Bike']])
        a=result.data['activities'][0]
        self.assertEqual((a['elevation'],a['power'],a['gear']),(12.5,80,'Bike'))

    def test_archive_size_bound(self):
        from unittest.mock import patch
        with patch.object(importer,'MAX_MEMBER_BYTES',32,create=True), self.assertRaisesRegex(ValueError,'size'):
            self.export(['Activity ID','Activity Date','Activity Name','Activity Type'], [['306','2024-01-01','Long example activity','Ride']])

if __name__ == "__main__":
    unittest.main()
