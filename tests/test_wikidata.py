from mathkg.wikidata import parse_time, parse_value, slim_claims


def snak(dv_type, value):
    return {"snaktype": "value", "datavalue": {"type": dv_type, "value": value}}


def test_parse_time_day_precision():
    assert parse_time({"time": "+1777-04-30T00:00:00Z", "precision": 11}) == {"y": 1777, "p": 11}


def test_parse_time_bce_and_century():
    assert parse_time({"time": "-0287-00-00T00:00:00Z", "precision": 9}) == {"y": -287, "p": 9}
    assert parse_time({"time": "+1500-00-00T00:00:00Z", "precision": 7})["p"] == 7


def test_parse_time_garbage():
    assert parse_time({}) is None
    assert parse_time({"time": "+abc"}) is None


def test_parse_value_kinds():
    assert parse_value(snak("wikibase-entityid", {"id": "Q5", "numeric-id": 5})) == "Q5"
    assert parse_value(snak("wikibase-entityid", {"numeric-id": 7})) == "Q7"
    assert parse_value(snak("globecoordinate", {"latitude": 51.5333, "longitude": 9.9333})) == [
        51.5333,
        9.9333,
    ]
    assert parse_value(snak("string", "Gauss.jpg")) == "Gauss.jpg"
    assert parse_value({"snaktype": "somevalue"}) is None


def stmt(v, rank="normal", quals=None):
    s = {"rank": rank, "mainsnak": snak("wikibase-entityid", {"id": v})}
    if quals:
        s["qualifiers"] = quals
    return s


def test_slim_claims_prefers_preferred_and_drops_deprecated():
    claims = {"P27": [stmt("Q1", "deprecated"), stmt("Q2"), stmt("Q3", "preferred")]}
    assert slim_claims(claims, ["P27"]) == {"P27": [{"v": "Q3"}]}
    claims = {"P27": [stmt("Q1", "deprecated"), stmt("Q2")]}
    assert slim_claims(claims, ["P27"]) == {"P27": [{"v": "Q2"}]}


def test_slim_claims_keeps_date_qualifiers():
    q = {"P585": [snak("time", {"time": "+1936-00-00T00:00:00Z", "precision": 9})]}
    q["P585"][0]["snaktype"] = "value"
    out = slim_claims({"P166": [stmt("Q28835", quals=q)]}, ["P166"])
    assert out["P166"][0]["q"]["P585"] == {"y": 1936, "p": 9}


def test_slim_claims_ignores_unrequested_props():
    assert slim_claims({"P31": [stmt("Q5")]}, ["P27"]) == {}
