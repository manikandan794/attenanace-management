"""
These tests exercise the core false-match-prevention algorithm (cosine
threshold + ambiguity margin + multi-frame consensus) directly against
synthetic embeddings, so they run without the InsightFace/ArcFace model or
any camera - the identification MATH is what section 20/66 asks to be
tested, independent of the ML model that produces the vectors.
"""
import numpy as np
import pytest

from app.face_recognition import engine


@pytest.fixture(autouse=True)
def _clean_engine_state(tmp_path, monkeypatch):
    # Isolate each test's embedding files and in-memory index/consensus
    # state so tests can't leak into each other. Patch the module's own
    # `settings` object directly (not a separately re-fetched instance) -
    # engine.py resolves FACE_DATA_DIR through this exact object.
    monkeypatch.setattr(engine.settings, "FACE_DATA_DIR", str(tmp_path))
    engine._index_generation.clear()
    engine._cached_generation.clear()
    engine._cached_matrix.clear()
    engine._cached_owner_ids.clear()
    engine._recent_matches.clear()
    yield


def _unit_vector(seed: int, dim: int = 16) -> np.ndarray:
    rng = np.random.default_rng(seed)
    v = rng.normal(size=dim).astype(np.float32)
    return v / np.linalg.norm(v)


def test_identify_no_data_returns_no_data_reason():
    query = _unit_vector(1)
    result = engine.identify_face(query, "BOYS", min_similarity=0.5, min_margin=0.05)
    assert result["reason"] == "no_data"
    assert result["student_db_id"] is None


def test_identify_clear_match():
    student_vec = _unit_vector(1)
    engine.append_embedding_sample(101, "BOYS", student_vec)
    # A slightly perturbed but very close copy of the same vector.
    query = student_vec + 0.01
    query = query / np.linalg.norm(query)

    result = engine.identify_face(query, "BOYS", min_similarity=0.5, min_margin=0.05)
    assert result["reason"] == "matched"
    assert result["student_db_id"] == 101


def test_identify_rejects_below_threshold():
    engine.append_embedding_sample(101, "BOYS", _unit_vector(1))
    unrelated_query = _unit_vector(999)  # essentially unrelated direction

    result = engine.identify_face(unrelated_query, "BOYS", min_similarity=0.9, min_margin=0.05)
    assert result["reason"] == "below_threshold"
    assert result["student_db_id"] is None


def test_identify_rejects_ambiguous_when_two_students_are_too_close():
    base = _unit_vector(1)
    almost_identical_twin = base + 0.001  # deliberately near-identical
    almost_identical_twin = almost_identical_twin / np.linalg.norm(almost_identical_twin)

    engine.append_embedding_sample(101, "BOYS", base)
    engine.append_embedding_sample(102, "BOYS", almost_identical_twin)

    query = base  # matches student 101 best, but 102 is within the margin
    result = engine.identify_face(query, "BOYS", min_similarity=0.5, min_margin=0.05)
    assert result["reason"] == "ambiguous"
    assert result["student_db_id"] is None  # critical: nobody is ever named


def test_identify_accepts_when_margin_clearly_separates_candidates():
    close = _unit_vector(1)
    far = _unit_vector(2)  # a genuinely different random direction

    engine.append_embedding_sample(101, "BOYS", close)
    engine.append_embedding_sample(102, "BOYS", far)

    query = close + 0.01
    query = query / np.linalg.norm(query)

    result = engine.identify_face(query, "BOYS", min_similarity=0.3, min_margin=0.05)
    assert result["reason"] == "matched"
    assert result["student_db_id"] == 101


def test_hostel_isolation_boys_embeddings_never_match_against_girls_index():
    vec = _unit_vector(1)
    engine.append_embedding_sample(101, "BOYS", vec)
    # Same vector never registered on the GIRLS side.
    result = engine.identify_face(vec, "GIRLS", min_similarity=0.5, min_margin=0.05)
    assert result["reason"] == "no_data"


def test_multi_frame_consensus_requires_consecutive_agreement():
    key = "cam-1"
    assert engine.register_frame_result(key, 101, required_count=3) is False
    assert engine.register_frame_result(key, 101, required_count=3) is False
    assert engine.register_frame_result(key, 101, required_count=3) is True  # 3rd consecutive frame


def test_multi_frame_consensus_resets_on_different_student():
    key = "cam-1"
    engine.register_frame_result(key, 101, required_count=3)
    engine.register_frame_result(key, 101, required_count=3)
    # A different student interrupts the streak -> count must restart.
    confirmed = engine.register_frame_result(key, 102, required_count=3)
    assert confirmed is False
    confirmed_again = engine.register_frame_result(key, 102, required_count=3)
    assert confirmed_again is False  # only 2 consecutive frames for 102 so far


def test_append_and_count_samples_roundtrip():
    assert engine.count_samples(101, "BOYS") == 0
    engine.append_embedding_sample(101, "BOYS", _unit_vector(1))
    engine.append_embedding_sample(101, "BOYS", _unit_vector(2))
    assert engine.count_samples(101, "BOYS") == 2


def test_delete_samples_removes_student_from_index():
    engine.append_embedding_sample(101, "BOYS", _unit_vector(1))
    engine.delete_samples(101, "BOYS")
    assert engine.count_samples(101, "BOYS") == 0
    result = engine.identify_face(_unit_vector(1), "BOYS", min_similarity=0.1, min_margin=0.01)
    assert result["reason"] == "no_data"
