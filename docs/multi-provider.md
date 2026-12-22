# Provider implementation notes

BookBeacon is the continuation of BookOrbit RPC 0.2.2. All six adapters have passed initial live-server smoke tests on Windows; Audiobookshelf reading and listening were tested separately. BookBeacon 0.3.0 retains the existing Discord application ID.

## Architecture

```text
  provider_catalog.py                 config.py / app.py
          |                                  |
          +----------- registry.py -----------+
                            |
                     ReadingProvider
                            |
     +----------+-----------+-----------+----------+----------+
     |          |           |           |          |          |
  BookOrbit   Komga       Kavita    Grimmory      ABS      Calibre
     |          |           |           |          |          |
     +----------+-----------+-----------+----------+----------+
                            |
                 models.ReadingActivity
                            |
              service.py -> reading.py -> Discord
```

The `ReadingProvider` structural protocol defines authentication, activity discovery and optional metadata enrichment. The service uses a factory registry to inject a provider; it does not branch on server-specific response formats. Each adapter owns its authentication, endpoints, timestamp units and progress parsing. `HTTPProvider` owns shared HTTP handling and a bounded metadata cache. The existing BookOrbit client is retained in its own adapter; its former module is a compatibility re-export. The shared reading model is frozen, with opaque IDs, timezone-aware timestamps, percentage in 0–100 or `None`, optional page position and optional audio time. `ReadingActivity` deliberately reports recent synchronized progress, not a confirmed live session. It does not invent activity timestamps at polling time.

## Trying the providers

In the GUI, disconnect, choose a provider, enter its server root URL and credentials, save and reconnect. Credentials are separate for each server type. Do not append `/api` to the root URL. The application polls one provider at a time. Existing configuration files default to BookOrbit; environment variables remain supported. Keep configuration files private: keys and passwords are stored locally in the INI, not in an OS credential vault. Prefer HTTPS, particularly outside your trusted local network. TLS verification remains enabled; redirects are refused. Never paste secrets into issue reports.

| Provider ID | Credentials | API scope | Status |
| --- | --- | --- | --- |
| `bookorbit` | User API key | Existing reading activity | Live smoke test passed |
| `komga` | User API key | Comics and EPUB | Live smoke test passed |
| `kavita` | User Auth Key | On-deck and chapter progress | Live smoke test passed |
| `grimmory` | Local username/password | Paginated books API | Live smoke test passed |
| `audiobookshelf` | Personal API key/token | Audiobooks, podcasts, unambiguous ebook progress | Live smoke test passed |
| `calibre` | Content Server username/password | Authenticated web-reader progress | Live smoke test passed; internal API |

Example CLI configuration (use the actual values for your own server):

```ini
[DEFAULT]
provider = komga
komga_host = http://localhost:25600
komga_api_key =
polling_rate = 5
inactivity_timeout = 300
```

Supply the key via `KOMGA_API_KEY` in the environment rather than passing it on the command line. The equivalents are `BOOKORBIT_API_KEY`, `KAVITA_API_KEY`, `AUDIOBOOKSHELF_API_KEY`, `GRIMMORY_PASSWORD` and `CALIBRE_PASSWORD`. Password-based providers use `<provider>_username` and `<provider>_password`. For all providers, `<provider>_host` holds the URL. Environment credentials override only the matching provider's setting.

## API research and implementation details

### Polling and request counts

BookOrbit, Komga, Kavita and Grimmory request one result in descending reading order. An empty list ends discovery. If the first record cannot be used, BookBeacon can request a larger window once and skip IDs it has already checked. A valid but expired reading position is treated as inactivity. Sort order matters, especially on older servers and when multiple entries share a timestamp.

Kavita, Calibre and Audiobookshelf reuse the first authenticated response for the initial poll. Calibre and Audiobookshelf request details for the newest eligible activity first. Audiobookshelf observes all progress rows to distinguish listening from reading and tries the next candidate if a podcast episode is missing.

The table describes routine activity requests. Authentication, missing metadata, compatibility retries and public metadata lookups can add requests.

| Provider | Typical requests per poll | Upstream source checked |
| --- | --- | --- |
| BookOrbit | 1 shelf plus 1 progress request if populated | [v3.13.0](https://github.com/bookorbit/bookorbit/blob/v3.13.0/server/src/modules/dashboard/dashboard.repository.ts#L109-L139) |
| Komga | 1 list plus 1 locator for a recent EPUB | [1.30.3](https://github.com/gotson/komga/blob/1.30.3/komga/src/main/kotlin/org/gotson/komga/infrastructure/jooq/main/BookDtoDao.kt#L97-L160) |
| Kavita | 1 on-deck request and up to 1 volume lookup on the normal path | [v0.9.2](https://github.com/Kareadita/Kavita/blob/v0.9.2/Kavita.Database/Repositories/SeriesRepository.cs#L750-L774) |
| Grimmory | 1 filtered list | [v3.7.0](https://github.com/grimmory-tools/grimmory/blob/v3.7.0/backend/src/main/java/org/booklore/service/browse/BookSortRegistry.java#L53-L55) |
| Audiobookshelf | 1 progress list plus item details on a cache miss | [v3.0.1](https://github.com/advplyr/audiobookshelf/blob/v3.0.1/server/controllers/MeController.js#L107-L115) |
| Calibre | 1 interface update plus book details on a cache miss | [v9.21.0](https://github.com/kovidgoyal/calibre/blob/v9.21.0/src/calibre/srv/last_read.py#L89-L102) |

### BookOrbit

BookBeacon authenticates through `/api/v1/auth/me` and requests `/dashboard/scrollers/continue-reading?limit=1`. BookOrbit sorts by the primary file's `lastReadAt`, then descending book ID. BookBeacon reads `/books/{id}/progress` for per-file timestamps and positions. The shelf card's `updatedAt` describes book metadata. If the first book disappeared (HTTP 404) or has no usable progress rows, discovery can widen to five books. A valid first book ends the search. A secondary file in a different book can have newer progress than the first book's primary file and be missed. Optional book details are cached.

### Komga

[OpenAPI schema](https://raw.githubusercontent.com/gotson/komga/master/komga/docs/openapi.json) · [API docs](https://komga.org/docs/openapi/) · [KOReader integration](https://komga.org/docs/guides/koreader/)

Uses `X-API-Key`, `/api/v2/users/me`, and `POST /api/v1/books/list` with an in-progress condition and read-date sort. Reads `readProgress.readDate`, not the metadata modification timestamp. Requests one item with a fallback of 50, filters recent progress, reads `media.pagesCount` for non-EPUB files and the Readium `GET /api/v1/books/{id}/progression` locator for EPUB progress. If a locator is unavailable, reports activity without claiming a page number or percentage. No content is downloaded and no progress is written. The current API was smoke-tested; older Komga releases may not implement the v2 identity or POST search API.

### Kavita

[Official API](https://www.kavitareader.com/docs/api/) · [On-deck schema](https://skmtc.dev/kareadita/apis/kavita/docs/api/Series/on-deck/post) · [Volumes schema](https://skmtc.dev/kareadita/apis/kavita/docs/api/Series/volumes/get)

Uses `x-api-key` and `POST /api/Series/on-deck`, then `GET /api/Series/volumes` with user-specific chapter progress. Reads `lastReadingProgressUtc` rather than the file modification timestamp. A chapter's pages-read count divided by chapter pages gives a reader-relative fraction. EPUBs do not get physical page numbers. On-deck sorts series by the latest user progress. Discovery starts with one series and can widen to five if chapter data is unusable or the latest chapter is complete. The Auth Key and EPUB progress were smoke-tested. A separate live activity endpoint is not used because user permissions and external-client coverage need verification. Some clients may update only series-level or coarse chapter progress.

### Grimmory

[API documentation](https://grimmory.org/api/) · [Login](https://grimmory.org/api/operations/loginuser/) · [Continue reading](https://grimmory.org/api/operations/appgetcontinuereading/)

Uses `POST /api/v1/auth/login` with local credentials and keeps the returned access token in memory. A failed poll causes reauthentication through the existing shared backoff. Uses `GET /api/v1/books/page` with repeated `facet` parameters for reading status and supported file types, sorted by `-lastReadTime`, with a size of one and a fallback of 48. Reads `content`, `metadata`, `primaryFile`, `lastReadTime` and `epubProgress.percentage` (0–100), verified against the live EPUB response. Other formats may report activity without percentage; their progress fields have not yet been validated. SSO and audiobook sessions are not implemented. External-client synchronization remains unverified.

### Audiobookshelf

[API reference](https://api.audiobookshelf.org/)

Uses Bearer authentication, `/api/me/progress` and `/api/items/{id}?expanded=1`. HTTP 404 or 405 on the progress route switches to `/api/me` until reauthentication. The progress route still returns all progress rows, without the rest of the user profile. The user's `mediaProgress` records contain `lastUpdate` in milliseconds and fractional `progress`/`ebookProgress`. The normalizer converts progress to 0–100 and reports time position/duration for audiobooks. Podcast episode IDs are resolved against the expanded item's episodes. Finished items are excluded. Because ebook and audio share a timestamp, records with both kinds of progress are suppressed until a change in only one kind of progress identifies the mode. This is intentionally conservative and may miss activity. The admin-only online-user playback endpoint is not used. Pause detection is timeout-based, not real-time. API-token authentication and ebook/audio progress were smoke-tested; podcasts remain unverified.

### Calibre Content Server (not Calibre-Web)

[Content Server manual](https://manual.calibre-ebook.com/en/server.html) · [Interface source](https://github.com/kovidgoyal/calibre/blob/master/src/calibre/srv/code.py) · [Reading position source](https://github.com/kovidgoyal/calibre/blob/master/src/calibre/srv/last_read.py)

Uses authenticated `GET /interface-data/update` and `/ajax/book/{book_id}/{library_id}`. The internal `recently_read_by_user` records contain `epoch` in nanoseconds (the source writes `time_ns()`), `pos_frac` in 0–1, and library-specific IDs. Conversion units are explicit. Requires a Content Server with authentication enabled; default Digest mode for HTTP and Basic mode for HTTPS. If a TLS reverse proxy fronts a Digest-only backend, authentication may need adjustment on the server or in a future adapter revision. Reading via the authenticated web reader is the intended initial test. Whether desktop and KOReader sync populate the same records remains unverified. This is an internal web-interface API and can change. Polling returns interface data rather than a dedicated small activity feed, so consider a longer poll interval if needed.

## Deferred integrations

- **Calibre-Web and Calibre-Web Automated:** Kobo state can be retrieved for a known book, but a safe user-specific recent-reading discovery endpoint was not verified. Native device library sync is not an appropriate polling interface because it can change synchronization state. CWA's KOReader progress integration also needs a verified recent-activity discovery API. No direct database access or device-sync emulation is included. [Calibre-Web source](https://github.com/janeczku/calibre-web/blob/master/cps/kobo.py), [CWA source](https://github.com/crocodilestick/Calibre-Web-Automated).
- **Calibre desktop:** would need local viewer integration or a plugin unless it synchronizes into the Content Server records.
- **Legacy BookLore:** separate adapter deferred until the relevant version and authentication/progress contract are verified. Komga compatibility alone does not establish support for all Komga endpoints.

## Verification

Use the existing project environment and run:

```powershell
uv sync --locked --all-extras
uv run python -m unittest discover -s tests -v
.\check.ps1 -Fix -Run
```

`tests/test_providers.py` uses synthetic responses based on researched schemas. `tests/test_provider_http.py` uses an actual aiohttp client against a local fixture server. These tests check our code, not the upstream server implementations. Run all standard lint/type checks and Windows/macOS/Linux GUI tests before merging. Initial live smoke tests are distinct from the exhaustive checklist below.

For each real server, use a non-admin test account and a small library:

- [ ] Correct credentials connect; invalid credentials fail without exposing them.
- [ ] Start reading with the native reader; title, author, progress and timestamp are correct.
- [ ] Verify the actual scale of fractional/percentage/page fields.
- [ ] Update progress several times; timer persists and metadata is not refetched unnecessarily.
- [ ] Switch books, finish one, and stop reading; verify activity clears after timeout.
- [ ] Restart Discord and interrupt/restart the server; verify recovery and no stale publication.
- [ ] Enable privacy options; confirm hidden metadata is not sent to Discord.
- [ ] Test external reading clients, including KOReader and native Kobo synchronization where supported.
- [ ] Verify GUI provider switching preserves the appropriate credential fields; restart and reconnect.

No provider can guarantee live presence when the reading device does not synchronize in time. Native Kobo and KOReader behavior must be measured independently. The existing Discord application ID and artwork asset key are retained for compatibility. See [the migration guide](migration.md).
