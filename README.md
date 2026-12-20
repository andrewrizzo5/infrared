# INFRARED

A free public website that charts the most Googled sneaker SKUs, models, collaborators and brands, worldwide, by country, by state or province, and by US metro area. Type any city to get the closest area. It uses no API key, no paid service and no credit card.

## See it on your Mac

```bash
python3 -m http.server 8790 --directory site
```

Open http://localhost:8790.

## Update the data

```bash
./update.sh
```

This fetches only what is due, saves after every step, and continues where it left off if stopped. Google limits how fast one connection can ask, so a full refresh is slow on purpose. If it reports that Google is limiting requests, leave it for a few hours.

To update every night, run `./auto-update.sh on` (and `./auto-update.sh off` to stop). It collects from 8 PM and publishes everything together just before 8 AM. Leave the Mac plugged in with the lid open overnight.

## Put it online for free

1. Create a free GitHub account, then a new **public** repository with nothing in it.
2. In the repository, open **Settings → Pages** and set **Source** to **GitHub Actions**.
3. Push this folder to the repository's `main` branch. The site goes live at `https://<username>.github.io/<repository>/`.

After that, every `./update.sh` publishes the new data.

`Collect in the cloud (experimental)` on the repository's **Actions** tab tries to collect from GitHub's servers, so your Mac isn't needed. Google often refuses cloud servers, so run it once by hand before relying on it.

## Change what is tracked

Edit `collector/catalog.txt`: one line per item, with notes at the top of the file. Add new releases here; the site's "Heating up" list is a good place to spot them.

## How it works

- `collector/trends.py` asks Google Trends to compare five search terms at a time, inside its Footwear category.
- `collector/collect.py` first takes a quick look at every exact model, then compares only the most searched ones carefully.
- `collector/rank.py` links those overlapping groups of five into one ranking.
- `collector/pool.py` pools the many wordings of one shoe into one entry.
- `collector/build.py` writes the files in `site/data/` that the website reads.
- `data/history/` keeps one small chart snapshot per day.

Run the tests with `python3 -m unittest tests/test_rank.py`.

## Limits

- The index is relative (top item = 100). Google does not offer free exact search counts.
- The free data comes from the same public addresses the Google Trends website uses. They are undocumented, so Google can change or block them without notice, and has not approved this use. Google's official Trends API is invite-only; apply at https://developers.google.com/search/apis/trends. If you are accepted, only `trends.py` needs replacing.
- The 24-hour chart is worldwide only. Google returns blank data for single cities. States, provinces and US metro areas are 30-day only, for the countries in `DEEP` in `collector/collect.py`.
- Asking Google too quickly earns a block that can last hours. The collector waits 20 seconds between requests and stops at the first refusal. Please keep it that way.
- Every SKU code was checked against sneaker press or retailer pages, and every collaborator has a linked source. New entries should meet the same bar.
- Errors add up lower in each chart, so treat close ranks near the bottom as ties.
