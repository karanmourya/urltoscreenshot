# Deploying urltoscreenshot

- [Render (free tier)](#render-free-tier)
- [Managing API keys](#managing-api-keys)
- [Keeping a free instance awake](#keeping-a-free-instance-awake)
- [Any other Docker host](#any-other-docker-host)
- [Persisting async jobs with Redis](#persisting-async-jobs-with-redis)
- [Rate limits](#rate-limits)
- [Upgrading from Pixforge](#upgrading-from-pixforge)
- [Production checklist](#production-checklist)

## Render (free tier)

### One click

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/karanmourya/urltoscreenshot)

Or push the repo to your account, open the Render dashboard, go to
**New → Blueprint** and pick it. Render reads [`render.yaml`](../render.yaml)
and creates a Docker web service on the free plan.

Once it's live:

1. Open the service's **Environment** tab and copy `API_KEYS`. Render
   generated a random key for you.
2. Check it works:

   ```bash
   curl https://<your-service>.onrender.com/healthz
   # {"status":"ok","browser":true,"job_store":"memory"}

   curl -H "X-API-Key: <your key>" \
     "https://<your-service>.onrender.com/v1/screenshots/image?url=https://example.com" -o shot.jpg
   ```

3. Or open `https://<your-service>.onrender.com/docs`, click **Authorize**, and
   paste the key.

### Manual setup

1. **New → Web Service**, then connect the repo.
2. Runtime **Docker**, plan **Free**, health check path `/healthz`.
3. Add `API_KEYS` (see below), plus any other variables from the
   [configuration table](../README.md#configuration).
4. Deploy.

The Chromium that the
[Playwright base image](https://mcr.microsoft.com/en-us/product/playwright/python/about)
ships with is already inside the container, so the build needs no extra system
packages.

## Managing API keys

`API_KEYS` is a comma-separated list. Every key in it works, and each one has
its own rate limit.

```bash
# Generate a key
python -c "import secrets; print(secrets.token_urlsafe(32))"
# or
openssl rand -hex 32
```

- **Give each client its own key**, e.g. `API_KEYS=blog-xxxx,discord-bot-yyyy`.
  If one leaks, you revoke only that one.
- **Rotate** without downtime: add the new key next to the old one, move your
  clients over, then remove the old key.
- **Revoke**: delete the key from the list and save. Render redeploys with the
  new value.

Keys are compared in constant time and never written to logs. With an empty
`API_KEYS`, every `/v1` request gets `401` and the startup log says so: a
missing setting never leaves the API open.

## Keeping a free instance awake

Render's free services go to sleep after about 15 minutes without traffic.
Waking up takes a while because Chromium has to boot again, and in-memory async
jobs are lost.

**Page monitoring needs this.** Monitor checks run on a timer inside the app,
so a sleeping service checks nothing until a request wakes it. If you use
`/v1/monitors`, keep the service awake with the ping below or use a paid plan,
and set `REDIS_URL` so monitors survive restarts and redeploys.

- **Ping it.** Point UptimeRobot, cron-job.org or a scheduled GitHub Action at
  `GET /healthz` every 10 minutes. It needs no key.
- **Retry on `503`.** Requests that arrive while the browser is still booting
  get `503`. Clients should retry with backoff.
- **Outgrowing the free tier?** Set `plan: starter` in `render.yaml` (2 GB RAM,
  never sleeps) and raise `CONCURRENCY` to 3–4.

## Any other Docker host

```bash
docker build -t urltoscreenshot .
docker run -d --restart unless-stopped -p 10000:10000 \
  -e API_KEYS="$(openssl rand -hex 32)" \
  -e CONCURRENCY=2 \
  --shm-size=1g \
  urltoscreenshot
```

`--shm-size` gives Chromium room for its shared memory. Use `/healthz` as the
container's health check. Put it behind HTTPS (Caddy, nginx, a load balancer)
so keys aren't sent in the clear.

## Persisting async jobs with Redis

By default async jobs live in memory, so a restart or a free-tier sleep loses
them. Point the service at Redis and they survive:

```bash
REDIS_URL=redis://default:<password>@<host>:6379/0
```

Any Redis 6+ works: Upstash and Redis Cloud have free tiers, or use Render Key
Value. Use `rediss://` for TLS. Jobs keep their 24-hour expiry, and Redis
deletes them on its own.

You can also run several instances behind a load balancer: any instance can
answer a poll. The capture itself still runs on the instance that accepted the
job, so a job that was mid-capture during a crash stays `processing` until it
expires.

`/healthz` shows which store is active (`"job_store": "redis"` or `"memory"`).
If Redis can't be reached at boot, the service logs an error and falls back to
memory instead of failing to start.

## Rate limits

`RATE_LIMIT` is a per-key limit over a rolling 60-second window. Every response
carries `X-RateLimit-Limit`, `X-RateLimit-Remaining` and `X-RateLimit-Reset`.
Going over returns `429` with a `Retry-After` header.

## Upgrading from Pixforge

This project used to be called Pixforge and was set up to sit behind RapidAPI.
If you deployed that version:

- **Env vars**: the old `PIXFORGE_*` names still work and log a deprecation
  warning. Rename them when convenient: `PIXFORGE_API_KEY` → `API_KEYS`,
  `PIXFORGE_RATE_LIMIT` → `RATE_LIMIT`, `PIXFORGE_CONCURRENCY` → `CONCURRENCY`,
  `PIXFORGE_WIDTH` → `DEFAULT_WIDTH` (same for `HEIGHT`, `TYPE`, `QUALITY`,
  `TIMEOUT_MS`), `PIXFORGE_JOB_TTL` → `JOB_TTL`, `PIXFORGE_REDIS_URL` →
  `REDIS_URL`, `PIXFORGE_DEBUG` → `DEBUG`.
- **RapidAPI**: the `X-RapidAPI-Proxy-Secret` check is gone, and
  `PIXFORGE_RAPIDAPI_PROXY_SECRET` is ignored. Clients authenticate with an API
  key.
- **Webhooks**: the signature header is now `X-Webhook-Signature` (was
  `X-Pixforge-Signature`). Same HMAC-SHA256 of the body.
- **Job tokens**: an async job's `access_token` now only works for polling that
  job. It is no longer accepted as an API key.

## Production checklist

- [ ] `API_KEYS` holds long, random keys, one per client, not committed anywhere
- [ ] The service is only reachable over HTTPS (Render does this for you)
- [ ] `DEBUG` is **off**. It returns internal exception messages to clients.
- [ ] `CONCURRENCY` matches your RAM
- [ ] Something is pinging `/healthz`
- [ ] `REDIS_URL` is set if async jobs must survive restarts
- [ ] Your webhook receivers check `X-Webhook-Signature`
