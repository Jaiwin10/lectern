# Putting Lectern online

For one teacher, `./start.sh` on their own computer is enough. This page is for sharing one Lectern between several.

## Before you start: three things to know

1. **Everyone shares your AI allowance.** A free Gemini key makes roughly 25 to 30 lessons a day in total. Slides, worksheets and quizzes use the same allowance. That suits a few teachers, not a whole school.
2. **Not for teachers in the EU, UK or Switzerland with a free key.** [Google's terms](https://ai.google.dev/gemini-api/terms) allow only its paid service for apps offered to people there. Outside them, tell teachers that Google may use what they enter to improve its products.
3. **You hold other people's work.** Turn on accounts, make backups, and read [Accounts](../README.md#accounts).

## The quick way: free, with no server and no domain

[Render](https://render.com) runs Lectern from GitHub and gives it an https address. [Neon](https://neon.com) keeps the database. `render.yaml` sets everything up, and each change to `main` goes live by itself once GitHub's checks pass.

1. **Database.** On Neon, create a project in the Singapore region. Press **Connect**, turn **Connection pooling** off, and copy the address that starts with `postgresql://`.
2. **Google sign-in.** In the [Google Cloud console](https://console.cloud.google.com/auth/overview), create a project, press **Get started**, and choose **External**. Under **Clients**, create one of type **Web application**. Copy its ID and secret. Under **Audience**, add yourself and each teacher as a test user, up to 100.
3. **Render.** Sign in with the GitHub account that owns the repository. Choose **New**, then **Blueprint**, pick the repository, and fill in the six values it asks for. `ALLOWED_EMAILS` lists who may sign in, separated by commas. `PRIVACY_CONTACT` is an email that everyone can see on the privacy page.
4. **Connect the two.** Copy the address Render gave the service `lectern`. In the Google client, under **Authorised redirect URIs**, add that address followed by `/api/auth/callback`.

To let people sign in without adding each one as a test user, publish the Google login. Under **Branding**, enter your address as the home page and your address followed by `/privacy` as the privacy policy. Read that page first: it is your promise to the people who sign in. Then press **Publish app** under **Audience**.

What to expect from the free plans, in December 2026:

- After 15 minutes without a visitor, Lectern goes to sleep. The next visitor waits about a minute. Open it before class, and open the quiz page once too.
- The processor is small. In a test with the same limits, a PDF took 12 seconds and each photographed answer sheet about 4.
- Both services share 750 running hours a month, which is enough because they sleep.
- Render says its free plan isn't meant for production. It suits a trial.

Without the Google settings, Lectern stays closed on a public address.

## Your own server

### What you need

- A server with Docker. Straight after starting, all six parts together used about 0.6 GB of memory. Leave room for busy times: 2 GB is a sensible minimum.
- A domain name, with `lectern.example.org` and `quiz.lectern.example.org` both pointing at the server. Ports 80 and 443 must be open.

A free option is [Oracle's Always Free](https://docs.oracle.com/iaas/Content/FreeTier/resourceref.htm) Arm server, which had 2 processors and 12 GB of memory in December 2026. Oracle may take back a server that stays idle for a week. We haven't run Lectern there.

### Start it

```bash
cp .env.example .env
```

Fill in `GEMINI_API_KEY`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `ALLOWED_EMAILS` and `PRIVACY_CONTACT`. In the Google console, add `https://lectern.example.org/api/auth/callback` as a redirect address. Then:

```bash
echo "DOMAIN=lectern.example.org" >> .env
```

```bash
docker compose -f docker-compose.yml -f docker-compose.https.yml up --build --detach --wait
```

HTTPS certificates are made and renewed by themselves. Students' phones only ever reach `quiz.`, which can show a quiz and take answers, and nothing else.

### Backups

```bash
./backup.sh
```

This writes one file to `backups/` while Lectern keeps running. Copy it somewhere else, because a backup on the same server is lost with it. To run it every night, add `0 3 * * * cd /path/to/lectern && ./backup.sh` to `crontab -e`. To go back:

```bash
./backup.sh restore backups/lectern-2026-12-30-030000.gz
```

It saves the current state first. If the file is damaged, nothing changes. With the HTTPS setup, tell it which files you use: `export LECTERN_COMPOSE="-f docker-compose.yml -f docker-compose.https.yml"`.

### Updating

```bash
git pull
```

Then run the start command again. Lessons being written carry on by themselves within about three minutes.

## What has been tested

GitHub runs the whole setup on every change, and these were also measured by hand on one 4-processor machine:

| | Result |
|---|---|
| 40 phones answer within one second | Slowest reply 0.03 s |
| 150 phones | Slowest 0.8 to 1 s |
| 400 phones | Slowest 3.2 s. All 400 answers stored |
| A worker is killed during a lesson | The lesson goes on by itself after about 2½ minutes |
| Redis is wiped while a lesson waits | Found and started after about 2 minutes |
| Postgres or Redis restarts | Lectern is back within seconds |
| Backup, change, restore | The backed-up state returns. A damaged file changes nothing |

With `./start.sh` and its simpler database, 150 phones got their slowest reply in 0.04 s and 400 in 1.5 s. The phones were simulated on the same machine, so real Wi-Fi adds its own delay.
