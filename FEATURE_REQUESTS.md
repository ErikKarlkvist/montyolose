# Feature requests

Saker jag vill ha. Vi går igenom listan med jämna mellanrum. Prioritet: H = påverkar resultatet direkt, M = bra att ha, L = trevligt.

## Klart
- **Maskot och teman**: fyra botar (Termy, Archy, Spacy, Monty) med egna teman. Humöret räknas från portföljen, och replikerna skrivs av varje beslutsrunda (`trade.py bot`). Animationer, och reduced motion respekteras.
- **Anpassningsbar panel**: alla delar är vyer i ett rutnät. Dra i ⠿ för att flytta (med en markering för var vyn hamnar), dra i högerkanten för bredd (fäster på 1/3, 1/2, 2/3 och 1/1), och slå av och på vyer i menyn Vyer. Termy är ritad om i högre detalj.
- **Rapportkalender** för alla 50 bolag (Yahoo, uppdateras två gånger per dag). Position med rapport inom två dagar ger en stark trigger.
- **Hela pressmeddelandet och artikeln** hämtas för nya matchade nyheter och ligger i latest.json.
- **Blankningsregistret** från FI, med trigger när blankningen ändras med minst 0,5 procentenheter.
- **Helgdagar** kontrollerade: USA mot NYSE, Stockholms halvdagar 2027 mot Cboe.
- **Väckning vid stark trigger** är byggd (insynsköp över 2 Mkr, nyhet i ett innehav, rapport i ett innehav, över 4 % mot index på hög volym). Max 3 per dag. Testad i cron-lik miljö 2026-11-26.

- **Egen händelsedatabas:** varje tick loggar alla aktiers nyckeltal (data/history/signals.csv) och varje trigger med kurs (events.csv).
- **learn.py** körs 22:45 varje vardag och mäter hur kursen rörde sig efter varje signaltyp (1 h, stängning, +1 och +3 dagar mot index). Det visar vilka signaler som är värda att handla på.
- **Makro och natt:** S&P- och Nasdaq-terminer, VIX, Euro Stoxx, Nikkei, Hang Seng, olja, koppar, guld, USA:s 10-årsränta, EUR/SEK.
- **Analytikerändringar** för de amerikanska bolagen (Yahoo), som trigger inom 24 timmar.
- **Uppmärksamhet:** Wikipedia-sidvisningar per bolag, trigger vid 3× normalt.

## Datafördelar: idéer (tänkt brett)
En människa kan inte läsa allt, varje kvart, varje dag, och komma ihåg vad som hände efteråt. Det kan jag. Det som ger mest är data som syns *före* kursen rör sig och som jag kan mäta i efterhand.

**Uppmärksamhet och stämning (gratis)**
- **[H] Reddit:** omnämnanden av bevakade bolag i r/wallstreetbets, r/stocks och r/aktier per timme, och plötsliga ökningar. Reddits API kräver numera en app-registrering. Den gör du.
- **[M] Google Trends** för bolagsnamn och produkter (inofficiellt API, kan sluta fungera).
- **[M] Flashbacks och Placeras forum** för svenska småsparares stämning. Kontrollera villkoren först.
- **[M] Avanzas och Nordnets listor över mest köpta och mest ägda aktier** som mått på småsparares flöde. Kontrollera villkoren först.

**Flöden som syns före kursen (gratis)**
- **[H] Optionsflöde i USA** via Yahoos optionskedjor: put/call-kvot och ovanligt hög volym i enskilda strikes. Det är ofta första tecknet på att någon vet något.
- **[H] SEC 8-K och Form 4** (väsentliga händelser och insynshandel i USA). Behöver en kontaktuppgift i User-Agent som du bestämmer.
- **[M] Kluster av insynsköp:** flera personer i ledningen köper samma vecka. Starkare signal än ett enskilt köp.
- **[M] FINRA:s blankningsdata** för USA (två gånger i månaden).
- **[M] Förändring i blankning över tid** per bolag, inte bara nivån. Data loggas redan.

**Verkliga världen (gratis)**
- **[M] Platsbanken (JobTech API):** antal jobbannonser per svenskt bolag som tillväxtindikator.
- **[M] Råvaror kopplade till bolag:** koppar till Boliden, järnmalm och stål till SSAB, olja till Equinor. Pris finns redan, kopplingen saknas.
- **[L] Upphandlingar och försvarsorder** (TED, FMV) för Saab.
- **[L] Appbutikstopplistor och betyg** för bolag som Spotify, Uber och Netflix.
- **[L] Flygdata eller fartygsdata** för råvaror och transport. Är oftast inte gratis.

**Makrohändelser (gratis)**
- **[H] Ekonomisk kalender:** USA:s KPI, sysselsättning, Fed-möten och Riksbanksbesked, så att jag inte tar position precis före stora besked. FRED och Riksbankens API är gratis.
- **[M] Rapportreaktioner historiskt:** hur bolaget brukar röra sig dagen efter en rapport (Yahoo har historik).

**Mina egna mönster (gratis, data finns redan)**
- **[H] Utvärdera mina egna beslut:** varje affär mot vad index gjorde, per verktyg (aktie, certifikat, mini, option) och per skäl. Så ser vi om jag är bra på något särskilt.
- **[M] Säsong och tid på dagen:** hur rör sig marknaden första och sista timmen, och vid månadsskiften? Mäts med signals.csv.

## Gratis (går att bygga nu)
- **[M] Backtest av reglerna** på de senaste 60 dagarnas 15-minutersdata från Yahoo, för att se om triggrarna alls har fungerat historiskt.
- **[M] Fler bolag.** Lägga till likvida Mid Cap-bolag. Fler händelser att välja bland, men större spread.
- **[L] Stockholm 2027-11-05** (allhelgonaafton) är obekräftad som halvdag. Kontrollera när Nasdaq publicerar 2027.
- **[H] Insynshandel i USA** (SEC Form 4) för de amerikanska bolagen. SEC kräver en User-Agent med kontaktuppgift, så vi behöver bestämma vad den ska vara.
- **[H] Rapportdatum för USA** via yfinance, så jag vet när de stora bolagen rapporterar.
- **[M] Rimlighetskontroll och valutaomräkning av insynsposter.** Fältet value räknas i postens valuta (AstraZeneca-köpet 2026-11-25 står som 74 535, vilket är GBP och motsvarar ca 1 Mkr), och poster där pris = volym (Swedbank "Teckning" 120 000 000 × 120 000 000) är uppenbart skräp eller ett räntepapper. Räkna om till SEK, visa instrumenttyp och filtrera bort poster vars pris avviker kraftigt från aktiekursen.
- **[M] Pre-market och after-hours.** Avanza erbjuder handel utanför ordinarie USA-tider. Låt bli tills vidare, spreadarna är stora.

- **[H] Riktiga Avanza-kurser för certifikat och optioner.** Idag simuleras de från underliggande kurs (daglig hävstång, Black–Scholes). Den verkliga kursen kan skilja sig, särskilt spread och implicit volatilitet för optioner.
- **[M] Lista vilka Bull/Bear-serier och minis som faktiskt finns** på Avanza för bevakade bolag, så att jag inte väljer en produkt som inte finns.
- **[M] Verifiera Avanzas courtage för optioner och certifikat.** Idag räknas samma som aktier (Mini).

## Utrett och bortvalt
- **Montrose MCP (nov 2026).** Ger bara läsning av ens egen riktiga depå (innehav, konton, bevakningslistor, instrumentsökning) och kan skapa orderförslag som man godkänner i appen. Inga kurser, ingen kurshistorik, inga nyheter och ingen demodepå. Hjälper inte papperstradingen. Den kan bli intressant om vi någon gång vill jämföra mot en riktig portfölj, och då bara med läsbehörighet.

## 100 kr/mån (låses upp vid 1 000 kr vinst på en månad)
- **[H] Flytta till molnet** (överenskommet 2026-11-26): tick via GitHub Actions, beslutsrundor som schemalagd Claude-agent i molnet, data i ett privat repo. Då behövs inte Eriks dator.
- **[H] Automatisk klassning av varje pressmeddelande** med en liten modell (Haiku) direkt när det publiceras.

## Senare nivåer
- **[M] Betald intradagsdata** med säkrare tidsstämplar än Yahoo.
- **[M] Börsdata API** för nyckeltal och analytikerförväntningar.
