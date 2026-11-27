import pandas as pd

from mathkg.disciplines import read_qids
from mathkg.quality import add_display_names, fmt_year


def test_read_qids_detects_column(tmp_path):
    p = tmp_path / "x.csv"
    pd.DataFrame(
        {"name": ["A", "B"], "item-link": ["wd:Q1", "wd:Q22"], "date": ["1 May 1900", ""]}
    ).to_csv(p, index=False)
    assert read_qids(p) == {"Q1", "Q22"}


def test_fmt_year_precisions():
    assert fmt_year(1777, 11) == "1777"
    assert fmt_year(1500, 7) == "15th c."
    assert fmt_year(1880, 8) == "1880s"
    assert fmt_year(-287, 9) == "287 BCE"
    assert fmt_year(None, None) == "?"


def test_display_names_disambiguate_namesakes():
    people = pd.DataFrame(
        {
            "qid": ["Q1", "Q2", "Q3", "Q4"],
            "name": ["John Barrow", "John Barrow", "Ada", "Leonard"],
            "wikipedia_title": [None, None, None, None],
            "birth_year": pd.array([1764, 1808, None, 1934], dtype="Int64"),
            "birth_precision": pd.array([11, 11, None, 11], dtype="Int64"),
            "death_year": pd.array([1848, 1898, None, None], dtype="Int64"),
            "death_precision": pd.array([11, 11, None, None], dtype="Int64"),
        }
    )
    out = add_display_names(people)
    assert out.display_name.tolist() == [
        "John Barrow (1764–1848)",
        "John Barrow (1808–1898)",
        "Ada",
        "Leonard (1934–)",  # no death date: open-ended, not "1934–?"
    ]
    assert out.display_name.is_unique
