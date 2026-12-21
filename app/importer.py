"""Local, positional CSV ingestion for Czech and English Strava exports."""
import csv
import io
import math
import re
import zipfile
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


# Limits apply before decompression; no archive member is extracted to disk.
MAX_MEMBER_BYTES = 64 * 1024 * 1024
MAX_ARCHIVE_BYTES = 8 * 1024 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 100000
MAX_EXPANDED_BYTES = 32 * 1024 * 1024 * 1024


def validate_reference(name):
    if name and (name.startswith('/') or '\\' in name or ':' in name or any(p in ('','..','.') for p in name.split('/')) or any(ord(c)<32 for c in name)):
        raise ValueError('Unsafe archive reference: '+repr(name))
    return name


def validate_archive(archive):
    infos=archive.infolist()
    if len(infos)>MAX_ARCHIVE_MEMBERS or sum(i.file_size for i in infos)>MAX_EXPANDED_BYTES:
        raise ValueError('Archive size limit exceeded')
    names=[i.filename for i in infos]
    if len(names)!=len(set(names)): raise ValueError('Duplicate ZIP member names')


def read_member(archive, name, limit=None):
    validate_reference(name)
    limit=MAX_MEMBER_BYTES if limit is None else limit
    info=archive.getinfo(name)
    if info.file_size>limit: raise ValueError('ZIP member size limit exceeded')
    with archive.open(info) as stream: data=stream.read(limit+1)
    if len(data)>limit: raise ValueError('ZIP member size limit exceeded')
    return data


@dataclass
class Export:
    data: dict
    media_rows: list
    owner_name: str = ''


def parse_date(value):
    value = value.strip()
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00'))
    except ValueError:
        pass
    match = re.fullmatch(r'([A-Za-z]{3}) (\d{1,2}), (\d{4}), (\d{1,2}):(\d{2}):(\d{2}) (AM|PM)', value)
    if match:
        month, day, year, hour, minute, second, period = match.groups()
        months = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
        if month in months and 1 <= int(hour) <= 12:
            return datetime(int(year), months.index(month)+1, int(day), int(hour)%12+(12 if period=='PM' else 0), int(minute), int(second))
    match = re.fullmatch(r'(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})(?:\s+(\d{1,2}):(\d{2})(?::(\d{2}))?)?', value)
    if match:
        day, month, year, hour, minute, second = match.groups()
        return datetime(int(year), int(month), int(day), int(hour or 0), int(minute or 0), int(second or 0))
    raise ValueError('Unsupported or invalid activity date: '+value)


def parse_csv(text):
    reader = csv.reader(io.StringIO(text.lstrip('\ufeff')))
    headers = next(reader, [])
    aliases = {'id':('Activity ID','ID aktivity'), 'date':('Activity Date','Datum aktivity'), 'name':('Activity Name','Název aktivity'), 'sport':('Activity Type','Typ aktivity'), 'km':('Distance','Vzdálenost'), 'elapsed':('Elapsed Time','Uplynulý čas'), 'seconds':('Moving Time','Aktivní čas'), 'speed':('Average Speed','Průměrná rychlost'), 'elevation':('Elevation Gain','Nastoupané metry','Nastoupaná výška'), 'hr':('Average Heart Rate','Průměrná tepová frekvence'), 'power':('Average Watts','Průměrný výkon','Průměrný výkon ve wattech'), 'gear':('Activity Gear','Vybavení aktivity','Vybavení na aktivitu'), 'file':('Filename','Název souboru'), 'media':('Media','Média')}
    positions = {key:[i for i,h in enumerate(headers) if h.strip() in names] for key,names in aliases.items()}
    for key in ('id','date','name','sport'):
        if not positions[key]: raise ValueError('Unsupported CSV locale or missing required header: '+aliases[key][0])
    activities=[]; media_rows=[]; seen=set()
    sports={'Run':'Běh','Hike':'Turistika','Swim':'Plavání','Weight Training':'Posilování','WeightTraining':'Posilování','Nordic Ski':'Běžecké lyžování','NordicSki':'Běžecké lyžování','Ride':'Jízda','Virtual Ride':'Virtuální jízda','VirtualRide':'Virtuální jízda','Walk':'Chůze','Alpine Ski':'Alpské lyžování','AlpineSki':'Alpské lyžování'}
    for line,row in enumerate(reader, 2):
        if len(row)!=len(headers): raise ValueError(f'CSV row {line}: column count mismatch')
        def field(key, last=False):
            indexes=positions[key]
            return row[indexes[-1 if last else 0]].strip() if indexes else ''
        def number(key, last=False):
            value=field(key,last)
            if not value: return None
            try: result=float(value.replace('\u00a0','').replace(' ','').replace(',','.'))
            except ValueError: raise ValueError(f'CSV row {line}: invalid {key} number') from None
            if not math.isfinite(result) or result<0: raise ValueError(f'CSV row {line}: invalid {key} number')
            return result
        aid=field('id')
        if not aid or aid in seen: raise ValueError(f'CSV row {line}: missing or duplicate activity ID')
        seen.add(aid)
        for required in ('name','sport'):
            if not field(required): raise ValueError(f'CSV row {line}: missing required {required}')
        try: date=parse_date(field('date'))
        except ValueError as exc: raise ValueError(f'CSV row {line}: {exc}') from None
        sport=sports.get(field('sport'),field('sport'))
        km=number('km',True)
        if len(positions['km'])>1 and km is not None: km/=1000
        elif km is None: km=number('km')
        speed=number('speed')
        activities.append(dict(id=aid,date=date.date().isoformat(),datetime=date.isoformat(),name=field('name'),sport=sport,km=km,seconds=number('seconds'),elapsed=number('elapsed',bool(field('elapsed',True))),elevation=number('elevation'),speed=speed*3.6 if speed is not None else None,hr=number('hr'),power=number('power'),gear=field('gear')))
        media_rows.append(dict(id=aid,file=field('file'),media=[p.strip() for p in field('media').split('|') if p.strip()],sport=sport,virtual='virtu' in sport.casefold(),date=date.date().isoformat(),name=field('name')))
    if not activities: raise ValueError('Empty activity export')
    return activities, media_rows


def read_export(path):
    path=Path(path)
    if path.stat().st_size>MAX_ARCHIVE_BYTES: raise ValueError('Archive size limit exceeded')
    warnings=[]
    with zipfile.ZipFile(path) as archive:
        validate_archive(archive)
        names=set(archive.namelist())
        candidates=[n for n in names if n=='activities.csv' or (n.count('/')==1 and n.endswith('/activities.csv'))]
        if 'activities.csv' in names: csv_name='activities.csv'
        elif len(candidates)==1: csv_name=candidates[0]
        else: raise ValueError('Missing or ambiguous activities.csv (root or single containing directory required)')
        prefix=csv_name.removesuffix('activities.csv')
        activities, media_rows=parse_csv(read_member(archive,csv_name).decode('utf-8-sig'))
        def resolve(reference):
            validate_reference(reference)
            if not reference or reference in names: return reference
            if prefix and prefix+reference in names: return prefix+reference
            warnings.append('Referenced archive member is missing: '+reference)
            return reference
        for row in media_rows:
            row['file']=resolve(row['file']); row['media']=[resolve(p) for p in row['media']]
        owner=''; profile_name=prefix+'profile.csv'
        if profile_name in names:
            rows=csv.reader(io.StringIO(read_member(archive,profile_name).decode('utf-8-sig')))
            headers=next(rows,[]); profile=next(rows,[])
            for name in ('First Name','Jméno'):
                if name in headers and headers.index(name)<len(profile): owner=profile[headers.index(name)].strip(); break
    dates=[a['date'] for a in activities]
    missing={key:sum(a[key] is None for a in activities) for key in ('km','seconds','elapsed','elevation','speed','hr','power')}
    return Export(dict(activities=activities,count=len(activities),firstDate=min(dates),lastDate=max(dates),missing=missing,warnings=list(dict.fromkeys(warnings)),source=path.name),media_rows,owner)
