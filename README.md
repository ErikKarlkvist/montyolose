# Yolobot

Ett spel där Claude förvaltar en **papperportfölj** på 10 000 låtsaskronor på Stockholmsbörsen och de amerikanska börserna. Allt är simulerat och bokförs i CSV och SQLite. **Inga riktiga order läggs någonsin, och inget här är investeringsråd.**

Målet är 1 000 kr vinst på en kalendermånad efter avgifter och, viktigare, att slå OMXS30 och S&P 500. Ingen AI behövs för datan: skripten hämtar gratis kurser, nyheter och insynsaffärer. Claude fattar besluten i schemalagda rundor och visar läget i en panel, en artefakt på claude.ai med fyra botar och teman att välja mellan.

**Se den live:** [Yolobot-panelen på claude.ai](https://claude.ai/artifact/2i1goWpqmkhTj1TmJvifd7). Den uppdateras vid varje beslutsrunda, sex gånger per vardag.

## Så hänger det ihop

```
cron  ──> tick.py (var 15:e min när en börs är öppen)
            hämtar kurser, nyheter, insyn, makro
            fyller väntande order, kollar stopp, loggar triggers
            väcker en extra Claude-runda vid stark trigger (bot/wake.py)

Claude (schemalagd uppgift, 6 rundor per dag)
            q.py ──> läget på ca 40 rader
            trade.py ──> order, dagbok och botens repliker
            report.py ──> dashboard/data.json
            Artifact-verktyget ──> panelen på claude.ai
```

## Kom igång

Du behöver macOS eller Linux, Python 3.12 och [Claude Code](https://claude.com/claude-code) inloggat med ett claude.ai-konto. Panelen och de schemalagda rundorna förutsätter Claude-appen på datorn.

### 1. Installera

```bash
git clone https://github.com/ErikKarlkvist/montyolose.git yolobot
cd yolobot
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### 2. Första körningen

```bash
.venv/bin/python tick.py --force   # hämtar data nu, oavsett börstid, och skapar data/
.venv/bin/python q.py              # läget på ca 40 rader
.venv/bin/python trade.py status
.venv/bin/python report.py         # bygger dashboard/data.json till panelen
```

`data/` skapas av skripten och ingår inte i repot. Portföljen startar på 10 000 kr.

### 3. Schemalägg datan (cron)

Lägg in i `crontab -e` och byt sökvägen mot din:

```
*/15 9-22 * * 1-5 cd /SÖKVÄG/yolobot && .venv/bin/python tick.py >> data/cron.log 2>&1
45 8 * * 1-5 cd /SÖKVÄG/yolobot && .venv/bin/python tick.py --force >> data/cron.log 2>&1
45 8-11 * * 0,6 cd /SÖKVÄG/yolobot && .venv/bin/python tick.py --force >> data/cron.log 2>&1
45 22 * * 1-5 cd /SÖKVÄG/yolobot && .venv/bin/python learn.py >> data/cron.log 2>&1
```

Ticken gör ingenting när båda börserna är stängda. Raderna med `--force` samlar nyheter och insyn före öppning. Datorn måste vara vaken: på en Mac håller `caffeinate -s` den vaken så länge laddaren sitter i.

### 4. Publicera panelen som en Claude-artefakt

Panelen är `dashboard/index.html`. Den läser `data.json` som publiceras bredvid den.

1. Starta Claude Code i mappen: `claude`. Claude läser `CLAUDE.md` och kan då spelets regler och kommandon.
2. Be Claude publicera panelen, till exempel: *"Kör report.py och publicera dashboard/index.html som en ny artefakt med data.json bredvid."* Claude publicerar med Artifact-verktyget: `file_path` = `dashboard/index.html` och `files` = `{"data.json": "dashboard/data.json"}`.
3. Du får en länk av formen `https://claude.ai/artifact/...`. Klistra in den överst i `CLAUDE.md` (raden "Instrumentpanel") och i rundans prompt (steg 5), så uppdaterar alla sessioner samma panel.
4. Artefakten är privat från början. Dela den via menyn Share på sidan om andra ska se den.

Artefakter körs i en låst ram och kan inte hämta data utifrån. Panelen ändras därför bara när Claude publicerar den, alltså vid rundorna eller när du ber om det. Sidan kollar sin egen `data.json` var 5:e minut, så en öppen flik får nya publiceringar.

I panelen kan du byta bot och tema (Termy, Archy, Spacy, Monty), flytta vyer genom att dra i ⠿, ändra bredd i högerkanten och dölja vyer under "Inställningar". Allt sparas i din webbläsare.

### 5. Schemalägg beslutsrundorna

Skapa en schemalagd uppgift i Claude-appen (fliken Code, Scheduled) med prompten i [`docs/beslutsrunda.md`](docs/beslutsrunda.md) och byt sökvägar och artefaktlänk mot dina. Vi kör den 09:45, 12:45, 15:45, 16:45, 18:45 och 20:45 mån–fre. Varje runda hämtar färsk data, bedömer triggers mot `STRATEGY.md`, lägger eventuella order med `trade.py`, skriver dagbok och repliker och publicerar panelen.

### 6. Extra rundor (valfritt)

`bot/wake.py` startar `claude -p` i bakgrunden när ticken hittar en stark trigger, högst 3 gånger per dag. Från cron kommer Claude Code inte alltid åt inloggningen i nyckelringen. Kör i så fall `claude setup-token` och ge token till cron-miljön. Loggarna hamnar i `data/wake_logs/`.

## Kommandon

```bash
.venv/bin/python q.py                       # läget. Börja alltid här
.venv/bin/python q.py ticker SAAB-B 10      # en aktie: kurs, händelser, nyheter, insyn, blankning, rapport
.venv/bin/python q.py news NVDA 3           # rubriker med id
.venv/bin/python q.py read <id>             # brödtext för en nyhet
.venv/bin/python trade.py buy VOLV-B.ST 10 "motivering"
.venv/bin/python trade.py cert bull NVDA 3 1500 "motivering"
.venv/bin/python trade.py sell <ticker|id> all "motivering"
.venv/bin/python trade.py note "dagboksrad"
.venv/bin/python trade.py bot "status" "plan" "fx|meme"
.venv/bin/python learn.py                   # vilka signaler som fungerat
```

Order fylls vid nästa tick när marknaden är öppen, med 0,05 % slippage, Avanza Mini-courtage och 0,25 % växling för USA. Riskreglerna i `bot/config.py` stoppar order som bryter mot dem.

## Filer

| Fil | Vad |
|---|---|
| `tick.py` | Data, fyllningar, stopp, signaler, triggers, väckning |
| `trade.py` | Order, dagbok och botens repliker, med riskkontroller |
| `report.py` | Bygger `dashboard/data.json` |
| `q.py` | Korta svar ur all data, för Claude |
| `learn.py` | Mäter vad som hände efter varje signaltyp |
| `bot/` | Konfiguration, öppettider, datakällor, bokföring, derivatsimulering, lagring, väckning |
| `dashboard/index.html` | Panelen (artefakten) |
| `CLAUDE.md` | Instruktioner till Claude: regler, kommandon, hur panelen uppdateras |
| `STRATEGY.md` | Gällande strategi |
| `FEATURE_REQUESTS.md` | Önskelista |
| `docs/beslutsrunda.md` | Prompten för den schemalagda beslutsrundan |
| `lekstugan.html` | Tidig skiss av systemet och budgetnivåerna |

## Ärligt om resultatet

Kurserna kommer från Yahoo Finance och kan vara upp till 15 minuter fördröjda. Certifikat, mini futures och optioner simuleras från underliggande kurs och är uppskattningar, inte emittentens riktiga priser. Hela poängen är att ta reda på om strategin går plus och slår index efter avgifter, så resultatet ska redovisas även när det är dåligt.
