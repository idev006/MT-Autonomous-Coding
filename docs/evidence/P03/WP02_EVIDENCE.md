# P03 evidence — WP-P03-02: MT-CP v1.0 codec (AES-012/013; COM-002, COM-003)

- **Branch:** `phase/P03-walking-skeleton`.
- **Reviewer:** AI self-review (Claude Code). There was no independent human review.
- **Data:** synthetic only.

## What was built (`src/mtac/communication/`, pure: bytes in, typed port objects out)
- **`topics`:** the topic registry and its schemas.
  - **Every topic declares:** message type, authority (never `agent`), required scope, durability (only events can be durable) and a **closed** payload schema.
  - **Schema validator:** a strict JSON-Schema subset (`type`, `additionalProperties`, `required`, `properties`, `pattern`, `minLength`/`maxLength`, `minimum`/`maximum`, `const`, `enum`). Any other keyword is refused when the registry is built, so nothing is silently ignored. A bool is not an integer.
  - **Unregistered topics fail closed**, and there are no wildcards.
  - **Initial topics:** `run.start`, `run.get_status`, `task.started` and `gate.passed`, mirroring `specs/v060/topic-registry.json`. A test keeps the two identical.
- **`codec`:**
  - **Framing:** a 4-byte big-endian length header, then UTF-8 JSON.
    - The **length is checked from the header before the payload is buffered**: zero-length frames and frames over 1 MiB are rejected.
    - The decoder is incremental and its memory is bounded; frames can be split or concatenated in any way.
    - A partial frame at end of stream is rejected.
  - **Body:** strict UTF-8 with no BOM.
    - Nesting depth (≤ 32 plus the envelope) is **pre-scanned without parsing**; 200,000 levels are rejected with no RecursionError.
    - Duplicate keys at any level, NaN/±Infinity, unsafe integers and a non-object top level are rejected.
  - **Envelope:** the exact MT-CP v1.0 field set (unknown or missing fields are rejected); typed fields; scope required per topic; durability matched to the topic; payload validated against the topic schema.
  - **Every rejection** is a `ContractError` with a stable reason code.
  - **Negotiation (COM-003):** the highest version both sides explicitly support, with **no downgrade**.
    - A peer offering only `1.1` is refused (`unsupported_minor_version`); `2.0` is refused (`unsupported_major_version`).
    - Each message must carry exactly the negotiated version, and the topic schema version must match exactly.
    - RESPONSE, ERROR, HEARTBEAT and CONTROL are rejected for now (`message_type_not_supported`); they come with the IPC work.
  - **Mapping to ports:** `to_command(caller)` and `to_query(caller)` take the **caller from the authenticated transport**; the frame's `source` is diagnostic only. `to_event()` is also provided.
  - **Senders validate exactly like receivers.** MTAC cannot emit a frame it would itself reject.

## Findings during the work (fixed)
- **ID errors crashed transports.** A malformed id in a frame raised the domain's `DomainError` instead of `ContractError`, so a transport catching only codec errors would crash rather than reject. The codec boundary now normalizes all rejections, and the test helper requires exactly `ContractError`.
- **Fitness test caught a format string.** A `strftime` format string matched the env-var pattern in the path fitness test. The code now uses `isoformat`.

## Tests (`tests/unit/test_mtcp_codec.py`, 17)
- **COM-002:**
  - the golden frame from MT-CP §2 decodes;
  - 9 malformed bodies never reach the handler;
  - **seeded fuzz:** 3000 corrupted variants (byte flips, truncation, splices, deletions) each either decode or are rejected with `ContractError`, with no other exception;
  - depth bound; header-size checks; split, partial and concatenated frames; envelope strictness (13 cases).
- **COM-003:** negotiation; per-message version; unknown topic; topic schema version; type mismatch; unsupported message types. A **valid proposed-1.1 frame** (checked with `jsonschema` against `specs/v060/envelope.schema.json`) is rejected, not downgraded.
- **Round trips:** command (Thai text in the idempotency key; caller from the transport), query, and event with microseconds. Invalid outgoing frames are refused.
- **Registry and SSOT:** registry rules; **core topics equal `specs/v060/topic-registry.json`**; our validator agrees with `jsonschema` Draft 2020-12 on 44 topic/sample pairs.
- **Layer rules:** `mtac.communication` is added to the inner-layer and purity rules. It may import only stdlib plus `math` and `struct`, and `mtac.domain`/`ports`/`communication`; no clock, filesystem or environment calls.
- **Product suite:** 130 run / 129 pass / 1 skip / 0 fail, exit 0. The skip is the PATH-04 symlink variant.
- **Mutation check** (scratch copy; `docs/evidence/P03/WP02_MUTATION_OUTPUT.txt`): **22/22 killed**. The first attempt aborted when the tool printed a BOM to the cp1252 console (a tool error, not a test result; the source was restored before the print). It was re-run with UTF-8 output.

## Limitations
- No transport yet. The named-pipe IPC with the OS-identity handshake is later work; the P01 lab proved it only as a spike.
- Only the 4 spec topics are registered. WP-03 adds `command.get_receipt`, approvals and others as handlers arrive.
- MT-CP 1.0 is implemented; the 1.1 draft (stream epoch) is not, pending an owner decision (P03_PLAN open item 3).
