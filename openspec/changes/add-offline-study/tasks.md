# Tasks

## 1. Server support

- [ ] 1.1 Accept client-generated UUIDv7 ids on attempts, resets and positions, and ignore repeats; verify that sending the same batch twice records it once
- [ ] 1.2 Apply queued actions in time order, clamping future timestamps; verify the reset-then-answer ordering with an API test

## 2. On-device content

- [ ] 2.1 Add the content cache with recent-and-pinned retention and LRU eviction; verify with a browser test in offline mode
- [ ] 2.2 Add "keep offline" pinning on the lesson home; verify that a pinned lesson opens offline after other lessons evict it from the recent list

## 3. Outbox

- [ ] 3.1 Route every answer, reset and position through the IndexedDB outbox; verify online behavior is unchanged with the existing browser tests
- [ ] 3.2 Add the sync triggers and Background Sync where supported; verify with a browser test that answers offline, reconnects, and checks the server records each attempt once
- [ ] 3.3 Add the interrupted-sync test that drops the network partway through draining; verify no duplicates and no losses

## 4. Indicators and safety

- [ ] 4.1 Add the offline marker and unsent count to the drawer and lesson home; verify the card screen is unchanged
- [ ] 4.2 Request persistent storage and show the loss warning when refused; verify with a browser test that stubs the refusal

## 5. Gate

- [ ] 5.1 Study a lesson in airplane mode on a phone, then reconnect; verify the M5 gate: every answer appears on the server and on a second device
