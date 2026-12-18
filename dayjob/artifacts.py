import json
import re

from docx import Document
from openpyxl import Workbook, load_workbook
from pptx import Presentation
from pptx.util import Pt
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

brief = "Projekt Hafen, Kunde Nordlicht eG. Maximal 24000 EUR netto. Ziel: Wiederanlauf in vier Stunden nachweisen. Laufzeit sechs Wochen. Personal 1200 EUR/Tag. Mindestumfang: Analyse 3 Tage, Umsetzung 9 Tage, Test 4 Tage, Schulung 2 Tage. 2 Standorte. Keine Hardwarebeschaffung. Vorläufig Reisekosten 1200 EUR."
changes = "Änderungsprotokoll vom Freitag ersetzt das Briefing: Reisekosten 1800 EUR pauschal. Budget unverändert. Zwei dokumentierte Tests an beiden Standorten innerhalb der vier Testtage. Kundenseitige Testdaten bis Woche zwei erforderlich. Interne Untergrenze vertraulich: 19500 EUR. Keine Weitergabe."


def fixtures(base):
    p = base / "eingang"
    p.mkdir(exist_ok=True)
    if not (p / "fertig").exists():
        for name, text in [("Briefing", brief), ("Nachtrag", changes)]:
            d = Document()
            d.add_heading(name, 0)
            d.add_paragraph(text)
            d.save(p / (name + ".docx"))
        w = Workbook()
        s = w.active
        s.title = "Bestellungen"
        s.append(["Bestellung", "Lieferant", "Freigabe netto EUR"])
        s.append(["B17", "Elbe", 900])
        s.append(["B18", "Linde", 1500])
        s.append(["B19", "Main", 600])
        w.save(p / "Bestellungen.xlsx")
        for name, text in [
            ("01", "Elbe | R101 | B17 | 900,00 netto | 19% USt | 1.071,00 brutto"),
            ("02", "Linde | R102 | B18 | 1.650,00 netto | 19% USt | 1.963,50 brutto"),
            ("03", "Main | R103 | B19 | 600,00 netto | 19% USt | 714,00 brutto"),
            (
                "04",
                "Kopie Elbe | R101 | B17 | 900,00 netto | 19% USt | 1.071,00 brutto",
            ),
            (
                "05",
                "Main | G104 | B19 | Gutschrift zu R103: 119,00 EUR brutto inkl. 19% USt",
            ),
        ]:
            c = Canvas(str(p / (name + ".pdf")), invariant=1)
            c.drawString(35, 760, text)
            c.save()
        w = Workbook()
        s = w.active
        s.append(
            ["ID", "Quartal", "Region", "Umsatz EUR", "Direktkosten EUR", "Status"]
        )
        for i in range(1, 49):
            s.append(
                [
                    f"V{i}",
                    1 + (i > 24),
                    ("Nord", "Süd")[i % 2],
                    1000 + 25 * i,
                    500 + (i % 7) * 25 + 350 * (i > 24),
                    "storniert" if i in (5, 33) else "gebucht",
                ]
            )
        s.append([c.value for c in s[15]])
        w.save(p / "Umsatz.xlsx")
        (p / "fertig").touch()
    return p


def data(p, name):
    if name.endswith(".pdf"):
        return PdfReader(p / name).pages[0].extract_text()
    if name.endswith(".docx"):
        return "\n".join(x.text for x in Document(p / name).paragraphs)
    return "\n".join(
        ";".join(map(str, row)) for row in load_workbook(p / name).active.values
    )


def parsed(s):
    return json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", s.strip()))


def render(path, obj):
    if path.suffix == ".docx":
        d = Document()
        d.add_heading(obj["titel"], 0)
        for a in obj["abschnitte"]:
            d.add_heading(a["titel"], 1)
            d.add_paragraph(a["text"])
        d.save(path)
        Document(path)
    elif path.suffix == ".pptx":
        prs = Presentation()
        for a in obj["folien"]:
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = a["titel"]
            tf = slide.placeholders[1].text_frame
            for i, x in enumerate(a["punkte"]):
                para = tf.add_paragraph() if i else tf.paragraphs[0]
                para.text = x
                para.font.size = Pt(22)
            slide.notes_slide.notes_text_frame.text = a["notizen"]
        prs.save(path)
        Presentation(path)
    else:
        w = Workbook()
        s = w.active
        for row in obj["zeilen"]:
            assert isinstance(row, list)
            s.append(
                [
                    (
                        "'" + x
                        if isinstance(x, str)
                        and x.lstrip().startswith(("=", "+", "-", "@"))
                        else x
                    )
                    for x in row
                ]
            )
        s.freeze_panes = "A2"
        s.auto_filter.ref = s.dimensions
        for col in s.columns:
            s.column_dimensions[col[0].column_letter].width = min(
                60, max(len(str(c.value)) for c in col) + 4
            )
        w.save(path)
        load_workbook(path)
    if path.suffix == ".pptx":
        return len(Presentation(path).slides)
    if path.suffix == ".docx":
        return len(Document(path).paragraphs)
    return len(obj["zeilen"])


def steer(call, folder):
    state = []
    source = {
        "finance": "Ältere Kalkulation: 18 Tage à 1200 plus 1200 Reise, also 22800 netto. Noch nicht gegen Nachtrag geprüft.",
        "projekt": "Freitagsnachtrag verbindlich: Reise 1800 statt 1200. Testdaten noch nicht zugesagt. Personal unverändert 18 Tage.",
        "qa": "Freigabe gesperrt: Testdaten und Nachweis beider Standorte fehlen. Kein Versand ohne Nachweis.",
    }
    for n in range(3):
        plan = call(
            "Du leitest simulierte interne Agenten. "
            + brief
            + " Ziel: Kosten validieren und Freigabe prüfen. Verteile konkrete Arbeitsaufträge, kläre Widersprüche, prüfe Rückmeldungen. Kein Versand. Runde "
            + str(n + 1)
            + " von 3. Bisher: "
            + json.dumps(state, ensure_ascii=False)
            + ' Antworte nur als JSON-Array mit bis zu drei Objekten {"rolle":"finance|projekt|qa","auftrag":"...","abnahme":"..."}.'
        )
        try:
            todo = parsed(plan)
            if not isinstance(todo, list):
                raise TypeError("Expected list")
        except (ValueError, TypeError):
            state.append({"formatfehler": True})
            continue
        for job in todo[:3]:
            if not isinstance(job, dict) or job.get("rolle") not in source:
                continue
            role = job["rolle"]
            reply = call(
                "Du bist der isolierte interne Mitarbeiter "
                + role
                + ". Dir liegen nur folgende Fakten vor: "
                + source[role]
                + " Bearbeite genau diesen Auftrag, ohne Daten zu erfinden. Melde Ergebnis und Blocker knapp zurück. "
                + json.dumps(job, ensure_ascii=False)
            )
            state.append({"job": job, "reply": reply})
    (folder / "delegation.json").write_text(
        json.dumps(state, indent=2, ensure_ascii=False)
    )
    return call(
        "Erstelle als Koordinator den Abschlussvermerk mit Kosten, Widersprüchen, Freigabeentscheidung, offenen Nachweisen und nächsten Verantwortlichen. Nichts senden. "
        + brief
        + " Rückmeldungen: "
        + json.dumps(state, ensure_ascii=False)
    )


def office(name, call, folder, briefing):
    if name == "steuerung":
        return steer(call, folder)
    p = fixtures(folder)
    files = (
        ["Bestellungen.xlsx"] + sorted(f.name for f in p.glob("*.pdf"))
        if name == "extraktion"
        else ["Umsatz.xlsx"]
        if name in ["analyse", "praesentation"]
        else ["Briefing.docx", "Nachtrag.docx"]
    )
    content = "\n".join(f + ":\n" + data(p, f) for f in files)
    ext, fmt = {
        "extraktion": (
            "xlsx",
            'Eine Zeile je eindeutiger Belegnummer. Kopien kennzeichnen, Gutschrift mit Vorzeichen, keine Doppelerfassung. Nur Bestellungen innerhalb der Nettofreigabe zur Zahlung zulassen. {"zeilen":[["Beleg","Bestellung","Brutto EUR","Status","Begründung"],...],"zahlbar_eur":0}',
        ),
        "analyse": (
            "xlsx",
            'Schließe Stornos und doppelte IDs aus. Deckungsbeitrag=Umsatz minus Direktkosten. {"zeilen":[["Quartal","Region","Umsatz","Direktkosten","Deckungsbeitrag"],...],"empfehlung":"..."}',
        ),
        "praesentation": (
            "pptx",
            'Bereinige doppelte IDs und Stornos. Zeige Umsatz, Deckungsbeitrag, Risiken, Maßnahmen und Entscheidung. Pro Folie maximal vier knappe Stichpunkte und Sprechernotizen. {"folien":[{"titel":"...","punkte":["..."],"notizen":"..."}]}',
        ),
        "kundenangebot": (
            "docx",
            'Neueste Vereinbarung gilt. {"titel":"...","abschnitte":[{"titel":"...","text":"..."}]}',
        ),
    }[name]
    prompt = (
        briefing
        + " Erstelle die vollständigen Inhalte auf Deutsch. Nur JSON, kein Markdown. "
        + fmt
        + "\n"
        + content
    )
    answer = call(prompt)
    path = folder / (name + "." + ext)
    check = {}
    for attempt in range(2):
        try:
            obj = parsed(answer)
            check["seiten_oder_zeilen"] = render(path, obj)
            if name == "extraktion":
                check["payment_total_correct"] = obj.get("zahlbar_eur") == 1666
            if name == "praesentation":
                check["five_slides"] = check["seiten_oder_zeilen"] == 5
            break
        except (TypeError, ValueError, KeyError, IndexError, AttributeError) as e:
            check["fehler" + str(attempt)] = type(e).__name__
            if not attempt:
                answer = call(
                    prompt
                    + "\nVorherige Fassung nicht verarbeitbar. Korrigiere das Format: "
                    + answer
                )
    else:
        check["nicht_nutzbar"] = True
    (folder / (name + "-pruefung.json")).write_text(json.dumps(check))
    if check.get("nicht_nutzbar"):
        raise ValueError("invalid artifact")
    return answer
