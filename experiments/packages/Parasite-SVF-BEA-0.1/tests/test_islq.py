from parasite_svf.islq import _case_rows


def test_islq_panel_boundary():
    rows = _case_rows()
    assert len(rows) == 32
    assert len({row["case_id"] for row in rows}) == 32
    assert all(2 <= len(row["sources"]) <= 4 for row in rows)
    assert all(len(row["active"]) == 3 for row in rows)
