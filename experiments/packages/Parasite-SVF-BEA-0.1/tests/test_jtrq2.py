from parasite_svf.jtrq2 import _pair_rows


def test_jtrq2_counts_and_partition_entities():
    optimization = _pair_rows("optimization", 60)
    calibration = _pair_rows("calibration", 30)
    qualification = _pair_rows("qualification", 30)
    assert (len(optimization), len(calibration), len(qualification)) == (240, 120, 120)
    entities = [{row["expected_entity"] for row in rows if row["expected_entity"]}
                for rows in (optimization, calibration, qualification)]
    assert entities[0].isdisjoint(entities[1])
    assert entities[0].isdisjoint(entities[2])
    assert entities[1].isdisjoint(entities[2])
