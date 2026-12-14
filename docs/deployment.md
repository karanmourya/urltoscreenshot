# Deploying Pixforge

- [Render (free tier)](#render-free-tier)
- [Keeping a free instance awake](#keeping-a-free-instance-awake)
- [Any other Docker host](#any-other-docker-host)
- [Persisting async jobs with Redis](#persisting-async-jobs-with-redis)
- [Selling it on RapidAPI](#selling-it-on-rapidapi)
- [Rate limits](#rate-limits)
- [Production checklist](#production-checklist)

## Render (free tier)

### One click with the blueprint

1. Push the repo to your GitHub account.
2. In the Render dashboard, go to **New → Blueprint** and pick the repo.
3. Render reads [`render.yaml`](../render.yaml) and creates a Docker web service
   on the free plan. `PIXFORGE_API_KEY` is generated for you. You can find it
   under the service's **Environment** tab.
4. Deploy. Your service gets a URL like `https://pixforge-xxxx.onrender.com`.

### Manual setup

1. **New → Web Service**, then connect the repo.
2. Runtime **Docker**, plan **Free**, health check path `/healthz`.
3. Add `PIXFORGE_API_KEY`, plus any other variables from the
   [configuration table](../README.md#configuration).
4. Deploy.

The Chromium that the
[Playwright base image](https://mcr.microsoft.com/en-us/product/playwright/python/about)
ships with is already inside the container, so the build needs no extra system
packages.

## Keeping a free instance awake

Render's free services go to sleep after about 15 minutes without traffic.
Waking up takes a while because Chromium has to boot again, and in-memory async
jobs are lost.

- **Ping it.** Point UptimeRobot, cron-job.org or a scheduled GitHub Action at
  `GET /healthz` every 10 minutes.
- **Retry on `503`.** Requests that arrive while the browser is still booting
  get `503`. Clients should retry with backoff.
- **Outgrowing the free tier?** Set `plan: starter` in `render.yaml` (2 GB RAM,
  never sleeps) and raise `PIXFORGE_CONCURRENCY` to 3–4.

## Any other Docker host

```bash
docker build -t pixforge .
docker run -d --restart unless-stopped -p 10000:10000 \
  -e PIXFORGE_API_KEY="$(openssl rand -hex 32)" \
  -e PIXFORGE_CONCURRENCY=2 \
  --shm-size=1g \
  pixforge
```

`--shm-size` gives Chromium room for its shared memory. Use the container's
`/healthz` as the health check.

## Persisting async jobs with Redis

By default async jobs live in memory, so a restart or a free-tier sleep loses
them. Point Pixforge at Redis and they survive:

```bash
PIXFORGE_REDIS_URL=redis://default:<password>@<host>:6379/0
```

Any Redis 6+ works: Upstash and Redis Cloud have free tiers, or use Render Key
Value. Use `rediss://` for TLS. Jobs keep their 24-hour expiry, and Redis
deletes them on its own.

You can also run several Pixforge instances behind a load balancer: any
instance can answer a poll. The capture itself still runs on the instance that
accepted the job, so a job that was mid-capture during a crash stays
`processing` until it expires.

`/healthz` shows which store is active (`"job_store": "redis"` or `"memory"`).
If Redis can't be reached at boot, Pixforge logs an error and falls back to
memory instead of failing to start.

## Selling it on RapidAPI

RapidAPI sits in front of your instance. It handles signups, plans and billing,
and passes each call on to you.

1. Deploy somewhere public first and note the base URL.
2. On RapidAPI, go to **Add API → Create an API** and set that URL as the base URL.
3. Add each endpoint from the [API reference](../README.md#api-reference).
   [`tutorials.md`](../tutorials.md) has the listing text, ready to paste.
4. Copy the **proxy secret** from the RapidAPI dashboard and set it as
   `PIXFORGE_RAPIDAPI_PROXY_SECRET`. Pixforge then rejects any request that
   doesn't carry the matching `X-RapidAPI-Proxy-Secret` header, so nobody can
   skip RapidAPI by calling your origin URL directly. Your own
   `Authorization: Bearer <PIXFORGE_API_KEY>` still works.
5. Create the plans, test them from the RapidAPI console, and publish.

What your customers send:

```bash
curl "https://<your-host>.p.rapidapi.com/v1/screenshots/image?url=https://example.com" \
  -H "X-RapidAPI-Key: <their-key>" \
  -H "X-RapidAPI-Host: <your-host>.p.rapidapi.com"
```

## Rate limits

`PIXFORGE_RATE_LIMIT` is a per-key limit over a rolling 60-second window. Every
response carries `X-RateLimit-Limit`, `X-RateLimit-Remaining` and
`X-RateLimit-Reset`. Going over returns `429` with a `Retry-After` header.

Behind RapidAPI, set it to your highest plan's limit. RapidAPI enforces the
lower tiers, and this variable is the hard ceiling for everyone.

## Production checklist

- [ ] `PIXFORGE_API_KEY` is long, random, and not committed anywhere
- [ ] `PIXFORGE_DEBUG` is **off**. It returns internal exception messages to clients.
- [ ] `PIXFORGE_RAPIDAPI_PROXY_SECRET` is set if you sell through RapidAPI
- [ ] `PIXFORGE_CONCURRENCY` matches your RAM
- [ ] Something is pinging `/healthz`
- [ ] `PIXFORGE_REDIS_URL` is set if async jobs must survive restarts
- [ ] Your webhook receivers check `X-Pixforge-Signature`
