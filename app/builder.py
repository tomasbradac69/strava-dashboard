"""Build a portable local dashboard. No remote calls; never modifies its input ZIP."""
from pathlib import Path
import argparse
import json
import shutil
import tempfile

APP=Path(__file__).resolve().parent
VERSION=1


def select_hero(data,selections):
    if len(selections)>3:
        raise ValueError('Vyberte nejvýše tři úvodní fotografie.')
    by_id={a['id']:a for a in data['activities']}
    featured=[];seen=set()
    for selection in selections:
        aid=selection.get('activityId')
        activity=by_id.get(aid)
        photo=next((p for p in activity.get('photos',[]) if p['src']==selection.get('src')),None) if activity else None
        if photo is None:
            raise ValueError('Úvodní fotografie nepatří k uvedené aktivitě.')
        if photo['src'] in seen:
            raise ValueError('Úvodní fotografie se nesmějí opakovat.')
        seen.add(photo['src'])
        featured.append(dict(photo,activityId=aid,name=activity['name'],date=activity['date']))
    return featured


def merge_assets(data,enriched,owner_name,selections):
    by_id=enriched.get('byId',{})
    if set(by_id)!={a['id'] for a in data['activities']}:
        raise ValueError('GPS a fotografie neodpovídají seznamu aktivit.')
    result=dict(data)
    result['activities']=[dict(a,**{k:v for k,v in by_id[a['id']].items() if k in ('route','photos','mediaMissing','mediaErrors','videos')}) for a in data['activities']]
    result['ownerName']=owner_name.strip()
    result['assetSummary']=enriched.get('summary',{})
    result['warnings']=list(data.get('warnings',[]))
    missing=result['assetSummary'].get('mediaStatus',{}).get('missing',0)
    if missing:
        result['warnings'].append(f'Export odkazuje na {missing} mediálních souborů, které v ZIPu chybí.')
    if result['assetSummary'].get('videos',0):
        result['warnings'].append('Videa nejsou součástí galerie fotografií.')
    result['heroPhotos']=select_hero(result,selections)
    return result


def render(data):
    template=(APP/'dashboard.template.html').read_text(encoding='utf-8')
    resources={'LEAFLET_CSS':'vendor/leaflet.css','LEAFLET_JS':'vendor/leaflet.js','MEDIA_CSS':'media-ui.css','MEDIA_JS':'media-ui.js'}
    for key,filename in resources.items():
        token='__'+key+'__'
        if template.count(token)!=1:
            raise ValueError('Neplatná šablona: '+token)
        content=(APP/filename).read_text(encoding='utf-8').replace('//# sourceMappingURL=leaflet.js.map','')
        if '</script' in content.lower() or '</style' in content.lower():
            raise ValueError('Neplatný lokální prostředek: '+filename)
        template=template.replace(token,content)
    if template.count('__STRAVA_DATA__')!=1:
        raise ValueError('V šabloně chybí jednoznačné místo pro data.')
    payload=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':'))
    payload=payload.replace('<',r'\u003c').replace('>',r'\u003e').replace('&',r'\u0026')
    return template.replace('__STRAVA_DATA__',payload)


def atomic_text(path,text):
    path=Path(path)
    temporary=path.with_name(path.name+'.pending')
    temporary.write_text(text,encoding='utf-8')
    temporary.replace(path)


def load_output(folder):
    folder=Path(folder).resolve()
    manifest=json.loads((folder/'private/dashboard-data.json').read_text(encoding='utf-8'))
    if manifest.get('version')!=VERSION:
        raise ValueError('Nepodporovaná verze uloženého přehledu.')
    return manifest['data']


def set_hero(folder,selections):
    folder=Path(folder).resolve()
    data=load_output(folder)
    data['heroPhotos']=select_hero(data,selections)
    html=render(data)
    atomic_text(folder/'Sportovni-prehled.html',html)
    atomic_text(folder/'private/dashboard-data.json',json.dumps({'version':VERSION,'data':data},ensure_ascii=False,separators=(',',':')))
    return folder/'Sportovni-prehled.html'


def build_export(source,destination,owner_name=None,progress=print):
    from importer import read_export
    from enrich_assets import enrich
    source=Path(source).resolve();destination=Path(destination).resolve()
    if not source.is_file():
        raise ValueError('Vybraný ZIP neexistuje.')
    if destination.exists():
        raise ValueError('Cílová složka již existuje. Vyberte novou, aby se nepřepsala starší data.')
    progress('Kontroluji strukturu exportu…')
    exported=read_export(source)
    destination.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix='.strava-build-',dir=destination.parent))
    try:
        progress('Zpracovávám GPS a fotografie. U velkého exportu to může trvat několik minut…')
        enriched=enrich(source,stage/'private',rows=exported.media_rows,progress=progress)
        (stage/'assets').mkdir()
        for kind in ('photos','thumbs'):
            shutil.move(stage/'private/assets'/kind,stage/'assets'/kind)
        name=exported.owner_name if owner_name is None else owner_name
        data=merge_assets(exported.data,enriched,name,[])
        atomic_text(stage/'Sportovni-prehled.html',render(data))
        atomic_text(stage/'private/dashboard-data.json',json.dumps({'version':VERSION,'data':data},ensure_ascii=False,separators=(',',':')))
        (stage/'viewer').mkdir()
        shutil.copy2(APP/'local_server.py',stage/'viewer/local_server.py')
        shutil.copy2(APP/'viewer-launch.cmd',stage/'Spustit-prehled.cmd')
        shutil.copy2(APP/'vendor/LEAFLET-LICENSE.txt',stage/'viewer/LEAFLET-LICENSE.txt')
        atomic_text(stage/'JAK-OTEVRIT.txt','Otevřete Sportovni-prehled.html. Fotografie vyžadují sousední složku assets.\nPro volitelný internetový podklad použijte Spustit-prehled.cmd a tlačítko v detailu.\nServer je dostupný jen na tomto počítači. Žádné připojení ke Stravě.\nÚvodní fotografie vyberete v aplikaci tlačítkem Vybrat úvodní fotky.\nGPS a fotografie jsou soukromé; před sdílením proveďte kontrolu obsahu.\nSložka private obsahuje pracovní osobní data; nikdy ji nenahrávejte na GitHub.\n')
        # The target must still be absent; never replace someone else's new folder.
        if destination.exists():
            raise ValueError('Cílová složka mezitím vznikla; bezpečně končím bez přepsání.')
        stage.rename(destination)
        progress('Hotovo: '+str(destination/'Sportovni-prehled.html'))
        return destination/'Sportovni-prehled.html'
    except BaseException:
        if stage.exists():shutil.rmtree(stage)
        raise


def main():
    parser=argparse.ArgumentParser(description='Lokální přehled z českého/anglického Strava exportu.')
    parser.add_argument('zip',type=Path)
    parser.add_argument('--output',type=Path,required=True,help='Nová dosud neexistující složka')
    parser.add_argument('--name',default=None,help='Jméno v záhlaví; jinak první jméno z profilu')
    args=parser.parse_args()
    try:build_export(args.zip,args.output,args.name)
    except (ValueError,OSError) as exc:parser.exit(1,f'Chyba: {exc}\n')


if __name__=='__main__':main()
