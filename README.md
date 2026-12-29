# Politikerkortet

En statisk webbplats med en profilsida per riksdagsledamot och statsråd, samt en startsida med sökning och filter. Kriterierna finns i dokumentet *Politikerkortet – kriterier för profiler och betyg*.

## Snabbstart

```bash
python pipeline/fetch_all.py --snabb      # alla ledamöter via riksdagens färdiga dataset (rekommenderas)
python pipeline/kalender.py               # kommande interpellationsdebatter, kör gärna dagligen
python pipeline/build_site.py             # bygg site/
python -m http.server -d site 8000        # titta på http://localhost:8000
```

Voteringar för avslutade riksmöten hämtas bara en gång, och filen Sagt och gjort högst en gång per dygn. Riksmöten med avklippta voteringar visas inte.

`--snabb` laddar ned voteringsdataset per riksmöte och datasetet Sagt och gjort i stället för att fråga API:et om varje person. Utan `--snabb` hämtas allt person för person, vilket tar timmar. `--limit 10` hämtar bara tio personer för att testa.

Inga externa Python-paket behövs (Python 3.9+). `python tests/test_build.py` testar bygget med påhittade personer, utan nätverk.

## Sidor

| Sida | Innehåll |
| --- | --- |
| `index.html` | Riksdagskammaren med en klickbar prick per ledamot, sök, din valkrets, topplistor, jämförelse och de politiker besökaren följer |
| `politiker.html` | Hela listan med sortering och filter. Länkar som `politiker.html#parti-s` och `#sort-motioner` öppnar ett färdigt urval |
| `partier.html` | Partierna jämförda, räknat per ledamot |
| `jamfor.html` | Två politiker sida vid sida. Adressen `jamfor.html#id1-id2` går att dela |
| `om.html` | Så räknas siffrorna, så prövas nyheter, rättelser och besökarens uppgifter |
| `p/<id>.html` | En profil per person, färdigskriven i HTML så att sökmotorer läser den |

## Före lansering

Fyll i `data/sajt.json`: adress, ansvarig utgivare, utgivningsbevis och e-post. Så länge adressen är tom ber sajten sökmotorer att inte visa den. När adressen finns skapas även `sitemap.xml` och `robots.txt`.

Annonsplatser finns på startsidan, i listan och på partisidan, aldrig på profilerna. De är dolda tills du kör `python pipeline/admin.py annonser pa`, och annonskoden läggs i elementen `annons-start`, `annons-lista` och `annons-partier`.

## Mappar

| Sökväg | Innehåll |
| --- | --- |
| `templates/` | Texten på startsidan, listan, partisidan, jämförelsen och Så arbetar vi |
| `static/` | Stil, skript och typsnitt. Kopieras till `site/assets/` |
| `pipeline/render.py` | Ritar sidhuvud, sidfot och profilsidor |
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

En person utan fil i `data/redaktionellt/` får en profil med enbart riksdagsdata, med texten att nyheter och beslut inte är prövade ännu. Lägg till en fil med samma intressent-id för att fylla i beslut, händelser och prövade nyheter. Se `0222691314314.json` som exempel. Betyget för Regelefterlevnad räknas först när alla i en rollgrupp är granskade.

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
- Närvaro räknas per riksmöte. Riksmötet som börjar efter ett val hör till den nya mandatperioden.
- Politikerna har inte kontaktats. Före publicering ska varje uppgift gå till politikern för kommentar och godkännas av ansvarig utgivare.

Riksdagsdata: Källa: Sveriges riksdag.
