import pandas as pd

from mathkg.enrich import dedupe_edges, lineage_nodes


def test_dedupe_merges_p184_and_p185():
    e = pd.DataFrame(
        [
            ("Qa", "Qs", "advised", None, None, "P184"),
            ("Qa", "Qs", "advised", None, None, "P185"),
            ("Qx", "Qy", "employer", 1900, 1910, "P108"),
            ("Qx", "Qy", "employer", 1895, 1920, "P108"),
        ],
        columns=["src", "dst", "rel", "start", "end", "prop"],
    )
    e["start"] = e["start"].astype("Int64")
    e["end"] = e["end"].astype("Int64")
    out, n_dup = dedupe_edges(e)
    assert n_dup == 2 and len(out) == 2
    adv = out[out.rel == "advised"].iloc[0]
    assert adv.prop == "P184|P185"
    emp = out[out.rel == "employer"].iloc[0]
    assert (emp.start, emp.end) == (1895, 1920)


def test_lineage_keeps_components_touching_roster():
    adv = pd.DataFrame(
        [
            ("Q2", "Q1", "P184"),  # Q1 advised Q2
            ("Q3", "Q2", "P184"),  # Q2 advised Q3 (Q3 outside roster, same component)
            ("Q9", "Q8", "P184"),  # unrelated component
            ("Q1", "Q7", "P1066"),  # Q1 'student of' Q7: mentor partner included
        ],
        columns=["student", "advisor", "prop"],
    )
    graph, detail = lineage_nodes(adv, {"Q2"})
    assert graph == {"Q1", "Q2", "Q3", "Q7"}
    # ancestors (Q1, and Q7 via Q1's 'student of') + direct student Q3 get details
    assert detail == {"Q1", "Q2", "Q3", "Q7"}
    _, detail = lineage_nodes(adv, {"Q1"})
    assert "Q3" not in detail  # grand-student: graph only
