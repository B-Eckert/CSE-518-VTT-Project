# Release status · v0.3 implementation

**Runnable local build. MVP sign-off remains open.** The server, seeded campaign, browser client and source are included. This environment ran 38 Python rules, data and HTTP tests and three JavaScript input and importer tests successfully. Chromium browser integration could not launch. The runner is installed, but its browser executable is missing. The managed preview relay is also unavailable. Live Imgur delivery was not verified here.

## Evidence

- `tests/test_data.py` checks record provenance, all twelve class progressions at representative levels, racial choices, feature grants, manual overrides, slot preservation and monster imports.
- `tests/test_builder_http.py` builds, previews, updates and imports records through the authenticated service using a DM and two players.
- `tests/test_encounter.py` exercises fixed dice, defenses, death saves, configurable areas, authorization, conditions, initiative and private chat.
- `tests/test_transactions.py` exercises concurrent retries, rollback, protected images, private whispers, timeout continuation, server-confirmed area membership, trigger undo, and the complete server-side encounter walkthrough.
- `tests/gestures.test.mjs` tests the targeting and click recognizers used by the map. `tests/test_browser.py` drives actual browser controls with Playwright and independent sessions.
- `docs/test-results.txt` contains the recorded runner output. `docs/benchmark.json` records 60 durable move acknowledgments with 100 tokens, a 2048-pixel-wide map, a DM and six polling player clients. This measures loopback HTTP latency. Browser frame rate and physical LAN latency remain unmeasured.
- `README.md` contains the setup, controls, demo walkthrough, backup procedure and test commands. The bundled encounter, portraits, prop and handout are original artwork.

## Acceptance traceability

“Verified” describes the listed scope of the automated check. The release gate additionally requires browser evidence where the handoff specifies visible UI behavior.

| ID | Requirement and verification | Remaining release action |
| --- | --- | --- |
| A01 | MAP-01, TOK-01. Placement, group movement, resizing, actor linkage and persistence exercised through authoritative commands and HTTP. | Exercise gestures, reload and second-tab rendering in Chromium. |
| A02 | TGT-01. Replace, toggle, clear and per-user/per-scene persistence verified. | Run hover and typing-suppression browser scenario. |
| A03 | ACT-01, SPL-01. PC creation, NPC cloning, custom and imported features, actor-specific spell settings and independent HP verified. | Check full sheet and compact NPC presentation in browsers. |
| A04 | COM-01. Exact AC tie, misses, natural 1, natural 20 and doubled dice with a single flat bonus verified. | Server case passed. |
| A05 | COM-03. Eleven damage against resistance and three temporary HP leaves eighteen HP as required. | Server case passed. |
| A06 | COM-02. Independent saves at 15 and 14 share the 21-point base damage roll. | Server case passed. |
| A07 | COM-02. Zero damage on success, failed-save condition, immunity and natural 20 below DC verified. | Server case passed. |
| A08 | AOE-01. Radius, calibration, positive overlap, tangent exclusion and large footprints verified. | Geometry cases passed. |
| A09 | AOE-01. Rotated cone/line/cube and player-redacted preview membership verified. Preview leaves HP unchanged. | Exercise visual rotation, highlights and Escape in a browser. |
| A10 | SYS-01. Concurrent identical commands yield one damage result and deduction. Undo and refreshed state verified. | Server case passed. |
| A11 | SYS-01, ART-01. Ownership, hidden entities, protected image reads, formula grammar, byte limits and image decoding verified. | Review authorization again before any internet-facing deployment. |
| A12 | SYS-01. Missing targets, stale revision, unavailable feature/token, multiple single-attack targets and insufficient resources reject. | Server cases passed. |
| A13 | TOK-01. Actual single/double/Shift-double/drag-cancellation recognizer tested. Token and sheet permissions checked separately. | Verify native pointer events with the Playwright suite. |
| A14 | BLD-01. Standard racial increases, HP, required choices, proficiencies and stable grants verified. | Run the guided dialog in Chromium. |
| A15 | BLD-01. Subclass, ASI, resource and manual-feature preservation verified. The level-up regression uses a test-only fighter. | Verify level-up preview and confirmation visually. |
| A16 | SPL-01. Two-component fire/cold spell, radius, cone, fixed DC and zero-on-save verified. | Exercise editor, placement and confirmation visually. |
| A17 | ART-01. PNG/JPEG/WebP decoding, safe rejection, persisted private images and single-image page normalization verified with fixtures. | Verify direct and single-image Imgur links against the live service and inspect browser previews. |
| A18 | BLD-01. Catalog metadata and edition checked, all 334 monster imports validated. Source revision, PDF digest, license and changes recorded. | Data cases passed. |
| A19 | TOK-02. HUD mutations, authorized HP, conditions, linked state, redaction and click recognition tested. | Verify icon labels, HP bars and two-tab refresh visually. |
| A20 | MAP-02. Object transforms, stacking data, lock, GM-layer isolation and public transfer exercised. | Exercise drag, reorder and reveal controls in a browser. |
| A21 | ENC-01. Server order, roll/edit/tie control, mid-encounter add, round advance and saved state tested. | Verify multi-client turn rendering and reverse/reconcile through the UI. |
| A22 | COM-04. Normal and special death rolls, stability, death, healing reset, critical damage at zero, massive damage and NPC policy tested. | Rules cases passed. |
| A23 | COM-05. A post-hit reaction changes AC, rechecks the hit and deducts one use. | Verify the receiving player's prompt visually. |
| A24 | COM-05. Server deadline, saved prompt, late response rejection and deduplicated resolution tested. | Verify the reconnecting client’s prompt and countdown deadline in a browser. |
| A25 | AOE-02. Placement without damage, swept crossing, shared turn cap and default template movement behavior tested. | Verify persistent overlay and trigger cards visually. |
| A26 | AOE-03. Distance, following origin, explicit elapsed-time expiry, retry, slot expenditure and ledger undo tested. | Verify UI controls and round expiry in a live table. |
| A27 | DICE-01. Constants, dice, parentheses and keep-high/low use bounded server grammar. Attack, save, damage, initiative and death rolls post to chat. | Verify browser cards, composer and roll controls. |
| A28 | CHAT-01. Private player-to-player messages exclude the DM; self rolls, history, invalid expressions and markup rejection tested. | Verify multiple browsers receiving live updates. |
| A29 | JRN-01. Ownership, sharing, revocation, protected asset download, push and private notes verified through HTTP. | Verify pushed viewer, inline images and live Imgur import end to end. |
| A30 | SYS-01. DM and two player sessions complete builder → placement → initiative → persistent cast → save → reaction → death save → chat → handout → undo → signed export/restore. | Repeat through native browser controls and record visual evidence. |

## Manual adjudication and known limits

- The compendium includes full source descriptions. Automation covers selected mechanics. Check descriptions for secondary spell effects, situational advantage, cover, target restrictions, concentration checks, class-specific recharge and other exceptions.
- The feature editor exposes JSON for advanced sheet fields, trigger-specific policies and passive modifiers. Contextual or unsupported modifiers remain manual. Single-class advancement uses the guided builder. Multiclass progression and custom backgrounds can be recorded on the sheet.
- Pending reaction deadlines reconcile when a client next polls or sends a command. Campaign narrative time advances only by a DM action or encounter rounds. Time-based recovery after stabilization is adjudicated manually.
- Actor-linked HP, effects, edits and resource costs persist. Owners may edit their permitted character fields, including custom features; this is a cooperative tabletop with DM oversight. The server does not enforce all 2014 action economy.
- Asset imports accept a direct Imgur image or a simple single-image ID and a supported raster response. Albums, gallery pages, animated images and unsupported formats reject. Imgur availability and rate limiting depend on the provider.
- World commands use revision checks. A changed table can require a fresh preview or confirmation. Undo retains a bounded history. Campaign JSON restores to the same signed campaign. A host-level SQLite backup supports full disaster recovery.
- Desktop keyboard controls have automated unit coverage. Complete Chromium, Firefox and Edge interaction passes, keyboard accessibility inspection, pan/zoom frame-rate measurement and a physical LAN benchmark remain open.
