# Politikerkortet

En statisk webbplats med en profilsida per riksdagsledamot och statsråd, samt en startsida med sökning och filter. Kriterierna finns i dokumentet *Politikerkortet – kriterier för profiler och betyg*.

## Snabbstart

```bash
python pipeline/fetch_all.py --snabb      # alla ledamöter via riksdagens färdiga dataset (rekommenderas)
python pipeline/kalender.py               # kommande interpellationsdebatter, kör gärna dagligen
python pipeline/build_site.py             # bygg site/
python -m http.server -d site 8000        # titta på http://localhost:8000
```

`--snabb` laddar ned voteringsdataset per riksmöte och datasetet Sagt och gjort i stället för att fråga API:et om varje person. Utan `--snabb` hämtas allt person för person, vilket tar timmar. `--limit 10` hämtar bara tio personer för att testa.

Inga externa Python-paket behövs (Python 3.9+). `python tests/test_build.py` testar bygget med påhittade personer, utan nätverk.

## Mappar

| Sökväg | Innehåll |
| --- | --- |
| `templates/index.html` | Startsidan: lista, sökning, filter på parti, roll, valkrets och utskott, sortering på närvaro och aktivitet |
| `templates/partier.html` | Partisidan: närvaro, partilinje och riksdagsarbete per parti |
| `templates/profil.html` | Mallen för varje profilsida |
| `pipeline/riksdagen.py` | Anrop mot riksdagens öppna data |
| `pipeline/fetch_all.py` | Hämtar alla tjänstgörande ledamöter och personerna i `data/extra_personer.json` |
| `pipeline/voteringar.py` | Alla voteringar per riksmöte: närvaro och röster mot partilinjen. Sparas i `data/voteringar/` |
| `pipeline/sagt_och_gjort.py` | Fyller i motioner, frågor, interpellationer, anföranden och talartid från datasetet Sagt och gjort |
| `pipeline/kalender.py` | Kommande interpellationsdebatter kopplade till den som frågar och statsrådet som svarar. Sparas i `data/kalender.json` |
| `pipeline/build_site.py` | Slår ihop riksdagsdata och redaktionellt innehåll, räknar betyg och bygger `site/` |
| `pipeline/score.py` | Percentilbetyg 1–99 och vikter för beslut |
| `pipeline/admin.py` | Administratörsinställningar, till exempel porträtt av eller på |
| `data/riksdagen/` | Hämtad grunddata, en fil per person |
| `data/voteringar/`, `data/oversikt.json`, `data/kalender.json` | Hämtad data om voteringar, mandat och kalender |
| `data/redaktionellt/` | Granskat innehåll per person: beslut, händelser, prövade nyheter, uppdrag |
| `data/arendekatalog.json` | Vikter och visningstider för beslut |
| `site/` | Den färdiga sajten att ladda upp till en webbserver |

## Porträtt

Profilerna visar riksdagens officiella porträtt med texten "Foto: Sveriges riksdag". Stäm av bildrätten med riksdagsinformation innan sajten publiceras.

Dölj alla porträtt på en gång:

```bash
python pipeline/admin.py portratt av   # eller: portratt pa
```

Kommandot ändrar bara `site/settings.js`. Ladda upp den filen så gäller ändringen alla sidor direkt, utan ombyggnad. En knapp på själva webbplatsen kräver inloggning och en server som sparar inställningen, och det har den här statiska versionen inte.

## Redaktionellt innehåll

En person utan fil i `data/redaktionellt/` får en profil med enbart riksdagsdata, märkt "Endast riksdagsdata". Lägg till en fil med samma intressent-id för att fylla i beslut, händelser och prövade nyheter. Se `0222691314314.json` som exempel. Betyget för Regelefterlevnad räknas först när alla i en rollgrupp är granskade.

## Bevakning och granskningskö

Nyheter och beslut hämtas aldrig direkt till profilerna. Bevakningen hittar kandidater, och en redaktör prövar dem.

```bash
python pipeline/bevakning.py                 # hämtar kandidater till data/granskningsko/
python pipeline/granska.py lista             # visar nya kandidater med id
python pipeline/granska.py avfarda <id> "Dubblett"
python pipeline/granska.py logga <id> --utfall "Tas inte med" --skal "Politiskt vägval (prövningsfråga 3)."
python pipeline/build_site.py
```

Bevakningen söker i riksdagens dokument från konstitutionsutskottet och i nyhetsflödena i `data/bevakning_kallor.json`. Den sparar bara datum, källa, rubrik och länk. Flöden visar bara de senaste artiklarna, så kör bevakningen dagligen. Beslut och händelser skriver du in för hand i den redaktionella filen, med egen formulering enligt kriterierna.

## Begränsningar

- Transparens och Faktasäkerhet är inte kopplade till någon källa än.
- Riksmöten som bara delvis ligger inom en mandatperiod räknas helt.
- Politikerna har inte kontaktats. Före publicering ska varje uppgift gå till politikern för kommentar och godkännas av ansvarig utgivare.

Riksdagsdata: Källa: Sveriges riksdag.
