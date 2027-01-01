"""Warqa: a hundred ways to say things, and which of them a rule sends the wrong way."""
import os
from pathlib import Path as _P
HERE, W = str(_P(__file__).resolve().parents[2]), os.environ.get("EXAM", "/tmp/exam")
import sys,json,re,collections; sys.path[:0]=[HERE,W]
from pathlib import Path
from papershelf import spirit,folkask,people
# (sentence, acceptable acts; "mind" = should be left to a mind)
S=[l.rsplit("|",1) for l in """open the java exam from last year|open,find,mind
where did I put my passport scan|find,mind
where is the file with the marks of group 2|find,mind
show me everything about recursion|find,ask,mind
I need the slides on inheritance|find,mind
which of my papers talk about emotion recognition|find,ask,mind
what does the thesis say about data augmentation|ask,mind
explain the difference between a list and a tuple|ask,talk,mind
summarise the document I have open|summary,mind
give me the gist of the first chapter|summary,mind
turn this into a word document|convert,mind
make a pdf out of my notes|convert,mind
convert the exam to word and send it to the head of department|convert,mail,mind
translate this page to arabic|translate,mind
how do I say good luck in french|translate,talk,ask,mind
write an email to my students that the class is cancelled tomorrow|mail,mind
tell my colleague I will be late|mail,mind
draft a reply to the last message|mail,mails,mind
any new messages from the administration|mails,mind
did anyone answer my mail about the schedule|mails,mind
who sent me the exam planning|mails,folk,mind
what's on my plate this week|days,brief,mind
am I free on thursday afternoon|days,when,folk,mind
when is the next meeting|when,ask,folk,mind
put the jury on the 14th at 10 in my calendar|mark,remind,mind
don't let me forget to print the exam tonight|remind,mind
wake me up at 7|remind,mind
remind me every monday to back up my files|remind,mind
how much did I spend on electricity|total,mind
add up the invoices from march|total,mind
what is the phone number of the director|folk,mind
who supervised the thesis about speech|folk,find,mind
do I know someone at the bank|folk,mind
who are the members of the jury of the last defence|folk,mind
make me an exam of 4 exercises on pointers|write,go,mind,sheet,template
create a quiz about databases|write,go,mind,sheet
draw an automaton that accepts words ending in ab|go,mind
draw a flowchart for a login|go,mind
fix the spelling of this text|fix,mind,check
make it more formal|mind,edit,change,write,again
I'm tired|talk,mind
tell me a joke|talk,mind
thank you, that was great|talk,mind,hello
what can you do|me,how,tour,mind
how do I make a backup|how,mind
how can I change the language of the app|how,mind
why is the app so slow today|mind,ask,how,talk
delete the duplicates|go,how,mind,order
tidy up my downloads folder|order,mind
which clients ordered more than once|mind,go
how many orders came back in 2023|mind,go
what sells best in sfax|mind,go
is this reference real|go,check,mind,ask
find me recent papers on speech emotion recognition|go,mind,find,research
compare these two files|go,mind,compare
what changed between version 1 and 2|go,mind,ask,compare
put this on the shelf for next semester|mind,shelf
make a shelf with all my teaching files|shelf,mind
calculate 15% of 2400|mind,talk,calc
what's the weather like|mind,talk
ouvre le dernier examen de java|open,find,mind
où est mon contrat|find,mind
je cherche la feuille de td numéro 3|find,mind
résume-moi ce document|summary,mind
fais-en un fichier word|convert,mind
traduis ça en anglais|translate,mind
écris une lettre pour demander un congé|write,template,mail,mind
réponds au directeur que je suis d'accord|mail,mind
j'ai quoi demain|days,brief,mind
rappelle-moi d'appeler le plombier samedi|remind,mind
combien j'ai payé d'internet cette année|total,mind
quel est le mail de la secrétaire|folk,mind
qui était dans le jury de ma dernière soutenance|folk,mind
prépare un examen de c++ sur les classes|write,go,mind,sheet,template
corrige les fautes de ce texte|fix,mind,check
comment je fais une sauvegarde|how,mind
c'est quoi la différence entre une pile et une file|ask,talk,mind
as-tu bien dormi|talk,mind,me
affiche les commandes retournées|mind,go
combien de clients à sousse|mind,go
supprime ce rappel|mind,remind,go,unremind
annule la réunion de lundi|mind,mark,days
افتح امتحان جافا|open,find,mind
وين نلقى جدول الامتحانات|find,mind
لخص هذا الملف|summary,mind
ترجم هذه الصفحة إلى الفرنسية|translate,mind
حول هذا إلى وورد|convert,mind
شنوة عندي غدوة|days,brief,mind
ذكرني باش نكلم المدير نهار الاثنين|remind,mind
اكتب رسالة إلى الطلبة|mail,write,mind
ما هو رقم هاتف المدير|folk,mind
شكرا برشا|talk,mind,hello
قداش خلصت في الضو|total,mind
من أشرف على هذه الأطروحة|folk,mind
كيفاش نعمل نسخة احتياطية|how,mind
ما الفرق بين المكدس والطابور|ask,talk,mind
win el cours mta3 java|find,mind
chnowa 3andi ghodwa|days,brief,mind
fakkarni bech nab3ath el mail|remind,mind
a3tini noumrou el modir|folk,mind""".split("\n")]
lib=Path(sys.argv[1]); c=collections.Counter(); bad=[]
for t,ok in S:
    ok=ok.split(",")
    try:
        w=spirit.understand(t); fl=spirit._flat(t); a=w["act"] if w else None
        if not w or a in ("ask","find","go","mails","have","brief"):
            b=folkask.asked(lib,t,fl); p=people.asked(lib,t,fl)
            if b or (p and p.get("kind")): a="folk"
    except Exception as e: a="CRASH "+type(e).__name__+str(e)[:60]
    a=a or "mind"
    k="crash" if a.startswith("CRASH") else "left to a mind" if a=="mind" else "right by rule" if a in ok else "wrong rule"
    c[k]+=1
    if k in("wrong rule","crash"): bad.append((t,a,{k:str(v)[:40] for k,v in (w or {}).items() if k!="act"}))
print(len(S),dict(c)); [print("  ",*b) for b in bad]
