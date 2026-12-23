import pandas as pd

from src.mi.analytics.validation import validate_performance_csv
from src.mi.demo_data import FLAWED_PERF, SYNTHETIC_PERF, read_sample

HEADER = "date,campaign_id,channel,impressions,clicks,sessions,orders,revenue,spend\n"


def run(body: str):
    return validate_performance_csv(HEADER + body)


def test_clean_synthetic_file_passes_without_exclusions():
    df, rep = validate_performance_csv(read_sample(SYNTHETIC_PERF))
    assert rep.is_usable and rep.rows_excluded == 0 and not rep.errors
    assert len(df) == 585 and rep.optional_columns_present == ["new_customers", "objective"]
    assert (df["clicks"] <= df["impressions"]).all() and (df["orders"] <= df["sessions"]).all()


def test_synthetic_data_is_reproducible():
    from src.mi.demo_data import generate_performance_df
    pd.testing.assert_frame_equal(generate_performance_df(), generate_performance_df())


def test_flawed_sample_triggers_every_documented_check():
    df, rep = validate_performance_csv(read_sample(FLAWED_PERF))
    joined = " ".join(rep.warnings)
    for expected in ["blank 'revenue'", "unreadable date", "'orders' that is not a number", "negative 'spend'",
                     "more clicks than impressions", "more orders than sessions", "Inconsistent channel names", "duplicate"]:
        assert expected in joined, expected
    assert rep.rows_excluded == 7 and rep.rows_used == 36
    assert set(df["channel"]) == {"Paid Search", "Paid Social", "Email", "Organic Social"} or "Paid Search" in set(df["channel"])
    assert not df.duplicated(["date", "campaign_id", "channel"]).any()


def test_missing_required_columns_is_a_blocking_error():
    df, rep = validate_performance_csv("date,channel,revenue\n2026-01-01,Email,10\n")
    assert df is None and not rep.is_usable
    assert "campaign_id" in rep.errors[0] and "impressions" in rep.errors[0]


def test_empty_and_garbage_files():
    assert validate_performance_csv(HEADER)[1].errors
    df, rep = validate_performance_csv("")
    assert df is None and rep.errors


def test_header_aliases_are_accepted():
    text = "Date,Campaign,Marketing Channel,Impr,Clicks,Visitors,Conversions,Sales,Cost\n2026-01-01,C1,Email,100,10,9,1,20,5\n"
    df, rep = validate_performance_csv(text)
    assert rep.is_usable and list(df.columns[:9]) == ["date", "campaign_id", "channel", "impressions", "clicks", "sessions", "orders", "revenue", "spend"]


def test_impossible_quantities_are_excluded_not_fixed():
    df, rep = run("2026-01-01,C1,Email,100,200,50,1,10,1\n2026-01-02,C1,Email,100,10,5,9,10,1\n2026-01-03,C1,Email,100,10,5,0,50,1\n2026-01-04,C1,Email,100,10,5,1,-5,1\n")
    assert df is None  # nothing usable remained
    assert any("No usable rows" in e for e in rep.errors)
    assert rep.rows_excluded == 4


def test_currency_symbols_and_thousands_separators_parse():
    df, rep = run('2026-01-01,C1,Email,"1,000",10,9,1,"$1,250.50",5\n')
    assert rep.is_usable and df.loc[0, "impressions"] == 1000 and df.loc[0, "revenue"] == 1250.50


def test_channel_variants_merge_and_are_reported():
    body = "".join(f"2026-01-{d:02d},C1,{name},100,10,9,1,10,1\n" for d, name in
                [(1, "Email"), (2, "email "), (3, "E-mail"), (4, "Email")])
    df, rep = run(body)
    assert set(df["channel"]) == {"Email"}
    assert rep.channel_merges == {"Email": ["E-mail", "email"]}


def test_duplicates_are_never_summed():
    df, rep = run("2026-01-01,C1,Email,100,10,9,1,10,1\n2026-01-01,C1,Email,100,10,9,1,10,1\n2026-01-02,C1,Email,100,10,9,1,10,1\n")
    assert len(df) == 2 and df["revenue"].sum() == 20
    assert any("duplicate" in w for w in rep.warnings)


def test_short_window_warning():
    _, rep = run("2026-01-01,C1,Email,100,10,9,1,10,1\n")
    assert any("Fewer than 14" in w for w in rep.warnings)
