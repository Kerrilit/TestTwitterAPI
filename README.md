# Twitter/X Collector Microservice

FastAPI microservice for collecting Twitter/X accounts, posts, and replies through
provider adapters. The first implemented provider is
[TwitterAPI.io](https://twitterapi.io/?ref=NateHerkelman).

The service is designed as Stage 2 of the collection system described in the
project document: it exposes a normalized API for account and post collection,
keeps provider-specific details behind an adapter interface, handles retries and
rate limits, logs request/response metadata, and stores raw provider payloads in
JSONL files.

## What Is Implemented

The service implements the requested six flows:

1. Return configured default accounts.
2. Search accounts by query.
3. Return posts from an account, optionally with replies.
4. Return posts by a list of post IDs.
5. Search posts by query.
6. Return replies for a post.

Implemented HTTP endpoints:

```text
GET  /health
GET  /accounts/default
GET  /accounts/search
GET  /accounts/{handle}/posts
POST /posts/by-ids
GET  /posts/search
GET  /posts/{post_id}/replies
```

Interactive OpenAPI documentation is available at:

```text
http://localhost:8000/docs
```

## Architecture

The project separates API, business logic, provider integration, and storage-like
concerns.

```text
app/
  main.py
  dependencies.py

  core/
    config.py
    errors.py
    http.py
    logging.py

  providers/
    base.py
    factory.py
    twitterapi_io.py

  repositories/
    raw_payloads.py

  routers/
    accounts.py
    health.py
    posts.py

  schemas/
    accounts.py
    common.py
    errors.py
    posts.py

  services/
    twitter_collection.py

  utils/
    pagination.py
    twitter.py
```

### Layer Responsibilities

`routers/`

FastAPI route definitions. They validate request parameters and return response
schemas. Routers do not know TwitterAPI.io response shapes.

`services/`

Business-facing collection methods. This layer depends on the abstract provider
contract, not on a concrete provider implementation.

`providers/base.py`

Defines the provider interface:

```python
get_accounts()
search_accounts()
get_account_posts()
get_posts_by_ids()
search_posts()
get_replies()
```

Future providers should implement this contract and return the same normalized
schemas.

`providers/twitterapi_io.py`

TwitterAPI.io adapter. It calls provider endpoints, handles provider pagination
fields, stores raw payloads, and normalizes provider data into the service DTOs.

`core/http.py`

Shared async HTTP client based on `httpx.AsyncClient`. It implements:

- retryable status handling;
- exponential backoff with jitter;
- `Retry-After` support for rate limits;
- provider error mapping.

`core/errors.py`

Centralized application and provider exceptions. FastAPI exception handlers
convert these exceptions into consistent JSON error responses.

`repositories/raw_payloads.py`

Simple file-backed raw payload storage. Each provider response is appended to a
daily JSONL file.

## Provider Design

The current provider key is:

```text
twitterapi_io
```

The service is intentionally provider-based. Adding another provider should only
require:

1. Create `app/providers/new_provider.py`.
2. Implement `XProvider` from `app/providers/base.py`.
3. Register it in `app/providers/factory.py`.
4. Add provider-specific env vars.

Routers and the collection service should not need to change.

## Data Model

The public API returns normalized objects.

### Account

```json
{
  "id": "44196397",
  "username": "elonmusk",
  "display_name": "Elon Musk",
  "description": "...",
  "url": "https://x.com/elonmusk",
  "followers_count": 123,
  "following_count": 123,
  "posts_count": 123,
  "avatar_url": "https://...",
  "location": "Mars",
  "verified": true,
  "created_at": "2009-06-02T20:12:29Z",
  "provider_metadata": {
    "provider_key": "twitterapi_io",
    "fetched_at": "2026-06-17T12:00:00+00:00",
    "raw_payload_ref": "data/raw_payloads/twitterapi_io-2026-06-17.jsonl#...",
    "raw": null
  }
}
```

### Post

```json
{
  "id": "1234567890",
  "url": "https://x.com/elonmusk/status/1234567890",
  "text": "Post text",
  "created_at": "2026-06-17T12:00:00Z",
  "lang": "en",
  "author": {},
  "metrics": {
    "retweets": 10,
    "replies": 5,
    "likes": 100,
    "quotes": 2,
    "views": 1000,
    "bookmarks": 1
  },
  "media": [],
  "is_reply": false,
  "in_reply_to_id": null,
  "conversation_id": "1234567890",
  "replies": [],
  "provider_metadata": {}
}
```

Replies use the same post shape plus:

```json
{
  "parent_post_id": "1234567890"
}
```

## Requirements

- Python 3.12+
- Poetry 2.x
- Docker and Docker Compose
- TwitterAPI.io API key for real provider calls

Get the provider key from TwitterAPI.io:

```text
https://twitterapi.io/?ref=NateHerkelman
```

The referral link is included because the task specifically asks to use it.

## Environment Variables

Copy the example file:

```bash
cp .env.example .env
```

On Windows PowerShell:

```powershell
Copy-Item .env.example .env
```

Edit `.env` and set:

```env
TWITTERAPI_IO_API_KEY=your_real_key
```

Full `.env.example`:

```env
APP_NAME=Twitter/X Collector
ENVIRONMENT=local
LOG_LEVEL=INFO

TWITTER_PROVIDER_KEY=twitterapi_io
TWITTERAPI_IO_API_KEY=replace_me
TWITTERAPI_IO_BASE_URL=https://api.twitterapi.io
DEFAULT_TWITTER_HANDLES=elonmusk,realDonaldTrump

HTTP_TIMEOUT_SECONDS=30
HTTP_MAX_RETRIES=3
HTTP_BACKOFF_BASE_SECONDS=0.5
HTTP_BACKOFF_MAX_SECONDS=10
PROVIDER_MAX_REQUESTS_PER_SECOND=5
PROVIDER_MAX_REQUESTS_PER_MINUTE=120

RAW_PAYLOAD_LOG_ENABLED=true
RAW_PAYLOAD_LOG_DIR=data/raw_payloads
```

### Important Env Vars

`TWITTER_PROVIDER_KEY`

Default provider used by endpoints when `provider_key` is not specified.

`TWITTERAPI_IO_API_KEY`

Required for TwitterAPI.io calls. If it is missing, provider endpoints return a
structured configuration error.

`DEFAULT_TWITTER_HANDLES`

Comma-separated handles returned by `GET /accounts/default`. Default:

```text
elonmusk,realDonaldTrump
```

`RAW_PAYLOAD_LOG_DIR`

Directory where JSONL raw payload files are written.

## Run With Docker

Build and start:

```bash
docker compose up --build
```

The API will be available at:

```text
http://localhost:8000
```

Open Swagger UI:

```text
http://localhost:8000/docs
```

Stop:

```bash
docker compose down
```

Raw payload logs are mounted to the host directory:

```text
./data/raw_payloads
```

The compose file allows the service to start even if `.env` has not been created
yet. This is useful for checking `/health` and `/docs`. Real provider endpoints
still require `TWITTERAPI_IO_API_KEY`.

## Run Locally With Poetry

Install dependencies:

```bash
poetry install
```

Start the development server:

```bash
poetry run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Then open:

```text
http://localhost:8000/docs
```

## API Usage

The examples below assume the service is running on `localhost:8000`.

### 1. Health

```bash
curl http://localhost:8000/health
```

Response:

```json
{
  "message": "ok"
}
```

### 2. Default Accounts

```bash
curl "http://localhost:8000/accounts/default"
```

With raw provider payload included in the response:

```bash
curl "http://localhost:8000/accounts/default?include_raw=true"
```

Notes:

- Uses `DEFAULT_TWITTER_HANDLES`.
- Default handles are `elonmusk` and `realDonaldTrump`.
- Raw payloads are logged to JSONL files even when `include_raw=false`.

### 3. Search Accounts

```bash
curl "http://localhost:8000/accounts/search?query=openai&limit=20"
```

With pagination:

```bash
curl "http://localhost:8000/accounts/search?query=openai&limit=20&cursor=NEXT_CURSOR"
```

With explicit provider:

```bash
curl "http://localhost:8000/accounts/search?query=openai&provider_key=twitterapi_io"
```

### 4. Account Posts

```bash
curl "http://localhost:8000/accounts/elonmusk/posts?limit=20"
```

With provider pagination:

```bash
curl "http://localhost:8000/accounts/elonmusk/posts?limit=20&cursor=NEXT_CURSOR"
```

With replies collected for each returned post:

```bash
curl "http://localhost:8000/accounts/elonmusk/posts?limit=5&with_replies=true&replies_limit=10"
```

Cost note: `with_replies=true` can multiply provider calls. For example,
`limit=5&replies_limit=10` means one call for account posts plus up to five
reply collection calls.

### 5. Posts By IDs

```bash
curl -X POST "http://localhost:8000/posts/by-ids" \
  -H "Content-Type: application/json" \
  -d "{\"ids\":[\"1234567890\",\"https://x.com/elonmusk/status/9876543210\"]}"
```

With explicit provider and raw response:

```bash
curl -X POST "http://localhost:8000/posts/by-ids" \
  -H "Content-Type: application/json" \
  -d "{\"ids\":[\"1234567890\"],\"provider_key\":\"twitterapi_io\",\"include_raw\":true}"
```

The service accepts both numeric post IDs and post URLs.

### 6. Search Posts

```bash
curl "http://localhost:8000/posts/search?query=from:OpenAI%20AI&limit=20"
```

Top results instead of latest:

```bash
curl "http://localhost:8000/posts/search?query=AI&query_type=Top"
```

With advanced Twitter/X query operators:

```bash
curl "http://localhost:8000/posts/search?query=%23AI%20lang:en%20-filter:replies&limit=20"
```

TwitterAPI.io advanced search expects date/time filters inside the query string,
for example:

```text
since_time:1715817600 until_time:1715904000
```

### 7. Post Replies

```bash
curl "http://localhost:8000/posts/1234567890/replies?limit=20"
```

Post URLs are also accepted:

```bash
curl "http://localhost:8000/posts/https%3A%2F%2Fx.com%2Felonmusk%2Fstatus%2F1234567890/replies"
```

Using a raw URL inside a path parameter can be awkward because of slashes. In
practice, prefer the numeric post ID for this endpoint.

## Pagination

Provider pagination is exposed with:

```json
{
  "next_cursor": "cursor-value",
  "has_next_page": true
}
```

Pass the cursor back to the same endpoint:

```bash
curl "http://localhost:8000/posts/search?query=AI&cursor=cursor-value"
```

The service intentionally does not auto-drain all pages in one request. This
keeps API calls predictable and avoids accidental credit usage.

## Retries And Rate Limits

External provider calls are retried for:

```text
408, 409, 425, 429, 500, 502, 503, 504
```

Behavior:

- retries use exponential backoff with jitter;
- `Retry-After` is respected when present;
- after retry exhaustion, `429` becomes a structured rate-limit error;
- provider transport/timeouts become provider unavailable errors;
- provider `401`/`403` become provider auth errors.

Retry settings:

```env
HTTP_MAX_RETRIES=3
HTTP_BACKOFF_BASE_SECONDS=0.5
HTTP_BACKOFF_MAX_SECONDS=10
HTTP_TIMEOUT_SECONDS=30
PROVIDER_MAX_REQUESTS_PER_SECOND=5
PROVIDER_MAX_REQUESTS_PER_MINUTE=120
```

`PROVIDER_MAX_REQUESTS_PER_SECOND` and `PROVIDER_MAX_REQUESTS_PER_MINUTE`
throttle outgoing provider requests locally. This is especially important for
bulk endpoints, which run independent account requests concurrently but still
pass through the shared limiter.

## Error Format

Errors are returned consistently:

```json
{
  "code": "provider_rate_limited",
  "message": "Provider rate limit exceeded.",
  "details": {
    "provider_key": "twitterapi_io"
  },
  "request_id": "..."
}
```

Common codes:

```text
provider_not_configured
unsupported_provider
provider_auth_error
provider_rate_limited
provider_unavailable
provider_bad_response
internal_error
```

Every response includes an `x-request-id` header. If the caller sends
`x-request-id`, the service reuses it.

## Logging

The service logs JSON to stdout.

Request logs include:

```text
request_id
method
path
status_code
duration_ms
```

Provider logs include:

```text
provider_key
method
url
params
status_code
duration_ms
attempt
headers
```

Sensitive headers such as `X-API-Key`, `Authorization`, and cookies are masked.

## Raw Payload Logs

Provider responses are saved as JSONL records.

Default path:

```text
data/raw_payloads/twitterapi_io-YYYY-MM-DD.jsonl
```

Each line has this shape:

```json
{
  "id": "uuid",
  "provider_key": "twitterapi_io",
  "operation": "search_posts",
  "request": {
    "path": "/twitter/tweet/advanced_search",
    "params": {
      "query": "AI",
      "queryType": "Latest"
    }
  },
  "payload": {},
  "fetched_at": "2026-06-17T12:00:00+00:00"
}
```

The normalized API response includes a reference:

```json
{
  "raw_payload_ref": "data/raw_payloads/twitterapi_io-2026-06-17.jsonl#record-id"
}
```

Disable raw payload logging:

```env
RAW_PAYLOAD_LOG_ENABLED=false
```

## Tests

Run tests:

```bash
poetry run pytest
```

Run lint:

```bash
poetry run ruff check .
```

Check formatting:

```bash
poetry run ruff format --check .
```

Current tests cover:

- handle and post ID normalization;
- provider response normalization;
- cursor propagation;
- retry on retryable provider status;
- rate-limit error mapping.

Tests use `httpx.MockTransport`, so they do not spend TwitterAPI.io credits.

## Docker Verification

Build the image:

```bash
docker compose build
```

Start it:

```bash
docker compose up
```

Check health:

```bash
curl http://localhost:8000/health
```

Expected:

```json
{"message":"ok"}
```

## Adding A New Provider

Create a provider implementation:

```python
from app.providers.base import XProvider


class NewProvider(XProvider):
    provider_key = "new_provider"

    async def get_accounts(...):
        ...
```

Register it:

```python
def build_provider(provider_key: str, ...):
    if provider_key == "new_provider":
        return NewProvider(...)
```

Keep provider-specific response fields in raw payloads unless the product needs
them in the normalized API.

## Verification Performed

The current implementation was verified with:

```bash
poetry lock
poetry install
poetry run pytest
poetry run ruff check .
docker compose build
```

All tests and lint checks pass, and the Docker image builds successfully.
