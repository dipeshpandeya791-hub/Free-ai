import pytest
from app.services import planner


def test_frame_count_is_8n_plus_1():
    for sec in (1, 2, 5, 7.5):
        assert (planner.frame_count(sec, 24) - 1) % 8 == 0
    assert planner.frame_count(5, 24) == 121


@pytest.mark.parametrize("ratio", planner.ASPECT_RATIOS)
@pytest.mark.parametrize("quality", planner.QUALITIES)
def test_resolution_multiple_of_32(ratio, quality):
    w, h = planner.resolution_for(ratio, quality)
    assert w % 32 == 0 and h % 32 == 0
    if ratio == "9:16":
        assert h > w
    if ratio == "16:9":
        assert w > h
    if ratio == "1:1":
        assert w == h


def test_resolution_rejects_unknown():
    with pytest.raises(ValueError):
        planner.resolution_for("4:3", "fast")


@pytest.mark.parametrize("total,maxc,expected", [
    (5, 5, [5]), (10, 5, [5, 5]), (15, 5, [5, 5, 5]), (30, 5, [5] * 6), (60, 5, [5] * 12),
    (10, 4, [4, 3, 3]), (7, 10, [7]),
])
def test_split_duration(total, maxc, expected):
    got = planner.split_duration(total, maxc)
    assert got == expected and sum(got) == total and max(got) <= maxc


def test_split_duration_limits():
    with pytest.raises(ValueError):
        planner.split_duration(61, 5)
    with pytest.raises(ValueError):
        planner.split_duration(0, 5)


def test_storyboard_covers_all_scenes_and_repeats_character():
    story = "A fox wakes up. It walks to the river. It catches a fish. Night falls. The fox sleeps."
    board = planner.build_storyboard(story, 30, 5, character="a small red fox with a white tail", style="anime")
    assert len(board.scenes) == 6
    assert sum(s.seconds for s in board.scenes) == 30
    assert [s.scene_number for s in board.scenes] == list(range(1, 7))
    assert all("small red fox" in s.prompt for s in board.scenes)
    assert all(s.prompt.strip() for s in board.scenes)


def test_storyboard_more_sentences_than_scenes():
    story = " ".join(f"Sentence {i}." for i in range(20))
    board = planner.build_storyboard(story, 10, 5)
    assert len(board.scenes) == 2
    assert "Sentence 0." in board.scenes[0].prompt and "Sentence 19." in board.scenes[1].prompt


def test_storyboard_empty_story():
    with pytest.raises(ValueError):
        planner.build_storyboard("   ", 10, 5)


def test_compose_prompt_order_and_unknown_style():
    p = planner.compose_prompt("a cat", style="nope", camera="slow pan", lighting="golden hour")
    assert p.startswith("a cat") and "slow pan" in p and "golden hour" in p
