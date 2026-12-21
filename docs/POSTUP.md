# Opakovatelný postup: Strava ZIP → soukromý web

Tento dokument a program fungují nezávisle na konverzaci s asistentem.

## 1. Připravit vstup

Použijte úplný export vlastního účtu, nikoli export jednotlivé aktivity. ZIP musí obsahovat `activities.csv`. Ponechte ZIP v původním stavu. Zpracovávejte jen data, k nimž máte oprávnění.

Aktuální verze rozumí českým a anglickým hlavičkám. Při chybě nepřejmenovávejte sloupce naslepo: zjistěte jejich jednotky a formát nebo požádejte o doplnění importeru. Pokud požadujete pomoc, sdílejte pouze anonymizované hlavičky a umělé příklady, ne soukromý export.

## 2. Vytvořit nový přehled

1. Otevřít `Spustit.cmd` v repozitáři.
2. Vybrat ZIP.
3. Vybrat nadřazenou složku pro výstup. Aplikace navrhne novou podsložku s časem; existující složku nepřepíše.
4. Zkontrolovat jméno do záhlaví.
5. Spustit **Vytvořit přehled** a počkat na dokončení. Nezavírat aplikaci během práce.

Program ověří strukturu, zpracuje statistiky a dohledá pouze soubory přesně uvedené u aktivit. Duplicitní ID a vadné zásadní sloupce jsou chyba, nikoli důvod část aktivit tiše zahodit. Chybějící či poškozené GPS/fotografie se evidují odděleně od statistik.

## 3. Vybrat osobní fotografie

Po vytvoření kliknout **Vybrat úvodní fotky**. Procházet náhledy, případně hledat podle data či názvu. Vybrat maximálně tři snímky a uložit. Výběr se ověřuje proti aktivitám, proto se fotka nemůže připojit k jiné aktivitě jen podle podobného názvu.

Úvodní fotky jsou volitelné. Bez výběru je přehled plně funkční a galerie zůstávají u jednotlivých aktivit. Program automaticky nerozpoznává obsah snímků.

## 4. Zkontrolovat výsledek

- Počet aktivit a rozsah dat porovnat s exportem.
- Zkusit filtrovat rok a sport, otevřít detail a fotografii.
- Projít poznámky k chybějícím metrikám a médiím.
- Ověřit venkovní a virtuální jízdy odděleně.
- Výškové metry a čas: hodnoty nemusí být dostupné u všech záznamů; chybějící údaj není nula.

Diagnostika je lokálně ve složce `private`. Před sdílením hlášení odstraňte identifikátory a osobní názvy.

## 5. Běžné používání

- Offline: otevřít `Sportovni-prehled.html`.
- Mapový podklad: spustit výstupní `Spustit-prehled.cmd`, pak jej výslovně načíst tlačítkem v detailu.
- Změna fotek: v nástroji zvolit **Načíst hotový přehled** a otevřít výběr fotografií.
- Přenos na jiný počítač: kopírovat výstupní složku, ne samotný HTML soubor.

## 6. Další export

Pro novější ZIP postup zopakovat do **nové složky**. Původní přehled zůstane jako záloha. Verze 0.1 neslučuje více exportů ani nestahuje nové aktivity přes Strava API. Výběr úvodních fotografií se pro nový export provádí znovu.

## 7. Před případným zveřejněním

Zastavit se a provést samostatnou kontrolu GPS začátků/konců, fotek osob, názvů aktivit a dalších soukromých údajů. Soukromý repozitář programu není souhlas ke zveřejnění dat. Tento postup nic automaticky nepublikuje, nenastavuje GitHub Pages a neodesílá export.
