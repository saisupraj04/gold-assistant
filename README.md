# Gold and silver buying assistant

Shows ordinary buyers in India what gold and silver cost and why.

**Built so far (step 1):** twice a day, it fetches 24K gold, 22K gold and silver
prices in rupees per gram and saves them in a Postgres database.

> These are **estimates** from the world market price converted to rupees. They
> do not include India's import duty, GST or a jeweller's charges, so a shop's
> rate will be higher.

[Metal prices by MetalCharts](https://metalcharts.org)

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
string after `DATABASE_URL=`, then save. Git ignores `.env`, so it stays on your
computer. Then run:

```powershell
.venv\Scripts\python save_prices.py --backfill
```

This saves today's prices and the last 30 days. Use `--backfill` only once.

To see the result, open the SQL Editor in Neon and run:

```sql
SELECT * FROM prices ORDER BY price_time DESC LIMIT 20;
```

## Save prices automatically

On GitHub, open **Settings > Secrets and variables > Actions** and add two
repository secrets, `METALCHARTS_API_KEY` and `DATABASE_URL`. Then open
**Actions > Save prices > Run workflow** to test it. After that it runs at about
10:37 AM and 6:07 PM India time. GitHub can start it late, and pauses it after
60 days with no activity in the repository.

This uses about 62 of the 200 free MetalCharts credits a month.

## Files

| File | What it does |
| --- | --- |
| `save_prices.py` | The program you run |
| `metalcharts.py` | Fetches prices and refuses bad ones |
| `database.py` | Saves prices |
| `schema.sql` | Describes the `prices` table |
| `.github/workflows/save-prices.yml` | Runs the program twice a day |

## Run the tests

```powershell
.venv\Scripts\python -m pytest
```

The database tests are skipped unless `TEST_DATABASE_URL` points to an empty
practice database with "test" in its name.
