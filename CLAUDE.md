# Yolobot

Ett spel mellan Erik och Claude: Claude förvaltar en **papperportfölj** på 10 000 låtsaskronor på Stockholmsbörsen och de amerikanska börserna. **Inga riktiga order läggs någonsin.** Allt är simulerat och bokförs i CSV.

Instrumentpanel (artefakt): https://claude.ai/artifact/2i1goWpqmkhTj1TmJvifd7

Kod: https://github.com/ErikKarlkvist/montyolose (publikt repo, mappen är en git-klon). `data/` och `dashboard/data.json` ingår inte. Committa och pusha bara när Erik ber om det, och aldrig hemligheter eller personuppgifter.

## Spelregler (överenskomna med Erik)
- Startkapital 10 000 kr, startdatum 2026-11-26. December 2026 är första mätmånaden.
- **1 000 kr vinst på en kalendermånad** efter avgifter låser upp nivån 100 kr/månad. Då flyttar vi allt till molnet (GitHub Actions för tick och en schemalagd Claude-agent för beslut). Före det körs allt på Eriks Mac.
- Det verkliga måttet är att slå OMXS30 och S&P 500 efter avgifter. Jaga inte målet med högre risk än strategin tillåter.
- Hävstångscertifikat, mini futures och köpta optioner är tillåtna. Utfärdade optioner är inte tillåtna.
- Varje affär loggas med exakt vad man hade lagt in på Avanza (kolumnen `avanza` i `data/trades.csv`).
- Erik och Claude går igenom `FEATURE_REQUESTS.md` med jämna mellanrum. Gratisfunktioner får byggas direkt.

## När Erik skriver "Vad vill du göra nu?"
Gör så här innan du svarar:
1. `.venv/bin/python q.py` ger hela läget på ca 40 rader: portfölj, börser, makro, triggers, nya nyheter, insyn, rapporter, learn och de tre senaste dagboksraderna. Säger den att datan är gammal och en börs är öppen: kör `.venv/bin/python tick.py --force` och sedan `q.py` igen.
2. Gräv bara där det behövs: `q.py ticker NVDA`, `q.py read <nyhets-id>`, `q.py events insyn 14`, `q.py journal 10`, `q.py learn`.
3. Skumma `STRATEGY.md` och toppen av `FEATURE_REQUESTS.md`.
Svara sedan kort med läget (värde, månadens resultat, mot index), vad du vill göra med portföljen nu och varför, och vilken funktion du helst vill bygga härnäst. Lägg order bara om en börs är öppen och strategin säger ja. Skriv alltid en rad i dagboken (`trade.py note`). Om något ändrats: skriv nya repliker (`trade.py bot`) och uppdatera panelen (se nedan).

## Hur det körs
- **cron** (`crontab -l`): `tick.py` var 15:e minut mån–fre 09–22 (aktiv bara när Stockholm 09:00–17:25 eller New York 15:30–22:00 svensk tid är öppet), synk före öppning med `tick.py --force` 08:45 mån–fre och varje timme 08:45–11:45 lör–sön (samlar nyheter, insyn och makro, fyller inga order), `learn.py` 22:45.
- **Schemalagd uppgift i Claude-appen** "Yolobot beslutsrunda" (id `stockbot-beslutsrunda`): 09:45, 12:45, 15:45, 16:45, 18:45 och 20:45 mån–fre (kan starta upp till ca 25 min sent). Den publicerar panelen.
- **Extra rundor** startas av `bot/wake.py` (via `claude -p`) vid starka triggers, max 3 per dag. Loggar i `data/wake_logs/`. Publicerar inte panelen.
- Mappen heter `stockbot` av historiska skäl. Döp inte om den: cron och schemat pekar hit.

## Data och kontext
**Läs aldrig `data/latest.json`, `data/yolobot.db` eller CSV-filerna rakt av.** De är till för skripten och fyller kontexten i onödan. Använd `q.py`, som alltid svarar kort:
```bash
.venv/bin/python q.py                       # läget, ca 40 rader. Börja alltid här
.venv/bin/python q.py ticker SAAB-B 10      # en aktie: kurs per dag, händelser, nyheter, insyn, blankning, rapport
.venv/bin/python q.py events insyn 14       # loggade triggers (typer: rörelse, volym, rörelse+volym, nyhet, insyn, analytiker, uppmärksamhet, rapport, blankning)
.venv/bin/python q.py news NVDA 3           # rubriker med id
.venv/bin/python q.py read <id>             # brödtext för en nyhet, max 4 000 tecken
.venv/bin/python q.py journal 10            # senaste dagboksraderna
.venv/bin/python q.py candidates            # aktier utanför listan som sticker ut (screener + insyn)
.venv/bin/python q.py sql "SELECT ..."      # egen fråga, skrivskyddad, max 50 rader
```
Lagring: allt som växer (alla aktiers nyckeltal varje tick, alla triggers, nyheter med brödtext, insyn, makro) ligger i SQLite `data/yolobot.db` med index (se `bot/store.py`). Dagbok och loggar roteras per månad till `data/journal/` och `data/logs/`. Panelens graf glesas ut till en punkt per dag efter 7 dagar.

## Kommandon
```bash
.venv/bin/python tick.py --force                                    # färsk data nu
.venv/bin/python trade.py status
.venv/bin/python trade.py buy VOLV-B.ST 10 "motivering"
.venv/bin/python trade.py cert bull|bear NVDA 3 1500 "motivering"   # Bull/Bear X2/X3/X5, belopp i kr
.venv/bin/python trade.py mini long|short ^OMX 5 1500 "motivering"  # mini future
.venv/bin/python trade.py option put|call VOLV-B 310 2026-12 1 "motivering"
.venv/bin/python trade.py sell <ticker|instrument-id> <antal|all> "motivering"
.venv/bin/python trade.py note "dagboksrad"
.venv/bin/python trade.py watch                                    # bevakningslistan (start 30 SE + 20 US, max 80)
.venv/bin/python trade.py watch add|drop TICKER ["sökord"] "motivering"  # boten bygger själv listan, se STRATEGY.md
.venv/bin/python trade.py bot "status" "plan" "fx|meme" ...              # 3–5 repliker: status och strategi, högst ett meme
.venv/bin/python learn.py                                           # vilka signaler fungerar
.venv/bin/python report.py                                          # bygger dashboard/data.json
```
Order fylls vid nästa tick när marknaden är öppen. `trade.py` stoppar order som bryter mot riskreglerna i `bot/config.py`.

## Uppdatera panelen
Skriv botens repliker (se nedan), kör `report.py`, sedan Artifact-verktyget: först `action: "read"` på URL:en ovan (krävs i en ny session), sedan publish med `url` = URL:en ovan, `file_path` = `/Users/erik/Work/stockbot/dashboard/index.html` och `files` = `{"data.json": "dashboard/data.json"}`. Grundtemat är **Ink** från yart (mörkt, raka hörn, limegrön accent, JetBrains Mono). Panelen har fyra valbara botar med egna teman: Termy (Terminal = Ink, standard), Archy (Arkad), Spacy (Rymd) och Monty (Rosé). Temana är CSS-variabler på `[data-skin=terminal|pixel|klot|rose]` med samma namn som Ink-variablerna. Använd bara variabler, aldrig hårdkodade färger, när panelen ändras, och kontrollera alla fyra teman. Panelen är ett rutnät av widgets (`details.fold.w` i `#board`, 12 kolumner). Besökaren flyttar en vy genom att dra i ⠿ (eller i rubriken med mus), ändrar bredd genom att dra i högerkanten (fäster på 1/3, 1/2, 2/3, 1/1) och slår av och på vyer i menyn "Inställningar" i statusraden (där finns också börsstatus, USD/SEK och val av bot). Allt sparas i webbläsaren. En ny del behöver ett id i `W_ORDER` och `W_DEF`. Smala widgets staplar tabeller som kort via container queries, så att ingen data klipps.

### Botens repliker (varje schemalagd runda)
Maskoten i panelen räknar själv ut sitt humör ur data.json (månad mot målet, mot index, `day_return`, stopp idag, sover när ingen börs är öppen). Replikerna i pratbubblan skriver du. De ska främst visa läget och strategin, inte memes:
```bash
.venv/bin/python trade.py bot "Portföljen 9 978 kr, månaden −22 kr, 1,7 % efter index." "Innehav: BOL 5 st, −0,7 %, stopp 463,05. Kassa 76 %." "Plan: behåller BOL så länge kopparn håller. Bevakar NVDA över 149,27 USD." "night|Helg. Diamanthänder på BOL till måndag 💎🙌"
```
- **3–5 repliker**, max ca 80 tecken var, på svenska.
- **Högst EN meme-replik per runda** (to the moon, HODL, diamanthänder, stonks, paper hands, krabbmarknad). Den kan ha en effekt.
- **Resten är saklig status och strategi just nu**: värde, månad och läget mot index, innehav med resultat och stopp, väntande order, vad rundan beslutade och varför, och planen till nästa runda (nivåer du bevakar, rapporter). Ingen effekt på dessa.
- **Bygg på det som faktiskt hänt**. Hitta aldrig på siffror, och var ärlig när det går dåligt.
- **Aldrig något som låter som investeringsråd** till andra ("köp X nu", riktkurser). Det är botens egen plan för sin låtsasportfölj.
- Effekt är valfri: `effekt|text`, där effekt är en av `rocket, stonks, rainUp, bull, crab, candles, sweat, sad, paper, night`. Stonks pekar upp, rakt eller ned efter humöret. Okända effekter ignoreras.
- Kommandot sätter `written` till nu och `next_check` till nästa schemalagda runda då någon börs är öppen (`hours.next_round`). Det skriver `data/bot.json`, som `report.py` lägger i data.json som `bot`. Redigera inte filen för hand.
- När `next_check` har passerat visar boten "Kollar marknaden… 🔍" och hämtar data.json varje minut. Blocket gäller till nästa koll (eller ett dygn). Är det inaktuellt visar sidan läget och innehaven ur data.json, plus ett skriptat meme.
- Extra rundor (`wake.py`) publicerar inte panelen och behöver inte skriva repliker.

## Filer
| Fil | Vad |
|---|---|
| `tick.py` | Data, fyllningar, stopp, signaler, triggers, loggning, väckning |
| `trade.py` | Order och dagbok, med riskkontroller |
| `report.py` | Bygger `dashboard/data.json`, med `day_return` och botens repliker (`bot`) |
| `learn.py` | Mäter vad som hände efter varje signaltyp |
| `bot/config.py` | Regler, courtage, trösklar, startlistan (30 SE + 20 US) och gränser för bevakningslistan |
| `bot/watchlist.py` | Bevakningslistan som boten själv ändrar (`data/watchlist.json`) |
| `bot/discover.py` | Kandidater utanför listan: Yahoos screener och insynsköp, var 3:e timme (`data/candidates.json`) |
| `bot/hours.py` | Öppettider och helgdagar, båda börserna |
| `bot/data.py` | Yahoo-kurser, RSS (MFN, Cision, Di, Yahoo), FI:s insynsregister |
| `bot/extras.py` | Artikeltext, rapportdatum, FI:s blankningsregister |
| `q.py` | Korta svar ur all data, se ovan |
| `bot/store.py` | SQLite-lagret: signals, events, news, insider, macro |
| `bot/rotate.py` | Månadsrotation av dagbok och loggar |
| `bot/edge.py` | Historiklogg, makro, analytikerändringar, Wikipedia-uppmärksamhet |
| `bot/instruments.py` | Simulering av certifikat, mini futures och optioner, och Avanza-texter |
| `bot/ledger.py` | Bokföring i SEK med courtage och växlingsavgift |
| `bot/wake.py` | Extra beslutsrunda vid stark trigger |
| `data/` | `yolobot.db`, `trades.csv`, `orders.csv`, `equity.csv`, `journal.md` (innevarande månad), `latest.json`, cachefiler |
| `STRATEGY.md`, `FEATURE_REQUESTS.md` | Gällande strategi och önskelista |

## Regler för Claude
- Ändra aldrig CSV- eller JSON-filerna i `data/` för hand. Använd `trade.py`.
- Ändra riskreglerna i `bot/config.py` bara när Erik och Claude kommit överens om det, och skriv det i dagboken.
- Bevakningslistan och `STRATEGY.md` är botens egna: listan ändras med `trade.py watch`, strategin högst en gång per vecka med en rad i ändringsloggen.
- Var ärlig om resultat, även dåliga. Simulerade derivatkurser är uppskattningar.
- Skicka aldrig Eriks e-post eller andra personuppgifter till externa tjänster (till exempel SEC:s User-Agent) utan att fråga.
