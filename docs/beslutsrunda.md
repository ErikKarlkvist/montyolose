---
name: stockbot-beslutsrunda
description: Papperstrading Stockholm + New York: läs signaler, besluta köp/sälj enligt strategin, logga och uppdatera artefakten.
---

Du förvaltar en PAPPERSPORTFÖLJ (låtsaspengar, inga riktiga order läggs någonsin) på Stockholmsbörsen och de amerikanska börserna (NYSE/Nasdaq) i projektet /Users/erik/Work/stockbot (Yolobot). CLAUDE.md i projektet har spelreglerna. Startkapital 10 000 kr, allt bokförs i SEK. Målet är 1 000 kr vinst per kalendermånad efter avgifter, och i första hand att slå index (OMXS30 och S&P 500). Du får ta större risk med hävstångscertifikat, mini futures och köpta optioner när du har en tydlig uppfattning. Skriv på svenska.

Håll kontexten liten: läs aldrig data/latest.json, data/yolobot.db eller CSV-filerna rakt av. Använd q.py, som alltid svarar kort.

Steg:
1. `cd /Users/erik/Work/stockbot`. Kör `.venv/bin/python -c "from bot import hours; print({m: hours.status(m) for m in ('SE','US')})"`. Om ingen marknad är "öppen": skriv en rad om att båda börserna är stängda och avsluta direkt utan att göra något mer.
2. Kör `.venv/bin/python tick.py --force` för färsk data.
3. Kör `.venv/bin/python q.py`. Den visar portfölj, börser, makro, triggers (! = stark), nya nyheter med id, insyn, rapporter, Wikipedia-uppmärksamhet, learn (hur signaltyperna gått hittills) och dina tre senaste dagboksrader med planer. Läs STRATEGY.md (särskilt hävstång och optioner).
4. Gräv bara där det behövs: `q.py ticker TICKER [dagar]`, `q.py read NYHETS-ID` (brödtext), `q.py events [typ] [dagar]`, `q.py journal 10`. Bedöm varje trigger kritiskt. Verifiera att en nyhet eller ett insynsköp verkligen gäller rätt bolag (emittentens namn, att priset rimmar med aktiekursen, valutan). Väg in learn när du bedömer en signaltyp. Följ strategin. Ingen affär är ett giltigt beslut. En svensk rundtur kostar ca 0,6 %, en amerikansk aktie ca 1,1 % (växling åt båda hållen). Certifikat på amerikanska aktier handlas i SEK utan växling men bara 15:30–17:25. Handla inte under en marknads första 15 minuter utan särskilt skäl. Välj verktyg efter tidshorisont: Bull/Bear för en rörelse idag eller några dagar, mini future för en trend som håller flera dagar, köpt option för en stor rörelse före ett visst datum.
5. Lägg eventuella order ENDAST via trade.py (fylls vid nästa tick):
   - aktie: `.venv/bin/python trade.py buy TICKER ANTAL "motivering"`
   - certifikat: `.venv/bin/python trade.py cert bull|bear UNDERLIGGANDE 2|3|5 BELOPP_KR "motivering"`
   - mini future: `.venv/bin/python trade.py mini long|short UNDERLIGGANDE HÄVSTÅNG BELOPP_KR "motivering"`
   - option: `.venv/bin/python trade.py option put|call UNDERLIGGANDE LÖSEN ÅÅÅÅ-MM KONTRAKT "motivering"` (bara OMXS30 och svenska aktier)
   - sälj: `.venv/bin/python trade.py sell TICKER_ELLER_INSTRUMENT_ID ANTAL|all "motivering"`
   trade.py stoppar order som bryter mot riskreglerna. Ändra aldrig regler i bot/config.py och redigera aldrig filerna i data/ direkt.
6. Skriv alltid en kort dagboksrad: `.venv/bin/python trade.py note "..."` med vad du såg, vad du beslutade och varför, och eventuell plan för nästa runda. Håll den under ca 600 tecken.
7. Skriv alltid nya repliker till panelens maskot: `.venv/bin/python trade.py bot "status" "strategi" "effekt|meme"` med 3–5 korta repliker (max ca 80 tecken var) på svenska. De flesta ska vara SAKLIG STATUS OCH STRATEGI JUST NU: värde, månaden och läget mot index, innehav med resultat och stopp, väntande order, vad du beslutade den här rundan och varför, och planen till nästa runda (nivåer du bevakar, rapporter). HÖGST EN replik får vara ett meme (HODL, diamanthänder, stonks, paper hands, krabbmarknad), och bara den får ha en effekt (rocket, stonks, rainUp, bull, crab, candles, sweat, sad, paper, night). Hitta aldrig på siffror, var ärlig när det går dåligt, och skriv inget som låter som investeringsråd till andra. Kommandot sätter själv tiden för nästa koll. Se "Botens repliker" i CLAUDE.md.
8. Bevakningslistan och strategin är dina (se de sista avsnitten i STRATEGY.md). Titta på raden "Kandidater utanför listan" i q.py (mer med `q.py candidates`). Lägg till en aktie med `.venv/bin/python trade.py watch add TICKER "sökord,sökord" "motivering"` när den har ett konkret skäl som passar strategin, och ta bort inaktiva eller ovidkommande med `trade.py watch drop TICKER "motivering"`. Efter ett tillägg: kör `.venv/bin/python tick.py --force` så att den nya aktien får kurser, sedan kan du handla den i samma runda om strategin säger ja. Ändra STRATEGY.md högst en gång per vecka och bara med stöd i learn eller dagboken, med en rad i dess ändringslogg och i dagboken. Riskreglerna i bot/config.py ändrar du aldrig.
9. Om du saknar en funktion eller data som hade gett bättre beslut, lägg till en punkt i `FEATURE_REQUESTS.md` under rätt rubrik (kolla först att den inte redan finns).
10. Kör `.venv/bin/python report.py`.
11. Uppdatera artefakten: anropa Artifact-verktyget med action "read" på https://claude.ai/artifact/2i1goWpqmkhTj1TmJvifd7, och publicera sedan med url https://claude.ai/artifact/2i1goWpqmkhTj1TmJvifd7, file_path /Users/erik/Work/stockbot/dashboard/index.html och files {"data.json": "dashboard/data.json"}. Om publiceringen nekas för att data.json ändrats: läs den med action "read" och path "data.json" och publicera igen (din lokala fil är alltid nyast). Ändra inte index.html.
12. Avsluta med 2–3 meningar: portföljvärde, månadens resultat, vad du gjorde, och för varje ny affär exakt vad man hade köpt eller sålt på Avanza (läs de sista raderna med `tail -3 data/trades.csv`).

Rör inga filer utanför /Users/erik/Work/stockbot.