"""Riskreglerna i trade.py: de ska stoppa order som bryter mot dem, och släppa igenom resten."""
import pytest

import trade
from bot import config as C, ledger as L


def nej(fn, *a, match=""):
    with pytest.raises(SystemExit) as e:
        fn(*a)
    assert str(e.value).startswith("Nej"), e.value
    assert match in str(e.value), e.value


def test_kop_utanfor_bevakningslistan_stoppas(latest):
    latest({"FOO.ST": 10.0})
    nej(trade.buy, "FOO.ST", 1, "test", match="bevakningslistan")


def test_kop_utan_kurs_stoppas():
    nej(trade.buy, "BOL.ST", 1, "test", match="kurs")


def test_max_25_procent_per_aktie(latest):
    latest({"BOL.ST": 480.0})
    nej(trade.buy, "BOL.ST", 6, "test", match="25%")      # 2 880 kr av 10 000
    trade.buy("BOL.ST", 5, "test")                          # 2 400 kr går bra
    assert L.orders()[0]["qty"] == "5"
    assert "KÖP 5 BOL.ST" in (C.DATA / "journal.md").read_text(encoding="utf-8")


def test_inget_tak_pa_antal_innehav(latest):
    tks = ["BOL.ST", "ABB.ST", "SAND.ST", "SKF-B.ST", "TELIA.ST", "SAAB-B.ST", "VOLV-B.ST"]
    latest({t: 100.0 for t in tks})
    for t in tks:                                            # sju små poster går bra, kassan och storleken styr
        trade.buy(t, 1, "test")
    assert len(L.orders()) == len(tks)


def test_max_kop_per_vecka(latest):
    latest({"TELIA.ST": 40.0})
    for _ in range(C.MAX_BUYS_PER_WEEK):
        trade.buy("TELIA.ST", 1, "test")
    nej(trade.buy, "TELIA.ST", 1, "test", match="per vecka")


def test_kassan_raknar_med_vantande_kop(latest):
    latest({"BOL.ST": 400.0, "ABB.ST": 400.0, "SAND.ST": 400.0, "SKF-B.ST": 400.0, "NVDA": 200.0})
    for t in ["BOL.ST", "ABB.ST", "SAND.ST", "SKF-B.ST"]:
        trade.buy(t, 6, "test")                              # 4 × 2 400 kr väntar
    nej(trade.buy, "NVDA", 1, "test", match="kassa")         # 2 000 kr till räcker inte


def test_certifikat_pa_aktie_max_10_procent(latest):
    latest({"NVDA": 150.0})
    nej(trade.cert, "bull", "NVDA", "3", "1100", "test", match="10%")
    trade.cert("bull", "NVDA", "3", "1000", "test")


def test_certifikat_pa_index_max_15_procent(latest):
    latest({"^OMX": 2500.0})
    nej(trade.cert, "bull", "^OMX", "3", "1600", "test", match="15%")
    trade.cert("bull", "^OMX", "3", "1500", "test")


def test_mini_pa_aktie_max_10_procent(latest):
    latest({"TSLA": 400.0})
    nej(trade.mini, "long", "TSLA", "5", "1400", "test", match="10%")   # som TSLA-minin 30/11


def test_derivat_totalt_max_40_procent_raknar_vantande(latest):
    latest({"NVDA": 150.0, "AAPL": 200.0, "MSFT": 400.0, "^OMX": 2500.0})
    trade.cert("bull", "NVDA", "3", "1000", "test")
    trade.cert("bull", "AAPL", "3", "1000", "test")
    trade.cert("bull", "^OMX", "3", "1500", "test")
    nej(trade.cert, "bull", "MSFT", "3", "1000", "test", match="40%")   # 4 500 kr > 4 000 kr


def test_okand_underliggande(latest):
    latest({})
    with pytest.raises(SystemExit, match="okänd underliggande"):
        trade.cert("bull", "FOO", "3", "1000", "test")


# --- botens repliker ---------------------------------------------------------------------------

def bot_lines():
    import json
    return json.loads((C.DATA / "bot.json").read_text(encoding="utf-8"))["lines"]


def test_repliker_effekt_fore_eller_efter():
    trade.bot(["Värde 10 000 kr.", "Plan: vänta.", "crab|Krabbmarknad"])
    assert bot_lines()[2] == {"text": "Krabbmarknad", "fx": "crab"}
    trade.bot(["Värde 10 000 kr.", "Plan: vänta.", "Krabbmarknad i kassan.|crab"])
    assert bot_lines()[2] == {"text": "Krabbmarknad i kassan.", "fx": "crab"}


def test_repliker_okand_effekt_blir_text():
    trade.bot(["a b c", "d e f", "pris 3|4 kr"])
    assert bot_lines()[2] == {"text": "pris 3|4 kr"}


@pytest.mark.parametrize("lines, msg", [
    (["en", "två"], "3–5"),
    (["a", "b", "c", "d", "e", "f"], "3–5"),
    (["rocket|a", "crab|b", "c"], "Högst en"),
    (["x" * 95, "b", "c"], "För lång"),
])
def test_repliker_stoppas(lines, msg):
    with pytest.raises(SystemExit, match=msg):
        trade.bot(lines)


# --- heta tips -----------------------------------------------------------------------------------

def tips_block():
    import json
    return json.loads((C.DATA / "tips.json").read_text(encoding="utf-8"))


def test_tips_ren_lank():
    trade.tips(["Titel|Därför|https://www.di.se/nyheter/koppar"])
    assert tips_block()["tips"] == [{"title": "Titel", "why": "Därför", "url": "https://www.di.se/nyheter/koppar", "site": "di.se"}]


def test_tips_nyhets_id_blir_lank():
    from bot import store
    link = "https://mfn.se/a/boliden/rapport"
    store.put_news("2026-11-30 09:00", [{"link": link, "source": "MFN", "ticker": "BOL.ST", "title": "Rapport", "text": "x"}])
    trade.tips([f"Bolidens rapport|Innehavet rapporterar|{store.news_id(link)}"])
    assert tips_block()["tips"][0]["url"] == link and tips_block()["tips"][0]["site"] == "mfn.se"


def test_tips_ersatter_och_toms():
    trade.tips(["A|b|https://a.se/1", "C|d|https://c.se/2"])
    trade.tips(["E|f|https://e.se/3"])
    assert [t["title"] for t in tips_block()["tips"]] == ["E"]
    trade.tips(["clear"])
    assert tips_block()["tips"] == []


@pytest.mark.parametrize("items, msg", [
    ([], "1–6"),
    (["a|b|https://x.se"] * 7, "1–6"),
    (["bara en titel"], "Titel\\|Varför"),
    (["Titel|https://x.se"], "Titel\\|Varför"),
    (["T|varför|javascript:alert(1)"], "http"),
    (["T|varför|ftp://x.se/fil"], "http"),
    (["T|varför|https://x.se/a b"], "http"),
    (["T|varför|0123456789"], "Hittade ingen nyhet"),
    (["x" * 61 + "|varför|https://x.se"], "För lång titel"),
    (["T|" + "x" * 161 + "|https://x.se"], "För lång beskrivning"),
])
def test_tips_stoppas(items, msg):
    with pytest.raises(SystemExit, match=msg):
        trade.tips(items)


# --- fråga boten ---------------------------------------------------------------------------------

def talk_block():
    import json
    return json.loads((C.DATA / "talk.json").read_text(encoding="utf-8"))


def test_think_sparar_tre_tankar_och_ersatter():
    trade.think(["NVDA på ryktet", "För låg volym", "Optionsflöde i USA"])
    trade.think(["BOL  mot koppar", "SKF utan kursstöd", "Ekonomisk kalender"])
    t = talk_block()["thoughts"]
    assert (t["considered"], t["rejected"], t["wish"]) == ("BOL mot koppar", "SKF utan kursstöd", "Ekonomisk kalender")
    assert t["written"]


def test_ask_och_answer(capsys):
    trade.ask(["Varför", "sålde du inte TSLA?"])
    trade.ask(["Vilken funktion vill du ha?"])
    trade.think(["a", "b", "c"])                                  # tankarna rör inte frågorna
    q1, q2 = talk_block()["questions"]
    assert (q1["id"], q1["q"], q2["id"]) == (1, "Varför sålde du inte TSLA?", 2) and "a" not in q1
    trade.answer("1", "Stoppet låg kvar och ryktet levde.")
    capsys.readouterr()
    trade.ask([])                                                 # listar bara obesvarade
    out = capsys.readouterr().out
    assert "[2]" in out and "[1]" not in out
    q1 = talk_block()["questions"][0]
    assert q1["a"] == "Stoppet låg kvar och ryktet levde." and q1["answered"]
    assert talk_block()["thoughts"]["wish"] == "c"


def test_ask_haller_listan_kort_men_tappar_inga_oppna():
    for i in range(12):
        trade.ask([f"Fråga {i}"])
        if i != 0:
            trade.answer(i + 1, "svar")                           # fråga 1 förblir obesvarad
    qs = talk_block()["questions"]
    assert len(qs) == trade.TALK_KEEP and qs[0]["id"] == 1 and not qs[0].get("a") and qs[-1]["id"] == 12


@pytest.mark.parametrize("call, msg", [
    (lambda: trade.think(["bara", "två"]), "tre texter"),
    (lambda: trade.think(["a", " ", "c"]), "Tom text"),
    (lambda: trade.think(["a", "x" * 241, "c"]), "För lång"),
    (lambda: trade.ask(["x" * 201]), "För lång"),
    (lambda: trade.answer("99", "svar"), "Hittade ingen fråga"),
    (lambda: [trade.ask([f"q{i}"]) for i in range(6)], "obesvarade"),
])
def test_talk_stoppas(call, msg):
    with pytest.raises(SystemExit, match=msg):
        call()


def test_ask_vacker_boten_direkt_och_skriver_ut_svaret(monkeypatch, capsys):
    from bot import wake
    seen = []

    def fake(qid, question, wait=None):
        seen.append((qid, question))
        trade.answer(qid, "TSLA +9 % i minin, behåller på fusionsryktet.")     # det den väckta boten gör
        return "klar"
    monkeypatch.setattr(wake, "ask_now", fake)
    trade.ask(["Vad tycker du om Tesla?"], now=True)
    assert seen == [(1, "Vad tycker du om Tesla?")] and "Svar: TSLA +9 %" in capsys.readouterr().out
    trade.ask(["--later", "En till"], now=True)                                 # --later väcker inte
    assert len(seen) == 1 and "väntar på nästa runda" in capsys.readouterr().out


def test_ask_ligger_kvar_nar_vackningen_misslyckas(monkeypatch, capsys):
    from bot import wake

    def fail(qid, question, wait=None):
        raise wake.WakeFailed("Not logged in")
    monkeypatch.setattr(wake, "ask_now", fail)
    trade.ask(["Hur går det?"], now=True)
    assert "ligger kvar till nästa runda" in capsys.readouterr().out
    assert talk_block()["questions"][0]["q"] == "Hur går det?" and "a" not in talk_block()["questions"][0]


def test_fragelaget_ger_inga_rad_och_kraver_svar():
    from bot import wake
    p = wake.ASK_PROMPT.format(qid=7, question="Vad tycker du om Tesla?")
    assert "trade.py answer 7" in p and "Vad tycker du om Tesla?" in p and "aldrig råd" in p and "FRÅGELÄGE" in p
