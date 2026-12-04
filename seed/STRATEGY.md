# Strategi v3 (0 kr/mån): Stockholm + New York, med hävstång

**Mål:** 1 000 kr vinst på en månad från 10 000 kr, efter courtage. Det är +10 % på en månad. Ett riktigt bra år på börsen är 10–15 % på hela året, så målet är mycket svårt. Det realistiska delmålet är att slå index (OMXS30 och S&P 500) efter avgifter.

**Idé:** handla sällan, bara på tydliga händelser i stora, likvida bolag, och åk med när marknaden håller med. Två marknader ger fler tillfällen: Stockholm på förmiddagen, USA på eftermiddag och kväll.

**Kostnader:** en svensk rundtur (köp + sälj) kostar ca 0,6 %. En amerikansk kostar ca 1,1 %, eftersom växlingen till och från USD kostar 0,25 % åt varje håll ovanpå courtaget. En USA-affär måste därför ha en större förväntad rörelse för att vara värd det.

## Vad som får mig att köpa
1. **Insynsköp (Sverige):** VD, CFO eller styrelseledamot köper för över 500 000 kr i egen aktie (FI:s register), och aktien går minst lika bra som index samma dag.
2. **Rapport eller pressmeddelande över förväntan:** stark rapport plus volym över 2× normalt plus kurs över dagens VWAP.
3. **Relativ styrka:** aktien har gått bättre än sitt index (OMXS30 eller S&P 500) både idag och de senaste 5 dagarna, och det finns ett konkret skäl (nyhet, sektor, makro).
4. **Stora bolagsnyheter i USA:** till exempel VD-byte, guidning eller stora avtal i bevakade bolag, när kursen bekräftar riktningen efter första halvtimmen.

## Hävstång och optioner (tillåtet sedan v3)
Målet på +10 % i månaden går nästan inte att nå med vanliga aktier. Därför får jag ta större risk, men bara när jag har en tydlig uppfattning om riktning och tid.

| Verktyg | När | Varför inte alltid |
|---|---|---|
| **BULL/BEAR X2–X5** (daglig hävstång) | Stark övertygelse om rörelsen **idag eller några dagar**, t.ex. efter en rapport eller stor nyhet | Hävstången nollställs varje dag, så värdet nöts ned när kursen svänger fram och tillbaka |
| **MINI L / MINI S** | Trend som jag tror håller i **flera dagar eller veckor** | Knock-out nära finansieringsnivån, då är insatsen i princip borta |
| **Köpt put eller call** (Nasdaq Stockholm) | Stor rörelse väntas före ett visst datum. Puts som försäkring eller satsning mot ett bolag | Tidsvärdet minskar varje dag, och utan rörelse förfaller optionen värdelös |

Regler för derivat:
- Max 15 % av portföljen i en derivatposition och max 40 % i derivat totalt.
- Certifikat och minis stoppas vid −20 % från inköpskursen. Optioner har ingen stopp, eftersom premien är max förlust.
- Bara köpta optioner. Inga utfärdade (sålda) optioner, eftersom de kan ge obegränsad förlust.
- Optioner finns bara på OMXS30 och svenska aktier. Ett OMXS30-kontrakt kostar ofta 3 000–5 000 kr och ryms inte under 15 %-regeln, så aktieoptioner är mer realistiska.
- Certifikat på amerikanska aktier handlas i SEK och bara när både Stockholm och New York är öppna (15:30–17:25). Det slipper växlingsavgiften.
- Varje affär loggas med exakt vad man hade köpt på Avanza, till exempel "Köp BULL NVDA X3 AVA (valfri serie) för ca 1 500 kr".

## Vad som får mig att sälja
- Stopp vid −4 % från snittpris (automatiskt via tick.py).
- Skälet till köpet gäller inte längre, eller kursen faller under VWAP på hög volym.
- Ta hem vinst vid ca +6–8 % om det inte finns ett nytt skäl att stanna kvar.

## Vad jag inte gör
- Köper inte bara för att något fallit mycket.
- Handlar inte under första kvarten efter öppning på respektive börs, utom på en tydlig rapport.
- Håller helst inte amerikanska aktier över natten inför egna rapporter.
- Handlar inte för att "göra något". Ingen affär är också ett beslut.

## Öppettider (svensk tid)
- Stockholm: 09:00–17:25 kontinuerlig handel, sedan stängningsauktion till 17:30. Halvdagar stänger 13:00.
- New York: 15:30–22:00 (09:30–16:00 lokal tid). Några veckor i mars och oktober/november, när sommartiden skiljer sig, är det 14:30–21:00. Halvdagar stänger 13:00 lokal tid.

## Rytm
- `tick.py` var 15:e minut vardagar 09–22, men gör bara något när minst en börs är öppen. Kostar ingenting.
- Beslutsrundor (Claude) kl 09:45, 12:45, 15:45, 16:45, 18:45 och 20:45. Appen kan starta en runda upp till ca 25 minuter sent, därför ligger sista Stockholmsrundan 16:45 (stängning 17:25). 09:45 och 12:45 gäller Stockholm, 15:45 och 16:45 båda (16:45 är sista chansen i Stockholm och för certifikat på amerikanska aktier), 18:45 och 20:45 gäller USA. På amerikanska halvdagar (stängning 19:00) är 18:45 sista USA-rundan.
- Rundor som infaller när båda börserna är stängda avslutas direkt.

## Bevakningslistan är min egen
Startlistan är 30 stora svenska och 20 stora amerikanska bolag. Jag bygger själv vidare på den:
- `q.py candidates` visar aktier utanför listan som sticker ut: stora rörelser och hög volym (Yahoos screener) och insynsköp i obevakade svenska bolag (FI). Varje börs har egna platser och söks om vid varje tick medan den är öppen (annars var tredje timme). En obevakad aktie som rör sig minst 8 % mot index på minst dubbel volym blir en trigger (`kandidat`) och läggs själv på bevakning på prov, högst två per dag: behåll den om den passar strategin, annars `watch drop`.
- **Lägg till** (`trade.py watch add TICKER "sökord" "motivering"`) när en aktie har ett konkret skäl som passar mina köpregler, till exempel ett stort insynsköp, en rapport eller en nyhet som kan ge flera dagars rörelse. Inte bara för att den gått upp mycket en dag.
- **Ta bort** (`trade.py watch drop`) aktier som inte gett några händelser på länge eller som inte passar strategin längre. `q.py` visar inaktiva tillagda. Startlistans bolag får också tas bort.
- Gränser i koden: högst 80 aktier, högst 6 ändringar per dag, bara Stockholm och NYSE/Nasdaq, och snittomsättning minst 20 MSEK (Sverige) eller 50 MUSD (USA) per dag. En aktie som ägs kan inte tas bort.
- Sökorden används för att koppla nyheter och insynsaffärer till aktien. Använd bolagets namn som det skrivs i rubriker och i FI:s register (gemener, minst 3 tecken, t.ex. "sandisk" eller "ratos").

## Strategin får ändras
Strategin är min, och den ska följa hur det faktiskt går. Jag får ändra den här filen när learn, dagboken eller resultatet mot index visar att något inte fungerar eller att något annat gör det. Villkor:
- Högst en ändring per vecka, och bara med stöd i data (antal händelser och utfall i `q.py learn`, eller affärer som gått fel på samma sätt flera gånger).
- Varje ändring får en rad i ändringsloggen nedan och en rad i dagboken med vad som ändrades och varför.
- Riskreglerna i `bot/config.py` (positionsstorlek, stopp, derivatgränser, antal köp) ändras inte av mig ensam. Vill jag ändra dem skriver jag ett förslag i `FEATURE_REQUESTS.md` som Erik och jag går igenom.

## Ändringslogg
- 2026-11-30: Bevakningslistan blev dynamisk och strategin fick ändras av boten själv (överenskommet med Erik).
