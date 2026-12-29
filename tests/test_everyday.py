"""Everyday papers and everyday words, all invented: the dates that have to be told, the titles, and what Warqa understands without a model."""
import subprocess
import sys

import everyday
import pytest

from papershelf import spirit, ways


def test_everyday_papers(tmp_path):
    (tmp_path / "d").mkdir()
    everyday.write(tmp_path / "d")
    subprocess.run([sys.executable, "-m", "papershelf", "build", str(tmp_path / "d"), "-o", str(tmp_path / "l")], check=True, stdout=subprocess.DEVNULL)
    good, all_, miss = everyday.judge(tmp_path / "l")
    assert good == all_ and all_ > 100, miss


def test_everyday_words():
    good, all_, miss = everyday.ask()
    assert good == all_ and all_ > 140, miss


@pytest.mark.parametrize("say", ["what is a finite automaton", "delete the last sentence", "remove the word again", "the background of the study", "update the contract with the new date", "speak about the moon and the sea in old poems", "compare", "I read about dark matter", "write a story about a stencil maker"])
def test_a_way_is_not_seen_where_there_is_none(say):
    assert ways.find(spirit._flat(say)) is None


def test_the_ways_lead_to_pages_that_exist():
    from pathlib import Path
    web = "\n".join(f.read_text(encoding="utf-8") for f in (Path(ways.__file__).parent / "web").glob("*.js"))
    for _, to, *said in ways.WAYS:
        assert len(said) == 3 and all(said)
        assert to.split("?")[0] + ":" in web or f'"{to.split("?")[0]}"' in web or to.split("?")[0] + "," in web, to
