import pytest

from src.mi import demo_data, travel_data
from src.mi.research_io import parse_research_csv


def test_sample_files_parse_with_stable_refs():
    for name, n in [(travel_data.TRAVEL_RESEARCH, 22)]:
        rows, warns = parse_research_csv(demo_data.read_sample(name))
        assert len(rows) == n and rows[0]["ref"] == "R001" and rows[-1]["ref"] == f"R{n:03d}"


def test_template_example_rows_are_skipped():
    with pytest.raises(ValueError, match="blank or an example"):
        parse_research_csv(demo_data.read_sample(demo_data.RESEARCH_TEMPLATE))


def test_missing_text_column_gives_actionable_error():
    with pytest.raises(ValueError, match="column named 'text'"):
        parse_research_csv("name,age\nA,3\n")


def test_aliases_extras_and_limits():
    rows, warns = parse_research_csv("Feedback,Source,Occasion\nlove it,review,birthday\n,review,x\n")
    assert rows == [{"ref": "R001", "text": "love it", "source": "review", "occasion": "birthday"}]
    assert any("blank" in w for w in warns) and any("Fewer than 10" in w for w in warns)
    big = "text\n" + "\n".join(f"row {i}" for i in range(20))
    rows, warns = parse_research_csv(big, max_rows=5)
    assert len(rows) == 5 and any("first 5" in w for w in warns)


def test_injection_sample_is_caught_before_ai():
    from src.mi.ai.sanitize import prepare_research_rows
    rows, _ = parse_research_csv(demo_data.read_sample(demo_data.RESEARCH_INJECTION))
    prep = prepare_research_rows(rows, 150, 500)
    assert len(prep["flagged"]) == 2 and len(prep["rows"]) == 4
