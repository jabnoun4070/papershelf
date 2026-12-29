"""An invented lesson as a PDF with drawings, a table, formulas and references."""
import sys
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.platypus import Table


def make(f: Path):
    c = canvas.Canvas(str(f), pagesize=A4)
    c.setTitle("A lesson with figures")
    for n in range(1, 4):
        c.setFont("Helvetica-Bold", 18)
        c.drawString(60, 780, "A lesson with figures" if n == 1 else f"{n}. Part {n} of the lesson")
        c.setFont("Helvetica", 11)
        for i, t in enumerate(["This lesson explains how a circuit is drawn and what its parts are called.", "The current is the same in every part of a series circuit. The voltages add up.", f"Table {n} compares three lamps, and Figure {n} shows the circuit that was measured.", "Definition: a node is a point where three or more wires meet.", "The energy is E = P t, where P is the power and t the time."]):
            c.drawString(60, 745 - 18 * i, t)
        c.rect(150, 520, 260, 110)
        c.circle(280, 630, 14)
        c.rect(230, 512, 100, 16, fill=0)
        c.line(150, 575, 130, 575)
        c.drawString(262, 495, "R = 4 ohm")
        c.drawString(180, 470, f"Figure {n}. A circuit with one lamp and one resistor.")
        c.drawString(180, 430, f"Table {n}. Three lamps.")
        t = Table([["Lamp", "Power (W)", "Current (A)"], ["A", "40", "0.17"], ["B", "60", "0.26"], ["C", str(90 + n), "0.43"]], colWidths=90)
        t.setStyle([("GRID", (0, 0), (-1, -1), .7, colors.black)])
        t.wrapOn(c, 400, 200)
        t.drawOn(c, 150, 340)
        if n == 3:
            c.setFont("Helvetica-Bold", 13)
            c.drawString(60, 290, "References")
            c.setFont("Helvetica", 10)
            c.drawString(60, 270, "[1] S. Example, K. Sample. Lamps and wires. Journal of Examples, 12(3), 2019.")
            c.drawString(60, 255, "[2] I. Specimen. A short course on circuits. Example Press, 2021.")
        c.showPage()
    c.save()


if __name__ == "__main__":
    make(Path(sys.argv[1]) / "lesson with figures.pdf")
