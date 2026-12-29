"""The pieces of a text, cut in plain Python, are the ones that SentencePiece itself gives."""
import importlib.util
import io
import random

import pytest

from papershelf.tokens import Pieces

SAY = ["a bar chart with coloured bars", "un circuit électrique avec deux résistances", "شكل هندسي فيه مثلث ودائرة", "the graph of a function on two axes", "a finite state machine with circles", "une photo d'un paysage de montagne", "a table with rows and columns", "organigramme d'un algorithme de tri", "2 + 3 = 5, x² - 4 = 0"] * 40


@pytest.mark.skipif(not importlib.util.find_spec("sentencepiece"), reason="sentencepiece is only needed to compare")
@pytest.mark.parametrize("kind, more", [("bpe", {"normalization_rule_name": "identity", "add_dummy_prefix": False, "remove_extra_whitespaces": False, "byte_fallback": True, "user_defined_symbols": ["▁▁", "<b>"]}), ("bpe", {}), ("unigram", {}), ("unigram", {"byte_fallback": True})])
def test_the_same_pieces_as_the_original(tmp_path, kind, more):
    import sentencepiece
    w = io.BytesIO()
    sentencepiece.SentencePieceTrainer.train(sentence_iterator=iter(SAY), model_writer=w, vocab_size=520 if more.get("byte_fallback") else 230, model_type=kind, hard_vocab_limit=False, minloglevel=2, **more)
    f = tmp_path / "x.model"
    f.write_bytes(w.getvalue())
    old, new = sentencepiece.SentencePieceProcessor(model_file=str(f)), Pieces(f)
    r = random.Random(3)
    words = " ".join(SAY[:9]).split()
    for t in [*SAY[:9], "", "a", "zebra ⚡ 日本", "deux  espaces", "<b>gras</b>", *(" ".join(r.choice(words)[r.randrange(2):] for _ in range(r.randrange(1, 14))) for _ in range(300))]:
        assert new.encode(t) == old.encode(t), t


def test_a_damaged_list(tmp_path):
    (tmp_path / "x.model").write_bytes(b"\x0f\x01rubbish")
    with pytest.raises((ValueError, IndexError)):
        Pieces(tmp_path / "x.model")
