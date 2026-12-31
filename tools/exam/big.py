"""Makes 3000 texts, for a library that has grown."""
import os
from pathlib import Path as _P
HERE, W = str(_P(__file__).resolve().parents[2]), os.environ.get("EXAM", "/tmp/exam")
import random,pathlib,subprocess,sys,time
random.seed(4); W="river lamp engine garden court budget signal protein market teacher student valve matrix harbour winter contract vaccine theorem bridge village copper violin planet battery sentence kitchen forest album treaty sensor".split()
d=pathlib.Path(W+"/big"); d.mkdir(exist_ok=True)
for i in range(3000):
    t=" ".join(random.choices(W,k=2))
    (d/f"{t} {i}.txt").write_text(f"{t.title()} number {i}\n\n"+"\n\n".join(" ".join(random.choices(W,k=60))+"." for _ in range(6)))
