---
app: Papershelf
name: Draw a figure for an exam
since: 2.9
where: Writing, Draw an exam figure. In an exercise sheet: Exam figure. Or tell Warqa: draw …
needs: FlowCraft 2.5 or newer on the same computer
see: put-in-a-drawing
chapter: Make and change
go: figure
ask: draw figure circuit automaton logic gates graph tree exam dfa | figure circuit automate portes logiques graphe arbre dessiner | رسم شكل دارة آلي بيان شجرة بوابات اختبار
fr: Ouvre Écrire, puis Dessiner une figure d’examen, et dis-la en quelques mots. Une figure est pour les élèves, l’autre a les réponses.
ar: افتح الكتابة ثم ارسم شكلا للاختبار وقله ببضع كلمات. شكل للتلاميذ وآخر مع الأجوبة.
---

**What.** A circuit, logic gates, an automaton, a graph or a binary tree, from a few words in French, English or Arabic, or from a short text. One figure is for the students, one has the answers.

**When.** You write an exam or a course and need a clean figure whose answers are right.

**Steps.**
1. Open **Writing**, then **Draw an exam figure**. The first time, press **Yes, let it draw here**.
2. Say which figure you need and press **Draw the figure**. The text of the figure appears: compare it with your request, and change it if needed.
3. Choose what the students do not see, for example **Hide the letters**.
4. Look at **For the students** and **With the answers**.
5. Press **Put it into an exercise sheet**, save it as PNG or SVG, or press **Open in FlowCraft** to move its parts.
6. In the sheet, **PDFs with the answers** prints the answers. **Make the versions** gives the figure other values.

**Example.** *A circuit with a 12 V battery, R1 = 4 Ω in series with R2 = 6 Ω and R3 = 3 Ω in parallel* gives `E 12 V - R1 4 Ω - (R2 6 Ω | R3 3 Ω)`. With the answers: 6 Ω, 2 A, and the voltage and current of each resistor.

**Good to know.** What stands in `{ }` is for the answers only: `R3 {3 Ω}`, `q0 -{a}-> q1`, `bst: 50 30 70 {45}`. A whole arrow in `{ }` is not drawn for the students at all. An automaton can be given by its words: `accept: ends with ab and even number of a`, or by an expression: `regex: (a|b)*ab`. The answers are calculated, not written by a model.

**Limits.** Circuits have to be made of series and parallel parts, with the source in the main loop. At most 24 parts or circles. If a model wrote the text, compare it with your request.
