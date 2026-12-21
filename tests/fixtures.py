"""Synthetic export factories only. Never copy a real export into tests."""
import csv,io,zipfile
from PIL import Image


def make_export(path,language='en'):
    if language=='en':
        headers=['Activity ID','Activity Date','Activity Name','Activity Type','Distance','Distance','Moving Time','Elapsed Time','Elevation Gain','Average Speed','Filename','Media']
        rows=[['1001','May 1, 2024, 8:15:00 AM','Example <ride>','Ride','1.25','1250','300','360','12','4.1666667','activities/test.gpx','media/photo.jpg'],['1002','May 2, 2024, 9:15:00 AM','Example indoor','Virtual Ride','2','2000','600','650','','3.3333333','','']]
        profile='First Name,Last Name\nExample,Rider\n'
    else:
        headers=['ID aktivity','Datum aktivity','Název aktivity','Typ aktivity','Vzdálenost','Vzdálenost','Aktivní čas','Uplynulý čas','Nastoupaná výška','Průměrná rychlost','Název souboru','Média']
        rows=[['1001','1. 5. 2024 8:15:00','Example <ride>','Jízda','1,25','1250','300','360','12','4.1666667','activities/test.gpx','media/photo.jpg'],['1002','2. 5. 2024 9:15:00','Example indoor','Virtuální jízda','2','2000','600','650','','3.3333333','','']]
        profile='Jméno,Příjmení\nExample,Rider\n'
    stream=io.StringIO();writer=csv.writer(stream);writer.writerow(headers);writer.writerows(rows)
    image=io.BytesIO();Image.new('RGB',(800,400),'#e36a35').save(image,format='JPEG')
    with zipfile.ZipFile(path,'w') as archive:
        archive.writestr('activities.csv',stream.getvalue())
        archive.writestr('profile.csv',profile)
        archive.writestr('activities/test.gpx','<gpx><trk><trkseg><trkpt lat="48.85" lon="2.29"/><trkpt lat="48.851" lon="2.291"/></trkseg></trk></gpx>')
        archive.writestr('media/photo.jpg',image.getvalue())
    return path
