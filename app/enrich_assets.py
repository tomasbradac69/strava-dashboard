"""Local-only route and photo extraction from the immutable Strava export."""
import csv, io, json, math, gzip, zipfile, re, hashlib, argparse
from pathlib import Path
from datetime import datetime
from collections import Counter
import xml.etree.ElementTree as ET
import fitdecode
from PIL import Image, ImageOps, ImageDraw
try:
    from .importer import parse_csv, read_export, read_member, validate_reference, validate_archive, MAX_ARCHIVE_BYTES
except ImportError:
    from importer import parse_csv, read_export, read_member, validate_reference, validate_archive, MAX_ARCHIVE_BYTES

MAX_ROUTE_BYTES = 32 * 1024 * 1024
MAX_MEDIA_BYTES = 32 * 1024 * 1024
MAX_IMAGE_PIXELS = 40_000_000
CACHE_VERSION = 2


def read_rows(text):
    return parse_csv(text)[1]


def coordinate(lat,lon,units='degrees'):
    if units not in ('degrees','semicircles'): raise ValueError('Unknown coordinate units')
    try: lat,lon=float(lat),float(lon)
    except (ValueError,TypeError): return None
    if units=='semicircles': lat*=180/2**31; lon*=180/2**31
    if not (math.isfinite(lat) and math.isfinite(lon) and -90<=lat<=90 and -180<=lon<=180): return None
    if lat==0 and lon==0: return None
    return [lat,lon]


def downsample(segments):
    # Iterative RDP in locally projected degrees; dateline is split upstream.
    def rdp(points,tolerance):
        if len(points)<3: return points[:]
        scale=math.cos(math.radians(points[0][0])); keep={0,len(points)-1}; stack=[(0,len(points)-1)]
        while stack:
            a,b=stack.pop(); y,x=points[a][0],points[a][1]*scale
            dy,dx=points[b][0]-y,points[b][1]*scale-x; norm=dx*dx+dy*dy
            best=-1; chosen=None
            for i in range(a+1,b):
                py,px=points[i][0]-y,points[i][1]*scale-x
                t=max(0,min(1,(px*dx+py*dy)/norm)) if norm else 0
                distance=(px-t*dx)**2+(py-t*dy)**2
                if distance>best: best=distance; chosen=i
            if chosen is not None and best>tolerance*tolerance:
                keep.add(chosen); stack.extend([(a,chosen),(chosen,b)])
        return [points[i] for i in sorted(keep)]
    segments=[s for s in segments if len(s)>=2]
    if len(segments)*2>2500: raise ValueError('Too many segments to preserve endpoints within point budget')
    tolerance=0.000025
    while True:
        result=[rdp(s,tolerance) for s in segments]
        if sum(map(len,result))<=2500 and all(len(s)<=1500 for s in result): return result
        tolerance*=1.6


def parse_route(data, source_type):
    if len(data)>MAX_ROUTE_BYTES: raise ValueError('Route size limit exceeded')
    if source_type in ('gpx','tcx'):
        # Removing NUL bytes also catches UTF-16/32 DTD declarations.
        markup=data.replace(b'\x00',b'').upper()
        if b'<!DOCTYPE' in markup or b'<!ENTITY' in markup: raise ValueError('XML DTD/entity declarations are forbidden')
    groups=[]
    if source_type=='fit':
        group=[]
        with fitdecode.FitReader(io.BytesIO(data)) as reader:
            for frame in reader:
                if not isinstance(frame,fitdecode.FitDataMessage): continue
                if frame.name=='event' and frame.get_value('event',fallback=None)=='timer':
                    if group: groups.append(group); group=[]
                if frame.name=='record':
                    group.append((coordinate(frame.get_value('position_lat',fallback=None),frame.get_value('position_long',fallback=None),'semicircles'),frame.get_value('timestamp',fallback=None)))
        groups.append(group)
    elif source_type in ('gpx','tcx'):
        root=ET.fromstring(data.lstrip())
        local=lambda el:el.tag.rsplit('}',1)[-1]
        for container in root.iter():
            if local(container) not in (('trkseg','rte') if source_type=='gpx' else ('Track',)): continue
            group=[]
            for el in container:
                if local(el) not in ('trkpt','rtept','Trackpoint'): continue
                fields={local(child):child.text for child in el.iter()}
                p=coordinate(el.get('lat'),el.get('lon')) if source_type=='gpx' else coordinate(fields.get('LatitudeDegrees'),fields.get('LongitudeDegrees'))
                stamp=fields.get('time',fields.get('Time'))
                try: stamp=datetime.fromisoformat(stamp.replace('Z','+00:00')) if stamp else None
                except ValueError: stamp=None
                group.append((p,stamp))
            groups.append(group)
    else: raise ValueError('Unsupported route type: '+source_type)
    segments=[]
    for group in groups:
        segment=[]; previous_time=None
        for point,stamp in group:
            split=point is None
            if point is not None and segment:
                old=segment[-1]; dy=point[0]-old[0]; dx=point[1]-old[1]
                km=111.2*math.hypot(dy,dx*math.cos(math.radians((point[0]+old[0])/2)))
                ambiguous=bool(stamp and previous_time and ((stamp.utcoffset() is None)!=(previous_time.utcoffset() is None)))
                delta=(stamp-previous_time).total_seconds() if stamp and previous_time and not ambiguous else None
                split=ambiguous or abs(dx)>180 or km>5 or (delta is not None and (delta<=0 or delta>300 or km/max(delta,1)>0.12))
            if split:
                if len(segment)>=2: segments.append(segment)
                segment=[]
            if point is not None: segment.append(point)
            previous_time=stamp
        if len(segment)>=2: segments.append(segment)
    segments=downsample(segments)
    return dict(status='ok' if segments else 'no-gps',segments=segments,virtual=False,points=sum(map(len,segments)),sourceType=source_type)


def enrich(archive,out,rows=None,progress=None):
    """Write assets and private cache below out; returned URLs are relative to out."""
    import uuid
    archive=Path(archive); out=Path(out)
    if archive.stat().st_size>MAX_ARCHIVE_BYTES: raise ValueError('Archive size limit exceeded')
    rows=read_export(archive).media_rows if rows is None else list(rows)
    seen=set()
    for row in rows:
        if not row['id'] or row['id'] in seen: raise ValueError('Missing or duplicate activity ID')
        seen.add(row['id'])
        validate_reference(row['file'])
        for source in row['media']: validate_reference(source)
    out.mkdir(parents=True,exist_ok=True)
    emit=progress if progress is not None else lambda message: print(message,flush=True)
    assets=out/'assets'
    for folder in ('photos','thumbs','progress'): (assets/folder).mkdir(parents=True,exist_ok=True)
    def digest():
        with archive.open('rb') as stream: return hashlib.file_digest(stream,'sha256').hexdigest()
    def save(path,obj):
        temp=path.with_suffix(path.suffix+'.tmp'); temp.write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':')),encoding='utf-8'); temp.replace(path)
    before=digest(); checkpoint=assets/'progress'/'enrichment.json'
    try: cache=json.loads(checkpoint.read_text(encoding='utf-8')) if checkpoint.exists() else {}
    except (ValueError,OSError): cache={}
    if cache.get('sha256')!=before or cache.get('version')!=CACHE_VERSION: cache={'sha256':before,'version':CACHE_VERSION,'routes':{},'media':{}}
    routes=cache['routes']; media=cache['media']; by_id={}
    with zipfile.ZipFile(archive) as z:
        validate_archive(z)
        names=set(z.namelist())
        for index,row in enumerate(rows):
            member=row['file']; kind=Path(member.removesuffix('.gz')).suffix.lstrip('.').lower()
            if member and (member not in routes or routes[member]['status']=='error'):
                route=dict(status='missing',segments=[],virtual=False,points=0,sourceType=kind)
                if member in names:
                    try:
                        data=read_member(z,member,MAX_ROUTE_BYTES)
                        if member.lower().endswith('.gz'):
                            with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream: data=stream.read(MAX_ROUTE_BYTES+1)
                            if len(data)>MAX_ROUTE_BYTES: raise ValueError('Expanded route size limit exceeded')
                        route=parse_route(data,kind)
                    except Exception as exc:
                        route['status']='error'; route['error']=type(exc).__name__+': '+str(exc)
                routes[member]=route
            route=dict(routes[member]) if member else dict(status='missing',segments=[],virtual=False,points=0,sourceType='')
            route['virtual']=row['virtual']; route.pop('error',None)
            photos=[]; media_counts=Counter()
            for source in row['media']:
                key=str(uuid.uuid5(uuid.NAMESPACE_URL,source))
                cached=media.get(source,{})
                if cached.get('status')=='ok' and (not (assets/'photos'/f'{key}.jpg').is_file() or not (assets/'thumbs'/f'{key}.jpg').is_file()): media.pop(source,None)
                if source not in media:
                    item={'source':source,'status':'missing'}
                    if source in names:
                        if Path(source).suffix.lower() in ('.mp4','.mov','.avi','.m4v','.webm'):
                            item['status']='video'
                        else:
                            try:
                                key=str(uuid.uuid5(uuid.NAMESPACE_URL,source))
                                with Image.open(io.BytesIO(read_member(z,source,MAX_MEDIA_BYTES))) as original:
                                    if original.width*original.height>MAX_IMAGE_PIXELS: raise ValueError('Image pixel size limit exceeded')
                                    image=ImageOps.exif_transpose(original).convert('RGB')
                                    image.info.clear()
                                    image.thumbnail((1600,1600))
                                    image.save(assets/'photos'/f'{key}.jpg',quality=86,optimize=True)
                                    image.thumbnail((360,360)); image.save(assets/'thumbs'/f'{key}.jpg',quality=80,optimize=True)
                                item.update(status='ok',src=f'assets/photos/{key}.jpg',thumb=f'assets/thumbs/{key}.jpg')
                            except Exception as exc: item.update(status='error',error=type(exc).__name__+': '+str(exc))
                    media[source]=item
                item=media[source]; media_counts[item['status']]+=1
                if item['status']=='ok': photos.append({k:item[k] for k in ('src','thumb','source')})
            by_id[row['id']]={'route':route,'photos':photos,'mediaMissing':media_counts['missing'],'mediaErrors':media_counts['error'],'videos':media_counts['video']}
            if (index+1)%25==0:
                cache['completedRows']=index+1; save(checkpoint,cache); emit(f'Processed {index+1}/{len(rows)} rows; routes={len(routes)} media={len(media)}')
    cache['completedRows']=len(rows); save(checkpoint,cache)
    after=digest()
    if before!=after: raise RuntimeError('Source ZIP changed during processing')
    summary=dict(activities=len(rows),uniqueRouteFiles=len(routes),routeStatus=dict(Counter(v['route']['status'] for v in by_id.values())),routeSourceTypes=dict(Counter(v['sourceType'] for v in routes.values())),virtualActivities=sum(r['virtual'] for r in rows),activitiesWithPhotos=sum(bool(v['photos']) for v in by_id.values()),photoAssociations=sum(len(v['photos']) for v in by_id.values()),uniquePhotos=sum(v['status']=='ok' for v in media.values()),videos=sum(v['status']=='video' for v in media.values()),uniqueMediaMembers=len(media),mediaStatus=dict(Counter(v['status'] for v in media.values())),routePoints=sum(v['route']['points'] for v in by_id.values()),csvRowsWithMedia=sum(bool(r['media']) for r in rows))
    payload={'byId':by_id,'summary':summary}
    report={'sourceSha256Before':before,'sourceSha256After':after,'sourceUnchanged':True,'summary':summary,'routeIssues':[dict(source=k,**v) for k,v in routes.items() if v['status'] in ('error','missing')],'mediaIssues':[v for v in media.values() if v['status']!='ok'],'routeSplitPolicy':'Preserve XML segments; split missing/invalid coordinates, FIT timer events, longitude jumps >180 degrees, distance >5 km, time gaps >300 s, non-increasing time, speed >120 m/s. Drop singleton segments; RDP <=2500 points total.'}
    save(out/'enriched-assets.json',payload); save(out/'asset-report.json',report)
    emit(json.dumps(summary,ensure_ascii=False))
    return payload


def contact_sheet(rows,payload,base,limit=40,selected=None):
    base=Path(base); years={}
    for row in rows:
        if row['sport']!='Jízda': continue
        photos=payload['byId'][row['id']]['photos']
        if not photos: continue
        year=re.search(r'\b(?:19|20)\d{2}\b',row['date'])
        year=year.group() if year else 'unknown'
        for photo in photos:
            years.setdefault(year,[]).append(dict(activityId=row['id'],activityName=row['name'],activityDate=row['date'],year=year,photoKey=Path(photo['src']).stem,**photo))
    if selected is None:
        buckets=[]
        for year in sorted(years):
            items=years[year]; n=min(len(items),max(1,math.ceil(limit/max(1,len(years)))))
            buckets.append([items[min(len(items)-1,int((i+0.5)*len(items)/n))] for i in range(n)])
        chosen=[]
        while buckets and len(chosen)<limit:
            for bucket in buckets:
                if bucket and len(chosen)<limit: chosen.append(bucket.pop(0))
            buckets=[b for b in buckets if b]
    else:
        mapping={item['photoKey']:item for bucket in years.values() for item in bucket}
        chosen=[mapping[key] for key in selected]
    width=1500; cellw=300; cellh=230
    sheet=Image.new('RGB',(width,max(1,math.ceil(len(chosen)/5))*cellh),'#111827'); draw=ImageDraw.Draw(sheet)
    for i,item in enumerate(chosen):
        item['label']=f'P{i+1:02d}'
        x=(i%5)*cellw; y=(i//5)*cellh
        with Image.open(base/item['src']) as im:
            im.thumbnail((290,180)); sheet.paste(im,(x+(cellw-im.width)//2,y))
        draw.text((x+5,y+183),f"{item['label']}  {item['year']}  ID {item['activityId']}",fill='white')
        draw.text((x+5,y+200),item['photoKey'],fill='white')
    (base/'assets').mkdir(parents=True,exist_ok=True)
    sheet.save(base/'assets/contact-sheet.jpg',quality=92)
    (base/'assets/contact-manifest.json').write_text(json.dumps(chosen,ensure_ascii=False,indent=2),encoding='utf-8')
    return chosen


if __name__=='__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--archive',type=Path,required=True); parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args(); enrich(args.archive,args.out)
