# Strava · lokální sportovní přehled

Nástroj pro vytvoření soukromé webové stránky z **úplného exportu účtu Strava v ZIPu**. Statistiky jsou hlavní část; GPS trasy a fotografie doplňují detaily aktivit. Bez přihlášení ke Stravě, API klíčů nebo nahrávání exportu na server.

## Spuštění na Windows

1. Stáhněte / naklonujte celý repozitář a rozbalte jej.
2. Mějte nainstalovaný **uv** a Python s Tkinterem. `uv` při prvním spuštění připraví zamčené závislosti; instalace může vyžadovat internet.
3. Dvakrát klikněte na **`Spustit.cmd`**.
4. Vyberte původní Strava ZIP a **novou, dosud neexistující výstupní složku**.
5. Případně vyplňte jméno do záhlaví. Prázdné pole použije první jméno z `profile.csv`, pokud je dostupné.
6. Klikněte **Vytvořit přehled**. Velký archiv se může zpracovávat několik minut.
7. Otevřete přehled. Přes **Vybrat úvodní fotky** si vizuálně zvolte až tři snímky; program sám neodhaduje, zda jde o krajinu, selfie nebo screenshot.

Hotový projekt lze později načíst tlačítkem **Načíst hotový přehled** a změnit fotografie. Tento výběr se zapisuje do hotové stránky, není závislý na paměti chatu ani na browser storage.

## Co je podporované

- České a anglické hlavičky `activities.csv` z plného exportu účtu.
- Kořen archivu nebo jediná obalová složka s `activities.csv`.
- České, běžné anglické Strava a ISO datumové formáty.
- Záznamy FIT, GPX, TCX, také zabalené v GZIP.
- Dostupné obrázky, které jsou u aktivity výslovně uvedené ve sloupci Média / Media.
- Statistiky pro další sporty; známé anglické názvy se sjednotí do českého rozhraní.

**Není to import libovolného CSV nebo samostatného GPX.** Jiné jazyky hlaviček a budoucí změny exportu nejsou zaručené. Neznámá či poškozená struktura skončí s chybou místo odhadování sloupců. Více exportů se neslučuje. Každý ZIP vytváří samostatný přehled v nové složce. Videa se evidují, ale galerie zobrazuje fotografie.

## Hotová stránka

Otevřete `Sportovni-prehled.html`. Statistiky, fotografie a GPS čáry fungují bez internetu. **Při přenosu přibalte složku `assets`.** Samotný HTML soubor fotografie neobsahuje.

Pro ulice a názvy míst spusťte v hotové složce `Spustit-prehled.cmd` a v detailu klikněte **Načíst mapový podklad (internet)**. Lokální server naslouchá pouze na `127.0.0.1`; pomocné okno nechte otevřené. Zveřejnění webu se tím neprovádí. Poskytovatel map po kliknutí obdrží požadavky na viditelnou oblast a IP adresu, nikoli celý GPS soubor ani fotky. Automatické stahování ani offline přednačítání mapových dlaždic se nepoužívá.

Aktivity bez GPS nemají vymyšlenou trasu. Virtuální jízdy jsou označené. Chybějící údaje nejsou nahrazené nulou. Výškové metry a další součty zahrnují jen známé hodnoty.

## Ochrana dat

- Originální ZIP se čte, nepřepisuje se a nerozbaluje se metodou `extractall`.
- Výstup se nejprve sestaví v dočasné sousední složce; existující cílová složka se odmítne.
- Ze zmenšených kopií fotek se odstraní EXIF metadata; originály zůstávají v ZIPu.
- Soukromé poznámky, přihlašovací údaje a kontakty se do dashboardu neimportují.
- **HTML, `assets` i `private` jsou osobní data.** Obsahují názvy aktivit, polohy a fotografie. Nepatří na GitHub.
- `.gitignore` vylučuje exporty, fotografie, výstupy a pracovní data. Není náhradou kontroly `git diff --cached` před push.
- Mapový server zpřístupňuje jen HTML a obrázky, nikoli původní ZIP nebo složku `private`.

Podrobný opakovatelný postup: **[docs/POSTUP.md](docs/POSTUP.md)**.

## Příkazová řádka

Z kořene repozitáře:

```console
uv run --locked python app/builder.py "cesta/export.zip" --output "cesta/novy-prehled"
uv run --locked python app/builder.py "cesta/export.zip" --output "cesta/jiny-prehled" --name "Jana"
uv run --locked python app/gui.py
```

Python 3.11+; GUI navíc vyžaduje Tkinter. Windows je hlavní klikací prostředí. Na Linuxu/macOS lze použít CLI; pro grafické okno je potřeba fungující Tk/display. Na Windows dodaný klikací launcher vyhledává `uv`, ne osobní absolutní cestu k Pythonu.

## Testy

```console
uv run --locked python -m unittest discover -s tests -p "test_*.py"
node --test app/core.test.cjs app/media-core.test.cjs app/media-ui.test.cjs
uv run --locked --group test python tests/browser_smoke.py
```

Browser smoke používá izolovaný Edge na Windows nebo Playwright Chromium jinde. Na jiném systému nejprve:

```console
uv run --locked --group test python -m playwright install chromium
```

Testovací data jsou **výslovně syntetická**, generovaná za běhu. Repozitář neobsahuje skutečný export, fotografie ani osobní souhrny. Online podklad není potřeba pro automatické testy; browser test nesmí odesílat testované GPS oblasti do internetu.

## Struktura

- `app/importer.py` — detekce hlaviček, data, jednotky a přesné vazby souborů.
- `app/enrich_assets.py` — GPS, zjednodušení tras, fotografie a diagnostika.
- `app/builder.py` — bezpečné spojení a sestavení přehledu.
- `app/gui.py` — klikací průvodce a výběr fotek.
- `app/dashboard.template.html`, `app/media-ui.*` — lokální webové rozhraní.
- `app/local_server.py` — volitelný loopback-only prohlížeč pro mapový podklad.
- `tests/` — Python testy a browser smoke.
- `uv.lock` — reprodukovatelné verze závislostí.

Leaflet 1.9.4 je lokálně přibalený s původní licencí v `app/vendor/LEAFLET-LICENSE.txt`. Podklad OpenStreetMap vyžaduje uvedené autorství a dodržení podmínek poskytovatele. Tento nástroj není oficiálním produktem Stravy. Licence vlastního kódu pro další veřejné šíření zatím není určena.
