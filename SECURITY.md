# Local data and security

Lumen is intended for a personally controlled Windows PC and a trusted Quest 3. Keep your devices locked, patched and disconnected from untrusted debugging hosts. Revoke USB debugging authorization on computers you stop using. Use a separate Windows account for each student.

## What crosses the cable

When you pair, Lumen sends the current reading and future readings you open or save during that session. The desktop receives the title, reading ID and page text. Questions include selected text and a limited amount of recent chat. The headset sends a short teaching instruction when a plan is active. Card schedules and raw ratings stay on the headset. The built-in scan workflow sends corrected text. A separate optional photo workflow copies a user-selected image to the Quest.

Both desktop services bind to loopback. The launcher generates a temporary pairing code and a separate random key for the local model. Neither goes into launcher command arguments. An administrator or a process with sufficient local access can inspect process memory or environment variables. Loopback HTTP over ADB assumes trusted devices. Do not forward the ports to a network.

The service checks the bearer credential, blocks requests with browser origins and rejects ambiguous, compressed or oversized bodies. These safeguards do not protect a compromised account. Use the official runtime installer and trusted model files. The installed tutor does not provide a command shell, web search or an interpreter to the model.

## Math tools and model training

The PC holds recognized math drafts in memory before sending a reply. The time-limited SymPy worker builds a restricted expression tree from allowed tokens. Lean receives a generated theorem and fixed proof tactics. The checker runs the pinned compiler in a temporary folder and inspects the proof dependencies. Avoid pointing LUMEN_LEAN at an untrusted executable. Neither tool runs student or tutor source code. These limits reduce risk and do not provide an operating system sandbox.

Checks apply to the interpreted problem. A transcription error, ambiguous notation or a misleading explanation may still produce an incorrect lesson. A model review uses the same local weights and can repeat the same mistake. The reader displays ordinary text, so model-written claims can resemble a check label. Recheck consequential results independently.

The bundled adapter trainer uses the supplied synthetic question bank. It reads no personal archive, recordings or chat. Keep feature caches, custom training files and downloaded adapters private. The public integration tests use synthetic examples and create only experimental adapters and metrics. The standard launcher does not activate them.

## What persists

- The Quest stores readings, flashcards, progress, plans and recent chat in app storage. Android backup is disabled for the reader. Protect physical access to the headset.
- On Windows, the first launch creates the SQLite archive and protects titles and page text using user-scoped DPAPI. It migrates older plaintext fields in a transaction and rolls back on failure. An earlier launcher cannot write plaintext title or page fields into the migrated vault. Return to the original Windows profile if the archive cannot be opened. Make a protected backup before upgrading or changing accounts.
- IDs, timestamps, page numbers and approximate sizes remain visible. Earlier backups, disk snapshots, other processes running as the same user and compromised devices remain risks. On Linux and macOS the archive is plaintext with owner-only file permissions.
- Deleting a reading while connected requests deletion on the PC. Check the receipt. An offline deletion only removes the headset copy. Copies, exports, diagnostic reports and backups require separate cleanup.
- Text exports are plaintext. The optional glasses app saves to a chosen location, which can be a cloud provider. The photo transfer strips supported metadata before copying to shared Downloads. Visible text, faces and identifying details can remain in the image. Delete copies on all devices when finished.

## Safe study and reporting

Readings and model outputs can contain misleading instructions. Check all signs, units, citations and assumptions. Inspect suggested code before running it. The model has modified refusal behavior. Do not use the tutor as an authority for safety-critical decisions.

Report suspected security problems privately to the maintainer, using GitHub private vulnerability reporting if available. Avoid public uploads of logs, real homework, identity information, pairing codes, vault files or signing keys. Describe a reproducible issue with synthetic data.
