# Site patches for tickmarklabs.io

Avinash applies these patches, rebuilds the site and deploys it. The build of this repository cannot do any of that: it never writes to the site files, never rebuilds, never deploys and never changes a Cloudflare setting.

## What the two patches do

1. `index.html.patch` adds the Cloudflare Web Analytics beacon to the page `head` of `web/index.html`:

   ```html
   <script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon='{"token": "CF_BEACON_TOKEN_PLACEHOLDER"}'></script>
   ```

   Replace `CF_BEACON_TOKEN_PLACEHOLDER` with the site token from the Cloudflare dashboard (Web Analytics, Manage site). The site token is public by design, because it appears in the page source. It is still left out of this repository. Cloudflare's own instructions put the snippet before the closing `body` tag. In the `head` with `defer` it runs at the same moment, after the document is parsed.

2. `Caddyfile.patch` adds the two Cloudflare hosts to the Content-Security-Policy header in `deploy/Caddyfile`:

   - `script-src 'self' https://static.cloudflareinsights.com` (where the beacon script loads from)
   - `connect-src 'self' https://cloudflareinsights.com` (where a manually embedded beacon reports to)

   Both hosts come from the Cloudflare Web Analytics FAQ. Without them the policy blocks the beacon and no visit is recorded.

## Status of the patch files

The diffs are generated against the two files as they are on disk, so they apply without fuzz. The build session could not read those files (the workspace permission settings deny reads under the drive that holds them), so `Caddyfile.patch`, `index.html.patch` and `sources.json` are not in this folder yet. The generator is tested on stand-in files in `tests/fixtures/standins/`, including Windows line endings and a missing final newline.

## Steps for Avinash

From this repository, with its virtual environment:

```
.venv\Scripts\python -m tickmark_analytics patches
set TICKMARK_CRUSHER_CHECK=1
.venv\Scripts\python -m pytest -q tests/test_patches.py
```

The first command reads the two site files (read-only) and writes `patches/Caddyfile.patch`, `patches/index.html.patch` and `patches/sources.json` (the sha256 of each file the diffs were made against). It stops with a message, and writes nothing, if a file does not have the expected shape: exactly one `</head>` on its own line, and a policy line with `script-src 'self'` and `connect-src 'self'`. The test run then dry-runs both patches on temporary copies of the site files.

Then, from the `public_dashboard` folder of the site repository:

```
patch -p1 --binary --dry-run -i <this repo>\patches\Caddyfile.patch
patch -p1 --binary --dry-run -i <this repo>\patches\index.html.patch
patch -p1 --binary -i <this repo>\patches\Caddyfile.patch
patch -p1 --binary -i <this repo>\patches\index.html.patch
```

Fill the site token, rebuild the front end, reload Caddy and deploy as usual. After 14 days of beacon data, run `python -m tickmark_analytics traffic` to measure the baseline and the visits per day.

## The front-end change the live test needs

The build of this repository cannot write this change, because it lives in the React front end, which is out of scope. Cloudflare Web Analytics has no custom events. It only counts visits and page views per path. So the arm and the conversion must be visible as paths:

- Arm A keeps the landing view at `/` and the trades view at `/trades`.
- Arm B serves the changed landing view at `/b/` and its trades view at `/b/trades`, with the same trades content.
- On the first page view of a visit, the page creates a random id in `sessionStorage` (no cookie), hashes it with SHA-256 and the experiment salt, and reads the first 8 hexadecimal digits modulo 2 as the arm (0 is A, 1 is B). Arm B visitors who land on `/` are sent to `/b/` with a client-side route change, which the beacon records as a page view in a single-page app.
- Links inside arm B keep the `/b/` prefix, so the trades view of each arm is counted separately.
- Nothing changes in the publisher, the API or the public documents.

The full design, the stopping rules and the shipping rule are in `experiments/preregistration.md` and its amendment.
