"""Subjects: twenty short texts from cooking to law."""
import os
from pathlib import Path as _P
HERE, W = str(_P(__file__).resolve().parents[2]), os.environ.get("EXAM", "/tmp/exam")
import sys,subprocess,pathlib,json; sys.path[:0]=[HERE]
T="""Recipe|cooking|Lemon tart. Ingredients: 200 g flour, 100 g butter, 3 eggs, 2 lemons. Preheat the oven to 180 degrees. Mix the flour with the butter, line the tin and bake for 35 minutes. Serve cold with mint.
Lease|law|Contrat de bail. Entre les soussignés, le bailleur loue au preneur un appartement de trois pièces. Le loyer mensuel est payable d'avance le cinq de chaque mois. Toute résiliation exige un préavis de trois mois.
Poem|literature|The harbour at dusk. The boats come home like tired birds, the water keeps their names; a lantern counts the evening in small uncertain flames.
Biology|biology|Mitosis. The cell cycle ends with the division of the nucleus. Chromosomes condense in prophase, align in metaphase and separate in anaphase. The cytoplasm divides during cytokinesis.
Chemistry|chemistry|Titration of an acid with a base. Sodium hydroxide is added drop by drop to hydrochloric acid until the indicator turns pink. The concentration follows from the volume at equivalence.
History|history|The fall of Carthage. After the third Punic war the city was destroyed in 146 BC. The Roman senate made the territory a province and later settled veterans there.
Football|sport|Training plan for the under-15 team. Warm up for ten minutes, then passing drills in pairs. The match on Saturday starts at 15:00. Bring shin guards and water.
Marketing|business|Campaign for spring. The target group are women between 25 and 40 who buy decoration online. The budget is split between Instagram advertisements and flyers. We measure the cost of each order.
Medicine|medicine|Hypertension in adults. Blood pressure above 140/90 mmHg on two visits is treated. First choice is an ACE inhibitor. Check potassium and creatinine after two weeks.
Physics|physics|Free fall. A body of mass m falls with acceleration g. The velocity after t seconds is g t and the distance is half g t squared. Air resistance is neglected.
Psychology|psychology|Attachment in early childhood. Children who are comforted reliably explore more and cry less. The strange situation test observes the reunion with the mother.
Geography|geography|Rivers of North Africa. The Medjerda rises in Algeria and flows to the Gulf of Tunis. Its valley is the most fertile region of the country.
Music|music|Guitar lesson 4. The chord of G major is played with three fingers. Practise the change between G, C and D slowly with a metronome at 60 beats.
Religion|religion|خطبة الجمعة. الحمد لله رب العالمين. موضوعنا اليوم هو الصدق في القول والعمل وأثره في المجتمع والأسرة.
Insurance|admin|Attestation d'assurance automobile. Le véhicule immatriculé 123 TU 4567 est assuré du 1er janvier au 31 décembre. Conducteur principal : Nadia Mansour.
Garden|garden|Tomatoes on the balcony. Sow the seeds in March on the window sill and plant them out after the last frost. Water in the morning and remove side shoots.
Networks|computing|The TCP handshake. The client sends SYN, the server answers SYN ACK and the client confirms with ACK. Lost packets are sent again after a timeout.
Maths|mathematics|Integrals by parts. Let u and v be differentiable functions on the interval. Then the integral of u dv equals uv minus the integral of v du.
Philosophy|philosophy|On freedom. If every event has a cause, can an act be free? Kant answers that the moral law shows us a freedom that experience cannot prove.
Travel|travel|Trip to Istanbul. Flight on 4 May at 9:20, hotel near Galata. Day one: Hagia Sophia and the covered bazaar. Day two: ferry to the islands.""".split("\n")
d=pathlib.Path(W+"/kinds"); d.mkdir(exist_ok=True)
for i,l in enumerate(T): n,s,t=l.split("|",2); (d/f"scan{i:03}.txt").write_text(t,encoding="utf8")
subprocess.run([sys.executable,"-m","papershelf","build",str(d),"-o",W+"/kindslib"],cwd=HERE,capture_output=True)
from papershelf.spells import Room
by={m["file"]:m for m in Room(W+"/kindslib").all}
for i,l in enumerate(T):
    n,s,t=l.split("|",2); m=by.get(f"scan{i:03}.txt")
    print(f"{s:12}",m and (m["subject"],m.get("subject_sure"),m["kind"],m["title"][:40]))
