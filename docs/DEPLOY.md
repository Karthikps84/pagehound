# Deploying PageHound

PageHound is two services: an **API** (FastAPI, needs about 2 GB of RAM because of the vision and
re-ranking models) and a **web app** (Next.js). Pick one of the two setups below.

> [!WARNING]
> **A public link needs PageHound 3.0.0 or newer, with `DEMO_MODE=true`.** Older versions don't know that
> setting and would let anyone use your NVIDIA key without limits. If you deploy the `:latest` image, check that
> [3.0.0 has been released](https://github.com/Karthikps84/pagehound/releases) first.

## Option A: run everything on your own machine or server

```bash
cp .env.example .env        # set NVIDIA_API_KEY (and a long random AUTH_SECRET on a server)
docker compose up --build
```

Open http://localhost:3000. Documents and indexes live in the `pagehound-users` Docker
volume, so they survive restarts. To put it on a public server, set `DEMO_MODE=true`, set `CORS_ORIGINS` to your web
address, build the web image with `NEXT_PUBLIC_API_URL` pointing at the API address, and put both
behind HTTPS (Caddy or nginx).

## Option B: free hosted demo (Hugging Face Space for the API + Vercel for the web app)

### 1. Make the API image public
Every release publishes `ghcr.io/karthikps84/pagehound-api`. New GHCR packages are
private by default: open the package on GitHub, then **Package settings -> Change visibility ->
Public**.

### 2. Create the API Space
1. On https://huggingface.co/new-space choose **Docker** (blank), hardware **CPU basic**, visibility
   Public.
2. In the Space, add these two files:

   `README.md`
   ```yaml
   ---
   title: PageHound API
   sdk: docker
   app_port: 7860
   ---
   ```
   `Dockerfile`
   ```dockerfile
   FROM ghcr.io/karthikps84/pagehound-api:latest
   ENV PORT=7860
   ```
3. In **Settings -> Variables and secrets** add:

   | Name | Type | Value |
   |---|---|---|
   | `NVIDIA_API_KEY` | Secret | your NVIDIA key |
   | `CF_ACCOUNT_ID` | Secret | optional: Cloudflare account ID, for embeddings |
   | `CF_API_TOKEN` | Secret | optional: Cloudflare Workers AI token |
   | `AUTH_SECRET` | Secret | a long random string (`python -c "import secrets; print(secrets.token_hex(32))"`) |
   | `DEMO_MODE` | Variable | `true`. Limits each visitor, deletes their files after 24 hours and turns off web search. **Don't skip this on a public link** |
   | `MAX_UPLOAD_MB` | Variable | `10` |
   | `CORS_ORIGINS` | Variable | your Vercel URL, e.g. `https://pagehound.vercel.app` (add it after step 3) |

The API will be at `https://<your-user>-<space-name>.hf.space`. Check `/health`.

> The free Space has a **temporary disk**: uploaded documents are wiped whenever it
> restarts. That is fine for a demo. For real use, add persistent storage (paid) and set
> `USERS_ROOT=/data/users`, or use Option A.

### 3. Deploy the web app on Vercel
1. https://vercel.com/new -> import the GitHub repo.
2. **Root Directory:** `frontend`. Framework: Next.js (auto-detected).
3. **Environment variable:** `NEXT_PUBLIC_API_URL` = the Space URL from step 2 (no trailing slash).
4. Deploy, then copy the Vercel URL back into the Space's `CORS_ORIGINS` and restart the Space.

### 4. Check that demo mode is on
Open your Vercel URL. Under the upload button you should see *"Files are processed by NVIDIA and deleted after
24 hours. Don't upload anything private."* **If that line is missing, demo mode is off**: fix it before you share
the link.

### 5. Put the link in the README
Add the live demo link under the badges and the About box of the repo.

## Demo mode settings

All optional. They only apply when `DEMO_MODE=true`.

| Variable | Default | |
|---|---|---|
| `DEMO_MAX_FILES` | `5` | Files a visitor can have at once |
| `DEMO_MAX_QUESTIONS` | `30` | Questions per visitor, including questions about images |
| `DEMO_MAX_QUESTIONS_TOTAL` | `500` | Questions per day for the whole site. This is what caps your usage |
| `DEMO_TTL_HOURS` | `24` | How long a visitor's space and files are kept |

## Updating
Releases publish a new `:latest` image. Restart the Space (**Settings -> Factory reboot**) to pull
it; Vercel redeploys on every push to `main` by itself.

### Upgrading from 2.x
3.0 removed accounts, so there is nothing to sign in to, `ALLOW_SIGNUP` does nothing and can be deleted, and the
app opens on an empty space. Files uploaded under a 2.x account are not deleted: they are still in
`USERS_ROOT/<account id>/data/`. Upload them again to use them.
