"""Cross-channel echo detection and the narrow ``--redo-channel-duplicated`` path."""

from __future__ import annotations

import json
import random
from datetime import UTC, datetime
from pathlib import Path

import pytest
from typer.testing import CliRunner

import pursue_index.cli.transcribe_cli as cli_mod
import pursue_index.transcribe.client as client_mod
import pursue_index.transcribe.probe as probe_mod
from pursue_index.cli.commands import app
from pursue_index.scrape.types import CardMetadata, Manifest
from pursue_index.transcribe.anchors import citation_anchors, find_citations
from pursue_index.transcribe.run import looks_channel_duplicated

runner = CliRunner()


@pytest.fixture(autouse=True)
def _paid_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """A paid run resolves its key before anything is sent; give it an env one."""
    monkeypatch.setenv("ASSEMBLYAI_API_KEY", "test-key")
VOCAB = [f"w{i}" for i in range(300)]


def _echo_utterances(merge_share: float = 0.15) -> list[dict]:
    rng = random.Random(7)
    ch1 = [{"speaker": "1A", "text": w} for w in VOCAB]
    ch2: list[dict] = []
    i = 0
    while i < len(VOCAB):
        n = rng.randint(2, 4) if rng.random() < merge_share else 1
        ch2.append({"speaker": "2A", "text": " ".join(VOCAB[i : i + n])})
        i += n
    out: list[dict] = []
    for a, b in zip(ch1, ch2 + [None] * len(ch1), strict=False):
        out.append(a)
        if b:
            out.append(b)
    return out


def _dialogue() -> list[dict]:
    rng = random.Random(3)
    fn = ["the", "a", "and", "to"]
    out = []
    for i in range(120):
        spk = "1A" if i % 2 == 0 else "2A"
        out.append({"speaker": spk, "text": " ".join(
            [f"{spk}x{rng.randint(0, 9999)}", rng.choice(fn), f"{spk}y{rng.randint(0, 9999)}"]
        )})
    return out


def test_merged_utterance_echo_is_flagged() -> None:
    utts = _echo_utterances()
    from pursue_index.transcribe import run

    # The old one-word/repeat test alone misses this shape.
    assert looks_channel_duplicated(utts)
    assert run.channels_echo(utts)


def test_old_test_alone_missed_the_merged_shape(monkeypatch) -> None:
    from pursue_index.transcribe import run

    monkeypatch.setattr(run, "channels_echo", lambda u: False)
    assert not looks_channel_duplicated(_echo_utterances(0.5))


def test_genuine_dialogue_is_not_flagged() -> None:
    assert not looks_channel_duplicated(_dialogue())


def _jaccard_of(utts: list[dict]) -> float:
    from pursue_index.transcribe.channel_echo import channel_word_sequences, echo_jaccard

    seqs = channel_word_sequences(utts)
    return echo_jaccard(seqs["1"], seqs["2"])


def test_threshold_separates_echo_from_dialogue_with_margin(capsys) -> None:
    from pursue_index.transcribe.channel_echo import CHANNEL_ECHO_JACCARD

    echo = min(_jaccard_of(_echo_utterances(m)) for m in (0.15, 0.5))
    dialogue = _jaccard_of(_dialogue())
    with capsys.disabled():
        print(f"\necho jaccard (min of 15%/50% merged)={echo:.3f} "
              f"dialogue jaccard={dialogue:.3f} threshold={CHANNEL_ECHO_JACCARD}")
    assert echo - CHANNEL_ECHO_JACCARD >= 0.15
    assert CHANNEL_ECHO_JACCARD - dialogue >= 0.15


def test_echo_comparison_is_linear_and_capped() -> None:
    """Two 5,000-word random-vocabulary channels finish well under a second.

    For reference, the earlier ``SequenceMatcher(autojunk=False).ratio()`` on
    similar input is quadratic in the worst case and took seconds; not asserted.
    """
    import time

    from pursue_index.transcribe.channel_echo import channel_word_sequences, channels_echo

    rng = random.Random(11)
    vocab = [f"v{i}" for i in range(50)]
    utts = [{"speaker": f"{ch}A", "text": " ".join(rng.choices(vocab, k=5))}
            for _ in range(1000) for ch in (1, 2)]
    assert all(len(v) == 5000 for v in channel_word_sequences(utts).values())
    start = time.perf_counter()
    channels_echo(utts)
    assert time.perf_counter() - start < 0.5


def test_single_channel_is_unaffected() -> None:
    utts = [{"speaker": "A", "text": f"word {i} here"} for i in range(50)]
    assert not looks_channel_duplicated(utts)


# --- redo path -------------------------------------------------------------


def _manifest(path: Path) -> None:
    card = CardMetadata(card_id="aud1", title="t", asset_type="AUD", agency="NASA",
                        dvids_video_id="1")
    path.write_text(Manifest(source_url="https://www.war.gov/uap-csv.csv",
                             fetched_at=datetime.now(UTC), csv_sha256="0" * 64,
                             cards=[card]).model_dump_json(by_alias=True))


def _sidecar(out: Path, utterances: list[dict], multichannel: bool = True) -> dict[str, bytes]:
    d = out / "aud1"
    d.mkdir(parents=True)
    (d / "utterances.jsonl").write_text("".join(json.dumps(u) + "\n" for u in utterances))
    (d / "pages.jsonl").write_text(json.dumps({"page": 1, "text": "old"}) + "\n")
    (d / "meta.json").write_text(json.dumps({
        "card_id": "aud1", "status": "ok", "page_count": 1,
        "utterances_file": "utterances.jsonl",
        "rows": [{"row_key": "", "multichannel": multichannel, "pages": 1,
                  "utterances": len(utterances)}],
    }))
    return {p.name: p.read_bytes() for p in d.iterdir()}


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    repo = tmp_path / "repo"
    (repo / "web/src/content/finds").mkdir(parents=True)
    monkeypatch.setattr(cli_mod, "repo_root", lambda: repo)
    audio = tmp_path / "audio"
    audio.mkdir()
    (audio / "aud1.mp4").write_bytes(b"x")
    manifest = tmp_path / "m.json"
    _manifest(manifest)
    calls: dict[str, list] = {"transcribe": [], "probe": []}

    def fake_transcribe(path, **kw):
        calls["transcribe"].append(kw)
        if calls.get("fail"):
            raise RuntimeError("boom")
        return client_mod.TranscriptResult(
            utterances=[{"speaker": "A", "text": "fresh", "start": 0, "end": 10}],
            audio_duration_s=60.0, speakers=["A"], multichannel=False, raw={})

    def fake_probe(path, **kw):
        calls["probe"].append(path.name)
        return False

    monkeypatch.setattr(client_mod, "transcribe_file", fake_transcribe)
    monkeypatch.setattr(probe_mod, "is_stereo", fake_probe)
    monkeypatch.setattr(probe_mod, "audio_duration_s", lambda p, **kw: 60.0)

    def invoke(*extra: str, budget: str = "1"):
        return runner.invoke(app, [
            "transcribe", "run", "--manifest", str(manifest), "--audio-dir", str(audio),
            "--out", str(tmp_path / "ocr"), "--budget-usd", budget,
            "--approval", "https://github.com/BPSAI/pursue-index/issues/1#issuecomment-1", *extra,
        ])

    return tmp_path / "ocr", repo, calls, invoke


def test_flag_without_live_smoke_is_an_error(env) -> None:
    _, _, _, invoke = env
    r = invoke("--redo-channel-duplicated")
    assert r.exit_code == 2
    assert "requires --live-smoke" in r.stdout


def test_refuses_when_transcript_passes_check(env) -> None:
    out, _, calls, invoke = env
    before = _sidecar(out, _dialogue())
    r = invoke("--live-smoke", "aud1", "--redo-channel-duplicated")
    assert r.exit_code == 2 and "passes the channel-duplication check" in r.stdout
    assert calls["transcribe"] == []
    assert {p.name: p.read_bytes() for p in (out / "aud1").iterdir()} == before


def test_refuses_when_not_multichannel(env) -> None:
    out, _, calls, invoke = env
    _sidecar(out, _echo_utterances(), multichannel=False)
    r = invoke("--live-smoke", "aud1", "--redo-channel-duplicated")
    assert r.exit_code == 2 and "did not run multichannel" in r.stdout
    assert calls["transcribe"] == []


def test_refuses_when_a_find_cites_the_card(env) -> None:
    out, repo, calls, invoke = env
    _sidecar(out, _echo_utterances())
    (repo / "web/src/content/finds/f.mdx").write_text('<Cite card="aud1" page="1" />')
    r = invoke("--live-smoke", "aud1", "--redo-channel-duplicated")
    assert r.exit_code == 2 and "cited by" in r.stdout
    assert calls["transcribe"] == []


def test_success_moves_old_files_and_writes_new(env) -> None:
    out, _, calls, invoke = env
    before = _sidecar(out, _echo_utterances())
    r = invoke("--live-smoke", "aud1", "--redo-channel-duplicated")
    assert r.exit_code == 0, r.stdout
    assert "superseded" in r.stdout
    stamps = list((out / "aud1" / "superseded").iterdir())
    assert len(stamps) == 1
    assert {p.name: p.read_bytes() for p in stamps[0].iterdir()} == before
    assert "fresh" in (out / "aud1" / "pages.jsonl").read_text()
    assert calls["probe"] == [] and len(calls["transcribe"]) == 1


def test_redo_sends_mono_even_when_the_probe_would_say_stereo(env, monkeypatch) -> None:
    """The doubled transcript already proves one signal; a level probe can read
    noise on one channel as a stereo image, so the redo never asks it."""
    out, _, calls, invoke = env
    monkeypatch.setattr(probe_mod, "is_stereo", lambda path, **kw: True)
    _sidecar(out, _echo_utterances())
    r = invoke("--live-smoke", "aud1", "--redo-channel-duplicated")
    assert r.exit_code == 0, r.stdout
    assert [kw.get("multichannel") for kw in calls["transcribe"]] == [False]


def test_failed_run_restores_byte_for_byte(env) -> None:
    out, _, calls, invoke = env
    before = _sidecar(out, _echo_utterances())
    calls["fail"] = True
    r = invoke("--live-smoke", "aud1", "--redo-channel-duplicated")
    assert r.exit_code == 1
    assert {p.name: p.read_bytes() for p in (out / "aud1").iterdir()} == before


def test_refused_budget_restores_and_sends_nothing(env, monkeypatch) -> None:
    out, _, calls, invoke = env
    before = _sidecar(out, _echo_utterances())
    r = invoke("--live-smoke", "aud1", "--redo-channel-duplicated", budget="0.0001")
    assert r.exit_code == 2 and "BUDGET" in r.stdout
    assert calls["transcribe"] == [] and calls["probe"] == []
    assert {p.name: p.read_bytes() for p in (out / "aud1").iterdir()} == before


def test_find_citations_ignores_pages_json(tmp_path: Path) -> None:
    (tmp_path / "web/src/content/finds").mkdir(parents=True)
    pages = tmp_path / "web/public/data/pages.json"
    pages.parent.mkdir(parents=True)
    pages.write_text(json.dumps([{"card_id": "aud1", "page": 1}]))
    assert find_citations("aud1", tmp_path) == []
    assert len(citation_anchors("aud1", tmp_path)) == 1


def _pages_only_sidecar(out: Path, utterances: list[dict]) -> Path:
    """An older sidecar: rendered pages only, no utterance store (as written before it existed)."""
    from pursue_index.transcribe.pages import paginate_utterances

    d = out / "aud1"
    d.mkdir(parents=True)
    pages = paginate_utterances(utterances)
    (d / "pages.jsonl").write_text("".join(
        json.dumps({"page": i, "text": t, "engine": "assemblyai", "confidence": None}) + "\n"
        for i, t in enumerate(pages, 1)))
    (d / "meta.json").write_text(json.dumps({
        "card_id": "aud1", "engine": "assemblyai", "status": "ok", "page_count": len(pages),
        "rows": [{"row_key": "", "multichannel": True, "pages": len(pages)}],
    }))
    return d


def test_utterances_rebuilt_from_pages_match_the_rendered_speakers(tmp_path: Path) -> None:
    from pursue_index.transcribe.redo import utterances_from_pages

    utts = _echo_utterances()
    d = _pages_only_sidecar(tmp_path, utts)
    rebuilt = utterances_from_pages(d)
    assert {u["speaker"] for u in rebuilt} <= {"1A", "2A"}
    assert " ".join(u["text"] for u in rebuilt).split() == " ".join(
        str(u["text"]) for u in utts).split()


def test_a_pages_only_channel_duplicate_is_redoable(tmp_path: Path) -> None:
    from pursue_index.transcribe.redo import redo_refusal

    repo = tmp_path / "repo"
    (repo / "web/src/content/finds").mkdir(parents=True)
    _pages_only_sidecar(tmp_path / "out", _echo_utterances())
    assert redo_refusal("aud1", tmp_path / "out", repo) is None


def test_a_pages_only_genuine_transcript_is_still_refused(tmp_path: Path) -> None:
    from pursue_index.transcribe.redo import redo_refusal

    repo = tmp_path / "repo"
    (repo / "web/src/content/finds").mkdir(parents=True)
    rng = random.Random(7)
    dialogue = [{"speaker": f"{1 + i % 2}A", "text": " ".join(rng.sample(VOCAB, 8))}
                for i in range(60)]
    _pages_only_sidecar(tmp_path / "out", dialogue)
    assert "passes the channel-duplication check" in (redo_refusal("aud1", tmp_path / "out", repo) or "")


# --- crash-safe restore ------------------------------------------------------


def _snapshot(card: Path) -> dict[str, bytes]:
    return {p.name: p.read_bytes() for p in card.iterdir()}


def _superseded_card(tmp_path: Path):
    from pursue_index.transcribe.redo import supersede_sidecar

    out = tmp_path / "out"
    before = _sidecar(out, _echo_utterances())
    card = out / "aud1"
    superseded = supersede_sidecar(card)
    # What a failed run leaves behind.
    (card / "pages.jsonl").write_text("partial")
    (card / "stray.txt").write_text("junk")
    return card, superseded, before


def test_normal_restore_leaves_no_marker(tmp_path: Path) -> None:
    from pursue_index.transcribe.redo import restore_sidecar

    card, superseded, before = _superseded_card(tmp_path)
    restore_sidecar(card, superseded)
    assert _snapshot(card) == before
    assert not (card / "superseded").exists()


def test_crash_mid_restore_is_healed_byte_for_byte(tmp_path: Path, monkeypatch) -> None:
    import os

    from pursue_index.transcribe.redo import complete_interrupted_restore, restore_sidecar

    card, superseded, before = _superseded_card(tmp_path)
    real, moves = os.replace, []

    def flaky(src, dst):
        if moves:
            raise OSError("crash")
        moves.append(src)
        real(src, dst)

    monkeypatch.setattr(os, "replace", flaky)
    with pytest.raises(OSError):
        restore_sidecar(card, superseded)
    assert (card / "superseded" / "RESTORING").exists()
    monkeypatch.setattr(os, "replace", real)
    assert complete_interrupted_restore(card) is True
    assert _snapshot(card) == before
    assert not (card / "superseded").exists()


def test_no_marker_means_no_change(tmp_path: Path) -> None:
    from pursue_index.transcribe.redo import complete_interrupted_restore

    out = tmp_path / "out"
    before = _sidecar(out, _echo_utterances())
    assert complete_interrupted_restore(out / "aud1") is False
    assert _snapshot(out / "aud1") == before


def test_next_redo_attempt_heals_a_leftover_marker(tmp_path: Path) -> None:
    from pursue_index.transcribe.redo import redo_refusal

    card, superseded, before = _superseded_card(tmp_path)
    (card / "superseded" / "RESTORING").write_text(superseded.name + "\n")
    repo = tmp_path / "repo"
    (repo / "web/src/content/finds").mkdir(parents=True)
    assert redo_refusal("aud1", tmp_path / "out", repo) is None
    assert _snapshot(card) == before
