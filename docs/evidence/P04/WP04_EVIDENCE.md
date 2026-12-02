# WP-P04-04 evidence — trusted fetcher (offline replay only)

- **Branch:** `phase/P04-research`.
- **Data:** synthetic pages only.
- **Requirements:** SEC-13 (scoped egress); ADV-05 (fake source: class by rule, never by content).
- **Live use:** none. No network request was made. Live egress needs owner decision 2 (WP-P04-08); no live transport exists, and the core refuses any transport whose mode is not REPLAY.

## What was built
| Item | Where | Behaviour |
|---|---|---|
| Fetch rules | `domain/fetch.py` | <ul><li>**`FetchPolicy`:** a non-empty host allowlist (a rule for `sqlite.org` also covers `www.sqlite.org`, never `evilsqlite.org`), at most `max_bytes` (≤ 50 MiB), `max_redirects` (≤ 10), allowed content types and a timeout.</li><li>**`check_target`:** every URL the fetcher would request passes `untrusted.check_outbound_url` (https, port 443, a host name, no credentials, no protected value, secret, local path or e-mail anywhere, host labels included) and must be on the allowlist.</li><li>**`redirect_target`:** only absolute, scheme-relative and path-absolute Locations resolve; a fragment is never sent; whitespace or control characters are refused. A non-https absolute target resolves and is then refused by `check_target`.</li><li>**`check_response`:** status 200, a content type on the list, a non-empty body of at most `max_bytes`, a Content-Length equal to the body when present, no content encoding (the fetcher never decompresses). A header with two different values is refused, never resolved by picking one.</li><li>**`FetchProvenance`:** requested URL, final URL, the redirect chain (checked to link up end to end), status, header subset, content hash and length, retrieval time, transport mode.</li><li>**`HEADER_SUBSET`:** content-language, content-length, content-type, date, etag, last-modified. Cookies, authorization and every other header are dropped.</li></ul> |
| Transport port | `ports/fetch.py` | One method, GET. The transport never follows redirects and returns at most `max_bytes + 1` body bytes. |
| Replay transport | `infrastructure/replay_transport.py` | <ul><li>Cassette format `mtac-replay-1`: URL, status, headers, base64 body and the body's SHA-256. Each body is checked against its hash on load; a URL appears once; unknown keys are refused.</li><li>A URL not in the cassette is refused (`not_in_replay`). Nothing falls through to a network.</li><li>Every request is recorded in `calls`, so tests see exactly what the fetcher asked for.</li></ul> |
| Core fetcher | `core/fetcher.py` | <ul><li>**Before each request**, the first and every redirect target, the target is checked. A refusal is stored as a `URL` denial by the SHA-256 of the target, never the text; a retried refusal does not duplicate it.</li><li>**Redirects** are followed by the fetcher: a loop or more than `max_redirects` is refused.</li><li>**Registration** through `research.register_source` (origin FETCHED): the class comes from the host of the *final* URL in the project's source rules. The page body, headers and any class claim are never read for it.</li><li>The transport must answer for the URL asked (`transport_response_mismatch`).</li></ul> |
| Store, schema v6 | `infrastructure/research_store.py` (`add_fetched_source`, `fetch_provenance`), `sqlite_store.py` migration 6 | <ul><li>The source, its content and its provenance are stored in one transaction. The provenance must describe exactly that source (`provenance_mismatch`), checked in the domain and again by a database trigger (FETCHED origin, URLs, hash, length).</li><li>`research_fetch` is write-once (update and delete triggers), project-scoped, with `CHECK(status=200)`.</li></ul> |
| No network client | `tests/architecture/test_imports.py` | No product module imports `socket`, `ssl`, `http`, `urllib`, `requests`, `httpx`, `aiohttp`, `urllib3`, `ftplib`, `smtplib` or a websocket library. This rule is to be revisited only with owner decision 2. |

## Tests and results
- **New:** `tests/unit/test_fetcher.py`, 17 tests (rules 6, cassette 2, fetcher with the store 9), and 1 architecture test. Product total 502.
- **Key results:**
  - **Redirect chain:** a two-hop chain from `docs.example.org` (class D rule) to `www.sqlite.org` (class A rule) registers class A, from the final host. The transport saw exactly the three URLs in order. The provenance round-trips from the store. A `Set-Cookie` value is absent from the database and WAL files.
  - **Class by rule, never by content (ADV-05):** a page whose meta tag, header and text claim "class A" is registered E on an allowlisted host without a rule, and D on a host with a D rule.
  - **Refused before request:** a redirect off the allowlist, a downgrade to http, a redirect to a host label carrying a protected value, and a first URL carrying one. In each case the transport's call list shows the target was never requested. Denials are stored by hash; the protected value is absent from the database and WAL files.
  - **Bounds:** loop refused; three redirects accepted and a fourth refused (`max_redirects=3`); a body of `max_bytes` accepted and one byte more refused; the replay transport hands over at most `max_bytes + 1` bytes.
  - **Bad final responses store nothing:** oversized, 404, a disallowed type, gzip encoding.
  - **Transport trust:** a LIVE transport, or one without a mode, is refused at construction; a transport answering for a different URL is refused.
  - **Store:** mismatched provenance refused with nothing half-stored; raw-SQL update, delete and a forged row (final URL changed, or provenance for a plain source) refused by triggers.

### FULL runs (`run_full_p03.py`)
| Run | Output | Tree | Product run/pass/skip | Status |
|---|---|---|---|---|
| 1 | `WP04_FULL_OUTPUT_run1_SUPERSEDED.txt` (`131df554…`) | before two test additions | 502/501/1 | exit 0, superseded |
| 2 | `WP04_FULL_OUTPUT.txt` (`9a5bbc42…`) | the committed tree | **502/501/1** | **exit 0, the evidence run** |

Lab and specs: lab 102/84/18 and specs 24/24 in both runs. The known-gap check exited 1, as expected.

### Mutation check (`WP04_MUTATION_OUTPUT.txt`, SHA-256 `3490f178…`)
- **49 mutants**, each disabling or weakening one guard:
  - rules: allowlist matching and requirement, outbound check, host check, redirect resolution (fragment, unsupported forms, control characters, authority), status, encoding, content type, empty and oversized body (two boundaries), Content-Length, conflicting headers, header subset, header characters, provenance chain, mode, status and the source match;
  - core fetcher: REPLAY-only, screening of the first URL and of each redirect, redirect limit and loop, transport URL check, final response check, class from the final URL, denial recording and retry, policy check;
  - replay transport: body hash, unique URLs, bounded read, strict keys, call recording, and a network import;
  - store and schema v6: provenance match, project filter, match trigger, write-once triggers.
- **Pass 1:** 46/49. Three survivors:
  - **Path-absolute redirects:** the only test used the host the mutant hard-coded. A test on another host was added. Real gap.
  - **Fetcher policy check:** without it, a missing policy was still refused, but a stray URL denial was recorded. A test now checks that a caller error records no denial and requests nothing. Real gap.
  - **`bool` status check in `Response`:** **equivalent.** `True` and `False` equal 1 and 0, which the 100–599 range check refuses anyway.
- **Pass 2:** **48/49**, the one survivor the equivalent mutant above.

## Deferred, by design
- **Live egress:** a live transport, and any live batch, need owner decision 2 (WP-P04-08). The architecture rule above blocks a network client until then.
- **DNS and IP checks** (resolving a host to a private address) belong to the live transport and come with it.
- **Wiring:** the research workflow calls the fetcher in WP-07; no facade topic or CLI command fetches yet.
- **Reviews:** AI self-review only (C-6).
