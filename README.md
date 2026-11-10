# Clara AI WhatsApp

WhatsApp inbox for Clara AI. A Gupshup webhook and an API-key ingest endpoint store every inbound message, outbound send, and delivery status in MongoDB. Images, documents, and voice notes can be copied into Cloudinary or Backblaze B2. The dashboard is a login-gated inbox: threads, contacts, templates, and counts.

This service does not send WhatsApp messages. Outbound rows arrive from the existing agent through `POST /ingest`.

The public [Kisna dashboard](https://github.com/Qlink149/kisna_chatbot_dashboard) is the UI reference (cookie session, sidebar, inbox, stat cards). Kisna catalogue, stores, complaints, callbacks, and vTiger screens are not included. The `kisna-chatbot` backend repository was not readable from this environment, so the webhook follows Gupshup's v2 JSON and the Meta Cloud API shape that Gupshup forwards, which is the same family of callbacks used by the other Qlink WhatsApp backends.

## Layout

```
backend/     FastAPI app, Vercel Python entrypoint, import script, tests
dashboard/   React + Vite + Tailwind + shadcn inbox
```

## Local setup

Python 3.12 and Node 22.

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp ../.env.example ../.env   # then fill in values
uvicorn app.main:app --reload --port 8000
```

```bash
cd dashboard
npm install
npm run dev
```

The Vite dev server proxies `/system`, `/health`, `/webhook`, and `/ingest` to `http://127.0.0.1:8000`, so leave `VITE_API_URL` empty locally. Open http://localhost:5173 and sign in with `ADMIN_USERNAME` / `ADMIN_PASSWORD`.

MongoDB can be Atlas (`MONGO_URI`) or a local server:

```bash
docker run -d --name clara-mongo -p 27017:27017 mongo:7
```

`MONGO_URI=mongodb://localhost:27017` and `MONGO_DB_NAME=clara_whatsapp` (the default name).

Tests use [mongomock](https://github.com/mongomock/mongomock) and do not need a server:

```bash
cd backend
pytest
```

## Import a JSONL log

The importer accepts the agent log shape (`dir` or `direction`, `from`/`to`/`number`, `text`, `template`/`params`/`rendered`, `media_id`, `audio`, `transcript`, `http`, `resp`, `ts`). Re-running it does not duplicate rows. Inbound rows dedupe on the WhatsApp message id, outbound rows on the id in Gupshup's send response, and everything else on a fingerprint of direction, number, time, and text.

```bash
cd backend
python scripts/import_jsonl.py samples/log_schema_samples.jsonl
python scripts/import_jsonl.py samples/log_schema_samples.jsonl --dry-run
```

The same body can be posted by the agent:

```bash
curl -X POST http://127.0.0.1:8000/ingest \
  -H "X-API-Key: $INGEST_API_KEY" \
  -H "Content-Type: application/x-ndjson" \
  --data-binary @samples/log_schema_samples.jsonl
```

`POST /ingest/messages` with `{"records":[...]}` or one JSON object does the same thing. `INGEST_API_KEY` must be set or the route returns 503.

Local paths in the log (`/workspace/...`, `media/note.ogg`) are kept as metadata. Only `http`/`https` media is eligible for object storage, and only when a webhook or ingest is handled while storage credentials are configured. Historical files that live on another machine are not uploaded.

## API

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| POST | `/system/auth/login` | password | Sets the `clara_session` JWT cookie |
| POST | `/system/auth/logout` | cookie | Clears the cookie |
| GET | `/system/auth/me` | cookie | Current super-admin |
| GET | `/system/conversations` | cookie | Inbox, newest first |
| GET | `/system/conversations/{number}/messages` | cookie | Thread. `before` is an ISO timestamp |
| GET | `/system/contacts` | cookie | Same rows as conversations, plus notes |
| PATCH | `/system/contacts/{number}` | cookie | `display_name`, `notes`, `tags` |
| GET | `/system/templates` | cookie | Templates seen on outbound sends |
| GET | `/system/stats?period=all\|day\|week\|month\|year` | cookie | Counts and delivery |
| POST | `/system/conversations/{number}/send` | cookie | Always 403. Nothing is sent |
| POST | `/webhook/gupshup` and `/webhook/whatsapp` | optional secret | Inbound messages and status events |
| GET | `/webhook/whatsapp` | verify token | Meta `hub.challenge` handshake |
| POST | `/ingest` | `X-API-Key` | Agent log lines |
| GET | `/health` | none | Process up, Mongo ping |

Status events (`sent`, `delivered`, `read`, `failed`, `enqueued`) update the matching outbound row and are kept on their own. A later weaker status does not downgrade a delivered or read message. A status that arrives before the send is ingested is applied when the send lands.

## Object storage

`STORAGE_BACKEND=cloudinary` (default) or `b2`. If the selected credentials are empty, the message is still stored and `media.stored` stays false. The dashboard shows a placeholder plus the caption or transcript.

Cloudinary: images use the image resource type, audio and video use the video resource type so the browser can play them, and documents are raw files.

B2: S3 `PutObject` against `B2_ENDPOINT`. Set `B2_PUBLIC_URL_BASE` (for example a public bucket URL or Cloudflare domain) so links do not expire. Without it, the saved URL is presigned for 7 days.

Inbound media download:

- Gupshup payloads that include `payload.url` are fetched with `GUPSHUP_API_KEY` when the host is Gupshup.
- Meta payloads that include a media id are resolved with `WHATSAPP_TOKEN` against `https://graph.facebook.com/{WHATSAPP_GRAPH_VERSION}/{media-id}`, then the returned URL is downloaded with the same token.

Files over 20 MB are skipped. A download or upload failure does not fail the webhook; the message is kept.

## Gupshup webhook

In the Gupshup app, set the callback URL to:

```
https://<api-host>/webhook/gupshup
```

Subscribe at least `MESSAGE`, `SENT`, `DELIVERED`, `READ`, `FAILED`, and `ENQUEUED`. Version 2 (Gupshup's own JSON) and the Meta Cloud API body (`object: whatsapp_business_account`) are both accepted on `/webhook/gupshup` and `/webhook/whatsapp`.

If Meta's setup calls a GET verification challenge, set `WEBHOOK_VERIFY_TOKEN` and use `/webhook/whatsapp`.

Optional hardening:

- `WEBHOOK_SHARED_SECRET`: Gupshup must send header `X-Webhook-Secret` or query `?token=`.
- `META_APP_SECRET`: POST bodies must carry a valid `X-Hub-Signature-256`.

Gupshup retries when the callback is not a 2xx. The handler stores the message before it responds. It never replies to the user on WhatsApp.

## Vercel

Create two projects from this repo.

**API.** Root directory `backend`. Framework: Other. The Python entry is `backend/api/index.py` (`vercel.json` routes every path to it). Set the env vars from `.env.example`. `COOKIE_SAMESITE=none` and `COOKIE_SECURE=true` so the dashboard on another host can send the cookie. `CORS_ORIGINS` must be the dashboard origin, not `*`.

**Dashboard.** Root directory `dashboard`. Framework: Vite. Set `VITE_API_URL` to the API origin (no trailing slash), for example `https://clara-whatsapp-api.vercel.app`. `VITE_ENABLE_DASHBOARD_SEND` stays `false`.

Redeploy the dashboard after changing `VITE_*` values; Vite inlines them at build time.

## Environment variables

See `.env.example`. The ones that matter on day one:

| Variable | Required | Notes |
| --- | --- | --- |
| `MONGO_URI` | yes | Atlas connection string |
| `MONGO_DB_NAME` | no | Default `clara_whatsapp` |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | yes | Single super-admin |
| `JWT_SECRET` | yes | Long random string |
| `INGEST_API_KEY` | yes, for the agent | Header `X-API-Key` |
| `CORS_ORIGINS` | yes, in production | Dashboard origin |
| `COOKIE_SAMESITE` / `COOKIE_SECURE` | production | `none` / `true` across Vercel hosts |
| `STORAGE_BACKEND` | no | `cloudinary`, `b2`, or `none` |
| `CLOUDINARY_*` or `B2_*` | for media upload | Placeholders until credentials exist |
| `GUPSHUP_API_KEY` / `WHATSAPP_TOKEN` | for media download | Not used to send |
| `WEBHOOK_VERIFY_TOKEN` | for Meta GET verify | |
| `VITE_API_URL` | production dashboard | Empty in local dev |
| `VITE_ENABLE_DASHBOARD_SEND` | no | Must stay false. No send client exists |

## What is left

- Atlas URI, storage credentials, and the Gupshup or Meta token are not in this repo. Until they are set, messages are stored and media URLs from the provider are kept only when the payload included one.
- The Gupshup callback still has to be saved in their console (steps above).
- Voice transcripts are stored when the agent or the log includes them. This app does not run speech-to-text.
- Files that only exist as local paths on the agent machine are not copied into object storage.
- Dashboard sending stays off. `POST /system/conversations/{number}/send` returns 403 and does not call Gupshup.
