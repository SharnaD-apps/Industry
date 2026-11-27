# Science product roles

A job digest for technical product manager, product owner, product manager and technical project manager roles at science companies (biotech, pharma, life sciences, genomics, medtech and similar). It keeps roles that are hybrid or remote and open to UK residents or to people working from anywhere.

GitHub Actions fetches new listings every 12 hours and saves them to `data/jobs.json`. GitHub Pages shows them on a filterable web page.

## Where the listings come from

| Source | What it covers | Needs a key |
| --- | --- | --- |
| JSearch (Google for Jobs) | LinkedIn, Indeed, Glassdoor, company career sites and more | Yes, `RAPIDAPI_KEY` |
| Adzuna | UK job boards, good for hybrid roles | Optional, `ADZUNA_APP_ID` and `ADZUNA_APP_KEY` |
| Remotive, Jobicy, Remote OK, Himalayas | Remote job boards | No |

## Setup

1. **Create the repository.** On GitHub, create a new repository and upload every file in this folder, keeping the folder structure. The `.github` folder is hidden on Mac and Linux, so make sure it's included. Pages on a private repository needs a paid GitHub plan, so make the repository public unless you have one.
2. **Add your API keys as secrets.** Go to Settings > Secrets and variables > Actions > New repository secret. Add `RAPIDAPI_KEY` with your RapidAPI key, and optionally `ADZUNA_APP_ID` and `ADZUNA_APP_KEY`. Secrets are never shown on the page or in the code.
3. **Allow the workflow to save data.** Go to Settings > Actions > General > Workflow permissions and choose "Read and write permissions".
4. **Turn on the page.** Go to Settings > Pages, set Source to "Deploy from a branch", choose `main` and `/ (root)`, and save. Your page will be at `https://<your-username>.github.io/<repository-name>/`.
5. **Run the first update.** Go to the Actions tab, open "Update job listings", and click "Run workflow". After it finishes, the page fills in within a minute or two.

From then on it runs automatically at 06:00 and 18:00 UTC. GitHub sometimes starts scheduled runs a little late.

## Changing what it searches for

Edit `config.json` in the repository:

- `jsearch_searches` holds the Google for Jobs searches. Each search uses one request per run, so 3 searches at 2 runs a day is about 180 requests a month. Keep this within your RapidAPI plan.
- `jsearch_remote_searches` holds searches that return remote jobs only.
- `science_keywords_strong` decides what counts as a science company. One match is enough.
- `science_keywords_weak` holds broader words, and a job needs two of these to count.
- `max_age_days` drops listings older than this many days.

## Troubleshooting

- **The page says it couldn't load data.** Open it through the GitHub Pages address, not by double-clicking `index.html` on your computer.
- **A source shows "key rejected".** Check the secret's name and value, and that you've subscribed to JSearch's plan on RapidAPI.
- **A source shows "allowance used up".** You've hit your plan's monthly limit. Reduce `jsearch_searches`.
- **The workflow fails on the push step.** Recheck step 3.
- **Updates stopped.** GitHub pauses scheduled workflows in repositories with no activity for 60 days. Re-enable it from the Actions tab.
