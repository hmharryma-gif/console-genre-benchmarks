"""Console genre benchmarks. Launch with streamlit run app.py."""

from pathlib import Path
import altair as alt
import pandas as pd
import streamlit as st

DATA = Path(__file__).with_name("console_sales.csv")
CONSOLES = {"Both consoles": None, "PS4": "PS4", "Xbox One": "XOne"}
PERIODS = {
    "2013–2017": (2013, 2017),
    "2013–2015": (2013, 2015),
    "2016–2017": (2016, 2017),
}
TESTS = ["Baseline", "Exclude top 1%", "Keep first duplicate", "Keep last duplicate"]
INK, TEAL, AMBER = "#142F3B", "#00776F", "#AF510C"
MINIMUM = 30
PLATFORM_MINIMUM = 15


def copy_count(millions):
    return f"{millions * 1_000_000:,.0f}" if pd.notna(millions) else "Unknown"


@st.cache_data(show_spinner=False)
def load_data(path, modified):
    frame = pd.read_csv(path)
    fields = {"source_row", "title", "console", "genre", "release_date", "total_sales"}
    if not fields <= set(frame):
        raise ValueError("The dataset is missing a required column.")
    for column in ("title", "console", "genre"):
        frame[column] = frame[column].str.strip()
    frame["year"] = pd.to_datetime(frame.release_date, errors="raise").dt.year
    frame["total_sales"] = pd.to_numeric(frame.total_sales, errors="raise")
    if (
        frame.source_row.duplicated().any()
        or frame.total_sales.lt(0).any()
        or frame[["source_row", "title", "console", "genre", "year"]].isna().any().any()
        or not frame.console.isin(["PS4", "XOne"]).all()
        or not frame.year.between(2013, 2017).all()
    ):
        raise ValueError(
            "Check source rows, platform names, release years and sales values."
        )
    frame["key"] = frame.title.str.casefold() + "||" + frame.console.str.casefold()
    return frame.sort_values("source_row").reset_index(drop=True)


def scenario(data, test):
    # Resolve keys once across the full window, before filtering by release year.
    if test == TESTS[2]:
        return data.drop_duplicates("key", keep="first")
    if test == TESTS[3]:
        return data.drop_duplicates("key", keep="last")
    base = data[~data.key.duplicated(keep=False)]
    if test == TESTS[1]:
        cutoff = base.total_sales.quantile(0.99)
        return base[~base.total_sales.gt(cutoff)]
    return base


def subset(data, console, period):
    start, end = PERIODS[period]
    rows = data[data.year.between(start, end)]
    return rows if not CONSOLES[console] else rows[rows.console.eq(CONSOLES[console])]


def summary(rows, minimum):
    agg = (
        rows.groupby("genre")
        .total_sales.agg(
            listed="size",
            observed="count",
            median="median",
            q1=lambda x: x.quantile(0.25),
            q3=lambda x: x.quantile(0.75),
        )
        .reset_index()
    )
    agg["coverage"] = agg.observed / agg.listed
    agg["eligible"] = agg.observed.ge(minimum)
    agg["rank"] = (
        agg["median"]
        .where(agg.eligible)
        .round(8)
        .rank(ascending=False, method="min")
        .astype("Int64")
    )
    return agg.sort_values(["rank", "genre"], na_position="last").reset_index(drop=True)


def table_for_people(stats):
    out = pd.DataFrame(
        {
            "Genre": stats.genre,
            "Rank": stats["rank"],
            "Observed": stats.observed,
            "Listed": stats.listed,
            "Coverage": stats.coverage.map("{:.1%}".format),
        }
    )
    for heading, key in [
        ("Median", "median"),
        ("25th pct.", "q1"),
        ("75th pct.", "q3"),
    ]:
        out[heading] = (stats[key] * 1_000_000).round().astype("Int64")
    return out


def decision(stats):
    eligible = stats[stats.eligible]
    if eligible.empty:
        return (
            "Too few sales records to rank genres",
            "Try a wider period or combine platforms.",
        )
    first = eligible.iloc[0]
    leaders = eligible.loc[eligible["rank"].eq(1), "genre"].tolist()
    if len(leaders) > 1:
        title = " and ".join(leaders) + " share the highest median"
    else:
        title = (
            f"{first.genre} leads with a median of {copy_count(first['median'])} copies"
        )
    detail = f"{first.genre} has sales for {first.observed} of {first.listed} releases ({first.coverage:.1%})."
    if len(eligible) > 1 and len(leaders) == 1:
        second = eligible.iloc[1]
        detail += f" {second.genre} follows at {copy_count(second['median'])} copies."
    return title, detail


def ranking_chart(stats):
    top = stats[stats.eligible].head(7).copy()
    if top.empty:
        return
    top["copies"] = (top["median"] * 1_000_000).round()
    top["shade"] = top.genre.map({"Shooter": TEAL, "Sports": AMBER}).fillna("#7793A2")
    base = alt.Chart(top).encode(
        y=alt.Y(
            "genre:N",
            sort=top.genre.tolist(),
            title=None,
            axis=alt.Axis(
                labelFontSize=14,
                labelLimit=180,
                domain=False,
                ticks=False,
                labelPadding=10,
            ),
        ),
        x=alt.X(
            "copies:Q",
            title=None,
            axis=None,
            scale=alt.Scale(domain=[0, max(1, top.copies.max() * 1.31)]),
        ),
        tooltip=[
            alt.Tooltip("genre:N", title="Genre"),
            alt.Tooltip("copies:Q", title="Median copies", format=",.0f"),
            alt.Tooltip("observed:Q", title="Sales records"),
            alt.Tooltip("coverage:Q", title="Coverage", format=".1%"),
        ],
    )
    bars = base.mark_bar(size=22, cornerRadiusEnd=3).encode(
        color=alt.Color("shade:N", scale=None, legend=None)
    )
    labels = base.mark_text(align="left", dx=8, fontSize=14, fontWeight="bold").encode(
        text=alt.Text("copies:Q", format=",.0f")
    )
    plot = (
        (bars + labels).properties(height=43 * len(top)).configure_view(strokeWidth=0)
    )
    st.altair_chart(plot, width="stretch")


def display_table(table):
    config = {
        c: st.column_config.NumberColumn(format="localized")
        for c in ["Median", "25th pct.", "75th pct."]
        if c in table
    }
    st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        column_config=config,
        height=min(460, 39 + 35 * len(table)),
    )


def comparison(scoped, period):
    frames = []
    for machine in ("PS4", "Xbox One"):
        t = summary(subset(scoped, machine, period), PLATFORM_MINIMUM)
        t["platform"] = machine
        frames.append(t)
    joined = pd.concat(frames)
    preferred = ["Shooter", "Sports", "Action-Adventure"]
    options = [g for g in preferred if g in joined.genre.values] + sorted(
        set(joined.genre) - set(preferred)
    )
    chosen = st.multiselect(
        "Genres to compare", options, default=options[:3], key="compare_genres"
    )
    if not chosen:
        st.info("Choose one or more genres to see the two platforms.")
        return
    shown = joined[joined.genre.isin(chosen)].copy()
    rows = []
    for genre in chosen:
        item = {"Genre": genre}
        for machine in ("PS4", "Xbox One"):
            a = shown[(shown.genre == genre) & (shown.platform == machine)]
            if a.empty:
                item[machine + " median"], item[machine + " coverage"] = (
                    "No data",
                    "0 of 0",
                )
            else:
                x = a.iloc[0]
                item[machine + " median"] = (
                    copy_count(x["median"]) if x.eligible else "Small sample"
                )
                item[machine + " coverage"] = (
                    f"{x.observed} of {x.listed} ({x.coverage:.1%})"
                )
        rows.append(item)
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    st.caption(
        "Medians are in copies. A platform needs 15 observed sales records per genre. Coverage shows observed out of listed releases."
    )
    for machine in ("PS4", "Xbox One"):
        selected = shown[(shown.platform == machine) & shown.eligible]
        if len(selected) >= 2:
            leader = selected["median"].max()
            winners = selected.loc[
                selected["median"].round(8).eq(round(leader, 8)), "genre"
            ]
            st.markdown(
                f"**{machine}**  ·  {' and '.join(winners)} at {copy_count(leader)} copies, the highest eligible median among your selections."
            )
    st.download_button(
        "Download comparison",
        pd.DataFrame(rows).to_csv(index=False),
        "platform_comparison.csv",
        "text/csv",
    )


def stability(data):
    st.subheader("Does the shortlist change?")
    st.write(
        "These checks always use the full study design. The controls at the top only affect the first two tabs."
    )
    cases = [
        ("All releases", "Both consoles", "2013–2017", TESTS[0]),
        ("PS4", "PS4", "2013–2017", TESTS[0]),
        ("Xbox One", "Xbox One", "2013–2017", TESTS[0]),
    ]
    cases += [(p, "Both consoles", p, TESTS[0]) for p in list(PERIODS)[1:]]
    cases += [(test, "Both consoles", "2013–2017", test) for test in TESTS[1:]]
    results, records, pairs = [], [], []
    for label, machine, period, test in cases:
        rows = subset(scenario(data, test), machine, period)
        minimum = MINIMUM if machine == "Both consoles" else PLATFORM_MINIMUM
        stats = summary(rows, minimum)
        shortlist = stats[stats.eligible].head(2)
        pairs.append(set(shortlist.genre))
        item = {
            "Check": label,
            "Observed": int(rows.total_sales.count()),
            "Eligible genres": int(stats.eligible.sum()),
        }
        for i in (0, 1):
            key = ["First", "Second"][i]
            item[key] = (
                f"{shortlist.iloc[i].genre}   {copy_count(shortlist.iloc[i]['median'])}"
                if len(shortlist) > i
                else "Insufficient data"
            )
        results.append(item)
        records.append(table_for_people(stats).assign(Check=label, Minimum=minimum))
    if len(pairs[0]) == 2 and all(pair == pairs[0] for pair in pairs):
        st.markdown(
            "**"
            + " and ".join(sorted(pairs[0]))
            + " hold the top two spots in all eight comparisons. Their order varies.**"
        )
    st.dataframe(pd.DataFrame(results), hide_index=True, width="stretch", height=325)
    st.caption(
        "First and second show median copies per release. Each comparison uses at least 30 observations per genre, or 15 on a single platform. The early period has relatively few eligible genres."
    )
    st.download_button(
        "Download all checks",
        pd.concat(records).to_csv(index=False),
        "all_checks.csv",
        "text/csv",
    )


def main():
    st.set_page_config(
        page_title="Console genre benchmarks", layout="wide", page_icon="🎮"
    )
    st.markdown(
        """<style>
    .block-container{padding-top:3.3rem;max-width:1220px;padding-bottom:3rem}
    h1,h2,h3 {letter-spacing:-.028em !important}
    h1{font-size:2.35rem !important;padding:.1rem 0 .25rem !important}
    h2{font-size:1.62rem !important} h3{font-size:1.2rem !important}
    div[data-testid="stMetricValue"]{font-size:1.85rem;font-weight:650}
    .overline{font-size:.76rem;font-weight:750;letter-spacing:.15em;color:#0a9084;margin-bottom:5px}
    div[data-baseweb="tab-list"]{gap:1.5rem}
    div[data-testid="stTabs"] [role="tab"] p{font-weight:600;font-size:1rem}
    </style>""",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="overline">PUBLISHING STRATEGY</div>', unsafe_allow_html=True
    )
    st.title("Console genre benchmarks")
    st.write(
        "Which genres merit more market research? Compare recorded sales for PS4 and Xbox One releases from 2013 to 2017."
    )
    try:
        data = load_data(DATA, DATA.stat().st_mtime_ns)
    except (OSError, ValueError, KeyError) as exc:
        st.error(f"Check console_sales.csv beside app.py. {exc}")
        st.stop()
    p, y, t = st.columns([1.1, 1, 1.35])
    console = p.selectbox("Platform", list(CONSOLES))
    period = y.selectbox("Release years", list(PERIODS))
    test = t.selectbox(
        "Sensitivity check",
        TESTS,
        help="The baseline sets aside repeated title and console pairs. Each test changes one rule. See Data notes for details.",
    )
    scoped = scenario(data, test)
    rows = subset(scoped, console, period)
    minimum = MINIMUM if console == "Both consoles" else PLATFORM_MINIMUM
    stats = summary(rows, minimum)
    a, b, c, d = st.columns(4)
    a.metric("Listed releases", f"{len(rows):,}")
    b.metric("With sales", f"{rows.total_sales.count():,}")
    c.metric(
        "Sales coverage",
        f"{rows.total_sales.notna().mean():.1%}" if len(rows) else "N/A",
    )
    d.metric("Median copies", copy_count(rows.total_sales.median()))
    ranking, compare, checks, notes = st.tabs(
        ["Genre rankings", "Compare platforms", "Stability checks", "Data notes"]
    )
    with ranking:
        heading, detail = decision(stats)
        st.header(heading)
        st.write(detail)
        left, right = st.columns([1.9, 1], gap="large")
        with left:
            st.subheader("Median copies by genre")
            ranking_chart(stats)
            st.caption(
                f"Showing up to seven genres. {stats.eligible.sum()} meet the minimum of {minimum} observed sales records."
            )
        with right:
            st.subheader("Reading the results")
            st.write(
                "A median describes a typical release. The middle half of sales falls between the 25th and 75th percentiles."
            )
            st.write(
                f"**{rows.total_sales.isna().sum():,} releases have no reported sales figure.** A low reporting rate can change the ranking. Missing values stay unknown."
            )
            st.write(
                "Use this list to plan research. Current demand and profitability require separate evidence."
            )
        st.subheader("All genres")
        st.caption(
            "Sales figures are in copies. A blank rank marks a group below the sample minimum. A blank sales value means no sales data."
        )
        table = table_for_people(stats)
        display_table(table)
        export = table.assign(
            Platform=console, Period=period, Scenario=test, Minimum=minimum
        )
        st.download_button(
            "Download rankings",
            export.to_csv(index=False),
            "genre_rankings.csv",
            "text/csv",
        )
    with compare:
        st.subheader("How does each genre perform on the two consoles?")
        st.caption(
            f"Both consoles appear here for {period} under the {test.lower()} rule. The Platform control applies only to Genre rankings."
        )
        comparison(scoped, period)
    with checks:
        stability(data)
    with notes:
        base = scenario(data, TESTS[0])
        ambiguous = data[data.key.duplicated(keep=False)]
        st.subheader("What counts as a release?")
        st.write(
            "One observation represents a game on one console. A title on both platforms contributes two observations. Sales represent cumulative copies in the source, with different lengths of time on the market."
        )
        st.markdown(
            f"""The original VGChartz file contains 64,016 rows. The app uses the {len(data):,} PS4 and Xbox One rows from 2013–2017. The baseline sets aside all {len(ambiguous)} rows from {ambiguous.key.nunique()} repeated title and console pairs, leaving {len(base):,} releases. Of those, {base.total_sales.count():,} have reported sales. The {base.total_sales.eq(0).sum()} reported zeros stay in the analysis. We count missing entries only when measuring coverage."""
        )
        st.subheader("How the checks work")
        cutoff = base.total_sales.quantile(0.99)
        st.write(
            f"Exclude top 1% removes {base.total_sales.gt(cutoff).sum()} records above the full baseline’s 99th percentile ({copy_count(cutoff)} copies) before applying platform and year filters. This preserves one cutoff across comparisons. Coverage uses the remaining rows."
        )
        st.write(
            "The duplicate checks keep the first or last source row for each repeated key. File order is arbitrary, so these tests show sensitivity to that choice. The baseline avoids picking a winner."
        )
        st.write(
            "Pooled rankings require 30 observed outcomes per genre. A single platform requires 15. These are reporting rules. They do not establish significance or remove bias from missing sales."
        )
        st.write(
            "Release years group games by launch date. The two periods have different exposure times, so differences cannot establish a demand trend."
        )
        with st.expander("Review repeated keys"):
            st.dataframe(
                ambiguous.sort_values(["key", "source_row"])[
                    ["source_row", "title", "console", "release_date", "total_sales"]
                ],
                hide_index=True,
                width="stretch",
            )
            st.caption(
                "This audit view preserves total_sales in the original unit of millions of copies."
            )
        st.markdown(
            "[Dataset reference on Kaggle](https://www.kaggle.com/datasets/asaniczka/video-game-sales-2024)"
        )
    st.divider()
    st.caption(
        "Harry Ma  /  Descriptive analytics  /  VGChartz historical sales  /  Sales unit: copies"
    )


if __name__ == "__main__":
    main()
