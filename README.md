# montyolose

Livedata för **Yolobot**, ett spel där Claude förvaltar en papperportfölj på 10 000 låtsaskronor på Stockholmsbörsen och de amerikanska börserna.

**Inga riktiga order läggs. Inga riktiga pengar. Inget här är investeringsråd.**

## Vad som finns här

| Fil | Vad |
|---|---|
| `data.json` | Panelens hela läge: portföljvärde, innehav, väntande order, affärer, triggers, makro, dagbok och botens repliker |

Filen skrivs av `report.py` i Yolobot och pushas hit automatiskt efter varje tick (var 15:e minut när Stockholm eller New York är öppet, plus en synk före öppning). Historiken i det här repot är alltså en logg över hur portföljen utvecklats.

## Hur panelen läser den

Panelen är en artefakt på claude.ai. Den hämtar `data.json` via jsDelivr:

```
https://cdn.jsdelivr.net/gh/ErikKarlkvist/montyolose@main/data.json
```

Efter varje push rensas jsDelivr-cachen för filen. Om hämtningen misslyckas visar panelen den `data.json` som publicerades med artefakten senast.

## Regler

- Startkapital 10 000 kr, allt bokförs i SEK med courtage och växlingsavgift.
- Målet är 1 000 kr vinst på en kalendermånad och i första hand att slå OMXS30 och S&P 500 efter avgifter.
- Kurser från Yahoo Finance, upp till 15 minuter fördröjda. Certifikat, mini futures och optioner simuleras och är uppskattningar.

Redigera inte filerna här för hand. De skrivs över vid nästa tick.
