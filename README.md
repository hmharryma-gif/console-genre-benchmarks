# Console genre benchmarks

Which console game genres merit further market research? This descriptive Streamlit app lets a publisher compare PS4 and Xbox One releases from 2013 to 2017. It has no API key, model download or live data dependency.

## Run the app

Keep `app.py`, `requirements.txt` and `console_sales.csv` together. With Python 3.12, run these commands in that directory.

```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

For Streamlit Community Cloud, select this repository and the branch containing the three files, choose `app.py` as the entry point and use Python 3.12. See the [deployment instructions](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy).

## Explore the decision

1. Open Genre rankings with both consoles and the full release window. The baseline should show 1,743 releases, 1,021 with recorded sales and 58.6% coverage.
2. Compare PS4 with Xbox One. Sports leads on PS4, while Shooter leads on Xbox One.
3. Return to Both consoles. Select Exclude top 1% to check whether a few unusually high sales totals explain the top two.
4. Open Stability checks to compare all eight study scenarios and download the results. This tab uses fixed study definitions so its results stay comparable across filter changes. Data notes explains the rules.

## Data and interpretation

The 1,759-row input is a scoped extract of the VGChartz data from [ASANICZKA, Video Game Sales 2024](https://www.kaggle.com/datasets/asaniczka/video-game-sales-2024). The original snapshot has 64,016 rows and 14 fields. The app keeps title, console, genre, release date, reported cumulative sales in millions of copies, and the original CSV row number. XOne means Xbox One. The app displays copies. The original sale figures have limited precision, so a displayed count is a converted benchmark.

The baseline sets aside all 16 rows across eight repeated title and console pairs. It keeps the 17 recorded zeros, treats 722 missing sales as unknown, and uses observed sales to calculate the median and the 25th and 75th percentiles. Coverage equals reported records divided by listed records in the current comparison. Pooled rankings require 30 observed values per genre. An individual console requires 15. These practical rules do not establish statistical significance.

The tail check drops records above the pooled baseline 99th percentile before filtering. First and last duplicate checks compare arbitrary file-order policies separately. Older releases may have had more time to accumulate sales. Differences can reflect reporting, franchises, or exposure. These comparisons support a research shortlist. They cannot establish current demand, cause and effect, or profitability.
