# Gold and silver buying assistant

Shows ordinary buyers in India what gold and silver cost and why.

**Built so far (step 1):** twice a day, it fetches 24K gold, 22K gold and silver
prices in rupees per gram and saves them in a Postgres database.

**Step 2:** it compares today's price with the last 7, 30 and 90 days, and works
out a final bill with making charges and GST.

**Step 3:** an AI agent answers questions in plain words. It chooses which tool to
use, and Python fetches the facts and does the maths.

**Step 4:** twice a day, it finds real news that can move gold and silver prices, such
as US interest rates, the rupee and import duty. It explains each item in simple words
with the publisher, date and link.

**Step 5:** a website that works on phones shows the rate, trend, bill and news, and has
a chat.

> The saved prices are the world market price converted to rupees, without
> India's import duty, GST or a jeweller's charges. The bill calculator adds 15%
> import duty to **estimate** the Indian rate. A shop's rate may differ.

[Metal prices by MetalCharts](https://metalcharts.org) ·
[Powered by NewsData.io API](https://newsdata.io)

## Set it up on your computer

You need Python 3.11 or newer, Git, a free [MetalCharts](https://metalcharts.org/metals-api)
API key and a free [Neon](https://neon.com) project.

In PowerShell, inside this folder:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env
notepad .env
```

In Notepad, paste your key after `METALCHARTS_API_KEY=` and your Neon connection
string after `DATABASE_URL=`, then save. `GEMINI_API_KEY=` is for the chat below: get a
free key from [Google AI Studio](https://aistudio.google.com/apikey). `NEWSDATA_API_KEY=` is
for the news: get a free key from [NewsData.io](https://newsdata.io/register). Git ignores `.env`, so it stays on your
computer. Then run:

```powershell
.venv\Scripts\python save_prices.py --backfill
```

This saves today's prices and the last 30 days. Use `--backfill` only once.

To see the result, open the SQL Editor in Neon and run:

```sql
SELECT * FROM prices ORDER BY price_time DESC LIMIT 20;
```

## Check a price

```powershell
.venv\Scripts\python check_price.py gold_22k --grams 10 --making 12
```

`--making` is the making charge in percent. Add `--rate 11500` to use your
jeweller's own rate per gram (before GST) instead of the estimate. The metal can
be `gold_24k`, `gold_22k` or `silver`.

How the bill is worked out:

1. Metal = grams x rate per gram
2. Making charges = a percentage of the metal price
3. GST = 3% of metal + making charges
   ([GST Council FAQ](https://gstcouncil.gov.in/sites/default/files/2024-02/sectoral-fq-gems-jewellery.pdf), question 7)
4. Total = all three added together

The import duty and GST rates are at the top of `calculators.py`. Change them
there if the government changes them.

## Chat with the assistant

```powershell
.venv\Scripts\python chat.py
```

To ask nine test questions and check that the AI picks the right tools, run the line
below. It takes a few minutes, and lines that start with `[tool]` show which tool it chose.

```powershell
.venv\Scripts\python chat.py --check-tools
```

Before you see an answer, Python checks every rupee amount and percentage in it. If
an amount came from neither a tool nor you, the AI has to correct it. If it can't,
you see an apology instead.

On the free Gemini plan, Google may use what you type to improve its products, so
don't type personal details.

## Open the website

On your computer:

```powershell
.venv\Scripts\python -m streamlit run app.py
```

To put it online for free with [Streamlit Community Cloud](https://share.streamlit.io):

1. Sign in with GitHub, click **Create app** and choose to deploy from GitHub.
2. Pick this repository, branch `main` and file `app.py`.
3. Open **Advanced settings**, choose Python 3.13 and paste this into **Secrets**, with
   your own values inside the quotes:

   ```toml
   DATABASE_URL = "..."
   GEMINI_API_KEY = "..."
   ```

4. Click **Save**, then **Deploy**.

The website updates itself whenever `main` changes. It goes to sleep after 12 hours
without visitors, and the next visitor can wake it with one click.

## Get the news

```powershell
.venv\Scripts\python save_news.py
```

This finds articles with NewsData.io, and Gemini picks the ones that can move prices and
writes a short explanation. The free plan's news is at least 12 hours old.

Articles come from the internet, so their text is never trusted. The publisher, date and
link always come from the news service, not from the AI. Python drops an explanation if
it has a number that is not in the article, and drops articles whose page is gone.

## Save prices and news automatically

On GitHub, open **Settings > Secrets and variables > Actions** and add four
repository secrets: `METALCHARTS_API_KEY`, `DATABASE_URL`, `GEMINI_API_KEY` and
`NEWSDATA_API_KEY`. Then open **Actions > Save prices and news > Run workflow** to test it. After that it runs at about
10:37 AM and 6:07 PM India time. GitHub can start it late, and pauses it after
60 days with no activity in the repository.

This uses about 62 of the 200 free MetalCharts credits a month, and 12 of the 200 free
NewsData.io credits a day.

## Files

| File | What it does |
| --- | --- |
| `save_prices.py` | Fetches the latest prices and saves them |
| `check_price.py` | Shows the trend and an example bill |
| `app.py` | The website |
| `style.css` | The website's rate panel, range bar and bill styles |
| `.streamlit/config.toml` | The website's colours and fonts |
| `chat.py` | Lets you chat with the assistant in the terminal |
| `agent.py` | Talks to Gemini, runs the tools it asks for and checks its answers |
| `gemini.py` | Sends requests to Gemini |
| `tools.py` | The five tools the AI can use |
| `save_news.py` | Finds, explains and saves the news |
| `newsdata.py` | Searches for articles |
| `news_writer.py` | Asks Gemini to pick and explain articles, and checks the result |
| `calculators.py` | Does the maths for trends and bills |
| `settings.py` | Reads your keys from `.env` |
| `formatting.py` | Writes amounts the Indian way, like ₹1,30,961.75 |
| `metalcharts.py` | Fetches prices and refuses bad ones |
| `database.py` | Saves prices and news and reads them back |
| `schema.sql` | Describes the database tables |
| `.github/workflows/save-prices.yml` | Saves prices and news twice a day |
| `.github/workflows/tests.yml` | Runs the tests whenever the code changes |

## Run the tests

```powershell
.venv\Scripts\python -m pytest
```

The database tests are skipped unless `TEST_DATABASE_URL` points to an empty
practice database with "test" in its name.
