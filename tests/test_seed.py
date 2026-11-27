import pandas as pd
import pytest

from mathkg.seed import load_seed, normalize_qid, title_from_url


@pytest.mark.parametrize("raw", ["wd:Q42", "Q42", "http://www.wikidata.org/entity/Q42"])
def test_normalize_qid(raw):
    assert normalize_qid(raw) == "Q42"


def test_normalize_qid_rejects_garbage():
    with pytest.raises(ValueError):
        normalize_qid("wd:P31")


def test_title_from_url_decodes_and_spaces():
    assert title_from_url("https://en.wikipedia.org/wiki/Iv%C3%A1n_Gutman") == "Iván Gutman"
    assert title_from_url("https://en.wikipedia.org/wiki/AC/DC") == "AC/DC"
    assert title_from_url(None) is None


def test_load_seed(tmp_path):
    csv = tmp_path / "s.csv"
    pd.DataFrame(
        {
            "explore href": [
                "http://www.wikidata.org/entity/Q1",
                "http://www.wikidata.org/entity/Q2",
            ],
            "item-link": ["wd:Q1", "wd:Q2"],
            "tablescraper-selected-row": ["Ada", "Q2"],
            "item-link 2": ["<x>", "<y>"],
            "item-link href 2": [
                "https://en.wikipedia.org/wiki/Ada",
                "https://en.wikipedia.org/wiki/B_c",
            ],
        }
    ).to_csv(csv, index=False)
    df = load_seed(csv)
    assert list(df.columns) == ["qid", "name", "wikipedia_url", "wikipedia_title"]
    assert pd.isna(df.loc[1, "name"])  # bare QID treated as unlabeled
    assert df.loc[1, "wikipedia_title"] == "B c"


def test_real_seed_shape():
    df = load_seed("data/raw/mathematician.csv")
    assert len(df) == 10_000
    assert df.qid.is_unique
    assert df.name.isna().sum() == 17
