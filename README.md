# Console genre benchmarks

Which console game genres merit further market research? This descriptive Streamlit app lets a publisher compare PS4 and Xbox One releases from 2013 to 2017. It has no API key, model download or live data dependency.

[Open the public dashboard](https://console-genre-benchmarks.streamlit.app/)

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
3. In AI chat, ask “Which genre leads on PS4?” and follow up with “What about Xbox One?” Expect Sports at 620,000 and Shooter at 675,000 median copies respectively. Cross-check with Compare platforms.
4. Return to Both consoles. Select Exclude top 1% to check whether a few unusually high sales totals explain the top two.
5. Open Stability checks to compare all eight study scenarios and download the results. This tab uses fixed study definitions so its results stay comparable across filter changes. Data notes explains the rules.

## AI chat

The chat assistant runs on the Streamlit server. It learns eight question types from labeled examples in `app.py` using word and character TF-IDF features and a linear support vector machine. It supports English questions about genre rankings, comparisons, data coverage, distributions, stability and methods. It also recognizes requests for help and questions about what the study cannot establish. The classifier interprets text. The sales analysis remains descriptive.

The assistant extracts console, genre, period and scenario names and uses the dashboard calculations to answer. It labels each result with its scope. An explicit console in a question overrides the default for that reply and its follow-ups without changing the charts. The fixed stability comparison always evaluates the eight study scenarios. Changing a filter resets the conversation. Clear chat removes the current session's history. The app keeps at most six exchanges in Streamlit session state. It does not write questions to disk or send them to an external AI provider.

This is a focused statistical chatbot with prewritten response formats. It does not use a generative language model. Ambiguous wording can be misclassified. Check the scope and compare each answer with the tables. Use the supported windows 2013–2017, 2013–2015 or 2016–2017. The app cannot answer about new platforms, predict sales or estimate profits.

## Data and interpretation

The 1,759-row input is a scoped extract of the VGChartz data from [ASANICZKA, Video Game Sales 2024](https://www.kaggle.com/datasets/asaniczka/video-game-sales-2024). The original snapshot has 64,016 rows and 14 fields. The app keeps title, console, genre, release date, reported cumulative sales in millions of copies, and the original CSV row number. XOne means Xbox One. The app displays copies. The original sale figures have limited precision, so a displayed count is a converted benchmark.

The baseline sets aside all 16 rows across eight repeated title and console pairs. It keeps the 17 recorded zeros, treats 722 missing sales as unknown, and uses observed sales to calculate the median and the 25th and 75th percentiles. Coverage equals reported records divided by listed records in the current comparison. Pooled rankings require 30 observed values per genre. An individual console requires 15. These practical rules do not establish statistical significance.

The tail check drops records above the pooled baseline 99th percentile before filtering. First and last duplicate checks compare arbitrary file-order policies separately. Older releases may have had more time to accumulate sales. Differences can reflect reporting, franchises, or exposure. These comparisons support a research shortlist. They cannot establish current demand, cause and effect, or profitability.
