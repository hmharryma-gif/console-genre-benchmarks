"""Console genre benchmarks. Launch with streamlit run app.py."""

import re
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


def study_checks(data):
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
    return results, records, pairs


def stability(data):
    st.subheader("Does the shortlist change?")
    st.write(
        "These eight checks use fixed settings, independent of your dashboard filters."
    )
    results, records, pairs = study_checks(data)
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


# The language model here is a small supervised intent classifier.
# It routes questions only. Every sales result comes from the dashboard functions.
EXAMPLES = {
    "rank": [
        "which genre leads",
        "which two should we shortlist",
        "rank by typical sales",
        "what are the top genres",
        "which comes first",
        "who wins",
        "what sells best",
        "highest median copies",
        "best selling genre",
        "show me the rankings",
        "which genres should we research",
        "what is your recommendation",
        "top two genres by median",
        "what is in second place",
        "lowest ranked genre",
        "what about the other console",
        "which game types perform well",
        "哪种游戏销量最高",
        "排名第一",
        "推荐哪个类型",
    ],
    "compare": [
        "compare the two consoles",
        "how do these genres compare",
        "compare these genres",
        "what is the difference between them",
        "how do they stack up",
        "show side by side",
        "which console is stronger",
        "how big is the gap",
        "compare medians",
        "versus",
        "does the platform matter",
        "contrast the platforms",
        "比较两个平台",
        "差多少",
    ],
    "coverage": [
        "how much data is missing",
        "how complete is the sample",
        "what is the coverage",
        "how many releases have sales",
        "how many records do we have",
        "sample size",
        "missing values",
        "how many games are listed",
        "how many observations",
        "which genre has the best coverage",
        "how many zeros",
        "reporting rate",
        "coverage",
        "有多少条数据",
        "覆盖率",
        "缺失值",
    ],
    "distribution": [
        "median",
        "mean",
        "average",
        "what was a typical release",
        "what is the median sales figure",
        "show the sales distribution",
        "how spread out are the results",
        "show quartiles",
        "what is the average",
        "middle half of sales",
        "are sales skewed",
        "total copies sold",
        "mean versus median",
        "how many copies sold",
        "median copies",
        "how much did it sell",
        "销量中位数",
        "平均销量",
        "总销量",
    ],
    "stability": [
        "how stable is the shortlist",
        "does our shortlist hold up",
        "is the result robust",
        "do the winners change",
        "what about the sensitivity checks",
        "how reliable are the results",
        "do outliers drive the result",
        "what happens in the eight checks",
        "stability",
        "do the leaders stay the same",
        "is this robust to outliers",
        "稳健性",
        "结论稳定吗",
    ],
    "method": [
        "why use the median",
        "how did you clean the data",
        "what does coverage mean",
        "what is a release",
        "how are rankings calculated",
        "explain the methodology",
        "what is the minimum sample",
        "how do you treat duplicates",
        "where is the data from",
        "why exclude missing sales",
        "what is your source",
        "how does this chatbot work",
        "what are the rules",
        "why use a threshold",
        "数据来源",
        "为什么用中位数",
    ],
    "limits": [
        "can you forecast next year",
        "predict future demand",
        "will this turn a profit",
        "which will make money",
        "what causes better sales",
        "what are the limitations",
        "does this tell us what to launch",
        "how much revenue",
        "what is the risk",
        "why does it sell better",
        "current market demand",
        "预测销量",
        "利润",
        "市场需求",
    ],
    "help": [
        "hello",
        "help",
        "hi",
        "thanks",
        "thank you",
        "how do i use this",
        "what can i ask",
        "what can you do",
        "how do i get started",
        "你好",
        "能问什么",
    ],
}
HELP = (
    "I can check rankings, coverage, sales distributions and the eight sensitivity checks. "
    "Try “Compare Shooter and Sports on PS4” or “How much sales data is missing?”"
)
LIMIT = (
    "The file covers cumulative copies for PS4 and Xbox One releases from 2013 to 2017. "
    "It cannot establish causes, forecast demand or show profit. Check recent comparable games, prices and costs before funding a launch."
)
SUGGESTIONS = [
    "Which genre leads on PS4?",
    "What about Xbox One?",
    "How stable is the shortlist?",
]


@st.cache_resource(show_spinner=False)
def question_model():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.pipeline import FeatureUnion
    from sklearn.preprocessing import normalize
    from sklearn.svm import LinearSVC

    texts, labels = zip(
        *[(q, label) for label, items in EXAMPLES.items() for q in items]
    )
    features = FeatureUnion(
        [
            ("words", TfidfVectorizer(ngram_range=(1, 2), stop_words="english")),
            ("characters", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5))),
        ]
    )
    vectors = normalize(features.fit_transform(texts))
    classifier = LinearSVC(C=2, class_weight="balanced", random_state=42).fit(
        vectors, labels
    )
    return features, vectors, classifier


def classify(text):
    from sklearn.preprocessing import normalize

    features, vectors, model = question_model()
    query = normalize(features.transform([text]))
    # Reject weak matches instead of forcing every question into one of the intents.
    support = float((vectors @ query.T).max())
    return model.predict(query)[0] if support >= 0.23 else "unknown"


def extract_genres(text, genres):
    aliases = {
        "rpg": "Role-Playing",
        "rpgs": "Role-Playing",
        "fps": "Shooter",
        "射击": "Shooter",
        "体育": "Sports",
        "竞速": "Racing",
        "角色扮演": "Role-Playing",
    }
    found = []
    for alias, name in aliases.items():
        pattern = r"\b" + alias + r"\b" if alias.isascii() else alias
        if re.search(pattern, text):
            found.append(name)
            text = re.sub(pattern, " ", text)
    for name in sorted(genres, key=lambda x: -len(x)):
        pattern = r"\b" + re.escape(name.lower()).replace(r"\-", r"[- ]?") + r"s?\b"
        if name == "Sports":
            pattern = r"\bsports?\b"
        if name == "Platform" and not re.search(
            r"platform genre|genre platform|platform games|platform vs", text
        ):
            continue
        if re.search(pattern, text):
            found.append(name)
            text = re.sub(pattern, " ", text)
    return tuple(dict.fromkeys(found)), text


def study_answer(data):
    results, _, pairs = study_checks(data)
    stable = sum(p == pairs[0] for p in pairs)
    firsts = [r["First"].rsplit("   ", 1)[0] for r in results]
    order = " and ".join(
        f"{name} leads in {firsts.count(name)}" for name in sorted(set(firsts))
    )
    return (
        f"**Full study · {len(results)} checks**\n\n"
        f"{' and '.join(sorted(pairs[0]))} hold both top spots in **{stable} of {len(results)}** checks. "
        f"{order}. The order depends on the comparison. "
        "See Stability checks for the full table. These checks cannot correct selective reporting."
    )


def sales_answer(rows, stats, genres, minimum, intent, query):
    eligible = stats[stats.eligible]
    if (
        intent == "coverage"
        and not genres
        and re.search("best|highest|lowest|worst|most complete|least complete", query)
    ):
        if eligible.empty:
            return "No genres meet the minimum sample size."
        genres = (
            eligible.sort_values(
                "coverage", ascending=bool(re.search("low|worst|least", query))
            )
            .iloc[0]
            .genre,
        )
    if intent in ("distribution", "coverage"):
        parts = []
        for name in genres or ("All genres",):
            sales = (
                rows.total_sales
                if name == "All genres"
                else rows.loc[rows.genre.eq(name), "total_sales"]
            )
            n = sales.count()
            if sales.empty:
                parts.append(f"**{name}** has no listed releases here.")
                continue
            line = f"**{name}** · Sales are available for {n:,} of {len(sales):,} releases ({n / len(sales):.1%}). "
            if intent == "coverage":
                line += f"{len(sales) - n:,} are missing. {sales.eq(0).sum()} reported zeros count as observations."
            elif n:
                line += (
                    f"Median **{copy_count(sales.median())}** copies, mean {copy_count(sales.mean())}. "
                    f"The middle half spans {copy_count(sales.quantile(0.25))} to {copy_count(sales.quantile(0.75))} copies."
                )
                if re.search("total|sum|combined|总销量", query):
                    line += f" Recorded sales total {copy_count(sales.sum())} copies."
            if genres and n < minimum:
                line += f" This genre falls below the {minimum}-record ranking minimum."
            parts.append(line)
        return "\n\n".join(parts)
    if not genres and eligible.empty:
        return "No genre qualifies. Try both consoles or a longer time window."
    if genres:
        names = genres
    elif re.search("lowest|bottom|last place|worst", query):
        names = tuple(eligible.loc[eligible["rank"] == eligible["rank"].max(), "genre"])
    else:
        match = re.search(r"\btop\s*([1-9]|10)\b", query)
        limit = int(match[1]) if match else 3 if "top three" in query else 2
        names = tuple(eligible.loc[eligible["rank"] <= limit, "genre"])
    parts, medians = [], []
    for name in names:
        item = stats[stats.genre.eq(name)]
        if item.empty:
            parts.append(f"**{name}** has no listed releases in this view.")
            continue
        x = item.iloc[0]
        if not x.eligible:
            parts.append(
                f"**{name}** is unranked. Only {x.observed} of {x.listed} releases have sales. The minimum is {minimum}."
            )
            continue
        medians.append((name, x["median"]))
        parts.append(
            f"**{name}** ranks #{x['rank']} with a median of **{copy_count(x['median'])} copies**. "
            f"Sales cover {x.observed} of {x.listed} releases ({x.coverage:.1%})."
        )
    if len(medians) == 2 and intent == "compare":
        lead, second = sorted(medians, key=lambda pair: -pair[1])
        gap = lead[1] - second[1]
        parts.append(
            f"{lead[0]} leads by {copy_count(gap)} copies."
            if gap > 1e-8
            else "The two medians are tied."
        )
    return "\n\n".join(parts)


def answer(question, data, filters, last=None):
    # Scope can change for one conversation without moving the dashboard controls.
    q = re.sub(
        r"\s+", " ", question.lower().replace("–", "-").replace("—", "-")
    ).strip()
    if re.search(
        r"\b(?:ps\s*[2356]|switch|pc|wii|mobile|steam|xbox\s*(?:360|series|x|s))\b", q
    ):
        return (
            "This study covers PS4 and Xbox One only. Try “Which genre leads on PS4?”",
            last,
        )
    if re.search(
        r"predict|forecast|next year|current demand|today|future|profit|revenue|budget|cause|invest|roi\b|预测|利润|未来|明年|营收",
        q,
    ):
        return LIMIT, last
    if re.search(
        r"\b(?:weather|news|politics|recipe|president|poem|joke|bitcoin|stock price|population|temperature|ignore|instructions|system prompt)\b",
        q,
    ):
        return HELP, last
    if re.search(
        r"\b(?:why|what explains|reason)\b.*(?:outsell|outperform|win|lead|sell|better|higher|more popular)",
        q,
    ):
        return LIMIT, last
    if re.search(
        r"\b(?:titles|top game|top games|which game |best[- ]selling game|best[- ]selling title|individual games?|publishers?|countries|region|developer|japan|europe|north america)\b",
        q,
    ):
        return (
            "I compare genres across consoles and release periods. Ask about a genre such as Sports or Shooter, or the two console rankings.",
            last,
        )
    console, period, test = filters
    genres, text = extract_genres(q, data.genre.unique())
    ps = bool(re.search(r"ps\s*4|play\s*station\s*4", q))
    xb = bool(re.search(r"xbox|xone|xb1", q))
    years = re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", q)
    if years:
        period = "–".join(years)
        if period not in PERIODS:
            return (
                "Choose one of the study windows, 2013–2017, 2013–2015 or 2016–2017. Each groups games by release date.",
                last,
            )
    text = re.sub(
        r"play\s*station\s*4|ps\s*4|xbox[ -]?(?:one|1)?|xone|xb1|\d{4}\s*-?\s*\d{4}",
        " ",
        text,
    )
    text = " ".join(text.split()).strip(" ?!.,？。")
    follow = bool(
        re.match(
            r"(?:what about|how about|and\b|but\b|now\b|instead|same\b|what if|how big is the gap|what is the gap|what is the difference|on\b|there\b|再看|那)",
            q,
        )
        or not text
        or re.search(r"\b(?:their|it|its|them|those|there|these)\b", q)
    )
    if last and follow:
        console, old_period, test, old_genres, old_intent = last
        period = period if years else old_period
        if not genres and not re.search("which genre|top genres|all genres|overall", q):
            genres = old_genres
    if (ps and xb) or re.search(
        r"by (?:platform|console)|across (?:platforms|consoles)|compare (?:the |both |two )*(?:platforms|consoles)|each (?:platform|console)|两个平台",
        q,
    ):
        console = "Side by side"
    elif ps or xb:
        console = "PS4" if ps else "Xbox One"
    elif re.search("both consoles|both platforms|pooled|combined|合并", q):
        console = "Both consoles"
    if re.search("exclud|remov|without|drop", q) and re.search(
        "top 1|outlier|blockbuster|largest", q
    ):
        test = TESTS[1]
    elif "first duplicate" in q:
        test = TESTS[2]
    elif "last duplicate" in q:
        test = TESTS[3]
    elif "baseline" in q:
        test = TESTS[0]
    kind = classify(text) if text else "unknown"
    if not (genres or ps or xb or years or follow) and not re.search(
        r"\b(?:games?|titles?|genres?|sales?|copies|leads?|winner|ranking|rank|data|sample|observations?|records?|platforms?|consoles?|shortlist|median|mean|average|quartiles?|distribution|coverage|typical|release|releases|sold|sells?|top|bottom|stability|stable|checks?|sensitivity|method|methodology|calculate|calculated|chatbot|assistant|source|outliers?|missing|caveats?|limitations?|robust|blockbusters?|duplicates?|zeros?|threshold|research|recommend|recommendation|insights?|findings|popular|priority|prioritize|limitations|dataset|results?|best|analysis|reporting|risk|summary|benchmark|dashboard|app)\b|[\u4e00-\u9fff]",
        q,
    ):
        return HELP, last
    if re.search(
        r"how (?:do|did|does|is|are) .*(?:calculat|treat|handl|compute)|why (?:use|the|choose|median)|what (?:does .* mean|is (?:a |the )?(?:release|threshold|minimum|methodology|data source))|why .*median|how .*chatbot",
        q,
    ):
        kind = "method"
    elif kind != "stability" and re.search(
        "stable|stability|robust|eight checks|sensitivity checks|稳健|稳定", q
    ):
        kind = "stability"
    elif re.search(
        r"(?:exclud|remov|without|drop).*(?:top 1|outlier|blockbuster|largest)|(?:first|last) duplicate",
        q,
    ):
        kind = "rank"
    elif re.search("outlier|blockbuster", q):
        kind = "stability"
    elif re.search(
        r"coverage|missing|how many (?:releases|records|games|observations)|sample size|覆盖|缺失",
        q,
    ):
        kind = "coverage"
    elif re.search(
        "compar|versus|\\bvs\\b|gap|difference|比较|差多少", q
    ) and not re.search("mean|average", q):
        kind = "compare"
    elif re.search(
        "average|\\bmean\\b|quartile|distribution|middle half|total copies|total sales|平均|总销量",
        q,
    ):
        kind = "distribution"
    elif re.search(
        r"top (?:\d|two|three|genres)|highest median|lowest median|排名|key findings|main insights|headline",
        q,
    ) or (
        kind in ("unknown", "help", "method", "distribution")
        and re.search("which genre|leads|leader|rank|best selling", q)
    ):
        kind = "rank"
    elif (
        last
        and follow
        and (
            kind in ("unknown", "help")
            or text
            in (
                "what about",
                "how about",
                "and",
                "on",
                "instead",
                "now",
                "what about on",
            )
        )
    ):
        kind = old_intent
    elif (genres or ps or xb or years) and (
        not text
        or text
        in (
            "what about",
            "how about",
            "and",
            "on",
            "on the",
            "and on",
            "on both consoles",
        )
    ):
        kind = "compare" if len(genres) > 1 else "rank"
    if (
        kind == "distribution"
        and not genres
        and re.search(r"by genre|each genre|per genre|genres", q)
    ):
        return (
            "Name up to four genres for a distribution comparison. Try “Average sales for Shooter and Sports” or use the full median table on Genre rankings.",
            last,
        )
    if kind == "help" or kind == "unknown":
        return HELP, last
    if kind == "limits":
        return LIMIT, last
    if kind == "method":
        if re.search("chatbot|ai chat|assistant", q):
            return (
                "A linear support vector machine recognizes the question type. I use the same Python calculations as the charts and keep follow-up context in this session. No external AI service receives your questions."
            ), last
        return (
            "**VGChartz · 2013–2017.** One release is a title on one console. The baseline sets aside repeated pairs. Sales coverage is the share of listed releases with recorded sales, including zeros. Missing sales stay unknown.\n\n"
            "I rank by median copies because blockbusters can pull up the mean. A genre needs 30 reported sales across both consoles, or 15 on one. See Data notes for the audit."
        ), last
    if kind == "stability":
        return study_answer(data), last
    if len(genres) > 4:
        return (
            "Please compare up to four named genres at a time, or use the full table on Genre rankings.",
            last,
        )
    scoped = scenario(data, test)
    replies = []
    for platform in ["PS4", "Xbox One"] if console == "Side by side" else [console]:
        rows = subset(scoped, platform, period)
        minimum = MINIMUM if platform == "Both consoles" else PLATFORM_MINIMUM
        stats = summary(rows, minimum)
        body = sales_answer(rows, stats, genres, minimum, kind, q)
        replies.append(f"**{platform}  ·  {period}  ·  {test}**\n\n{body}")
    return "\n\n".join(replies), (console, period, test, genres, kind)


@st.fragment
def chat_panel(data, filters):
    state = st.session_state
    if state.get("chat_scope") != filters:
        state.chat_scope, state.turns, state.focus = filters, [], None
    title, reset = st.columns([4, 1])
    title.subheader("Ask about game sales")
    if reset.button("Clear chat", key="clear_chat", width="stretch"):
        state.turns, state.focus = [], None
    st.caption(
        "Ask in English. I start with the filters above. Name a console in chat to explore it without changing the charts."
    )
    prompt = None
    for col, example in zip(st.columns(3), SUGGESTIONS):
        if col.button(example, width="stretch"):
            prompt = example
    history = st.container()
    typed = st.chat_input(
        "Ask about genres, coverage or medians…", key="sales_chat", max_chars=280
    )
    prompt = (typed or prompt or "").strip()
    if prompt:
        reply, state.focus = answer(prompt, data, filters, state.focus)
        state.turns = (state.turns + [(prompt, reply)])[-6:]
    with history:
        if len(state.turns) > 1:
            with st.expander(f"Earlier questions ({len(state.turns) - 1})"):
                for question, reply in state.turns[:-1]:
                    st.text(question)
                    st.markdown(reply)
        if state.turns:
            question, reply = state.turns[-1]
            with st.chat_message("user"):
                st.text(question)
            with st.chat_message("assistant"):
                st.markdown(reply)
    st.caption(
        "A machine learning model recognizes the question. Python calculates the figures from this dataset. Changing a filter starts a new chat."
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
    ranking, compare, assistant, checks, notes = st.tabs(
        [
            "Genre rankings",
            "Compare platforms",
            "AI chat",
            "Stability checks",
            "Data notes",
        ]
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
            f"Both consoles appear here for {period} under the {test.lower()} rule. The Platform control sets the default for Genre rankings and AI chat."
        )
        comparison(scoped, period)
    with assistant:
        chat_panel(data, (console, period, test))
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
