# Library Sorter roadmap

[Desktop guide](README.md) · [Storage API v1](docs/storage-api.md) · [Playback checks](PLAYBACK-AUDIT.md)

## Shared storage

The API has its own version and milestones. Desktop and playback version numbers stay independent.

| Milestone | State | Evidence needed |
| --- | --- | --- |
| LIB-API-001 · Shared Berserk Storage API v1 | Implemented for trusted local callers | Persistent pins, availability, duplicate comparison, integrity, dependency holds, capacity, archive and restore previews, scoped metadata receipts. Run [the disposable tests](test_storage_api.py) and the [example](docs/storage-api.md). |
| LIB-API-002 · Native storage validation | Open | Windows 3.10 and 3.14 on disposable folders. Verify a removable drive, drive-letter reassignment, unavailable or ambiguous mounts, junctions, an alternate stream, a replacement with matching metadata, and two concurrent clients. No changes outside the profile. |
| LIB-API-003 · Owner protections and pairing | Planned | Confirm exclusions across moves and restores, including a relocated managed tree. Verify independent profiles, revocation after restart, read scopes and a second application. Keep personal data outside Git. |
| LIB-API-004 · Desktop planner integration | Planned | Teach existing planners and cleanup checks to consult the same holds and exclusions. Recheck permissions, revisions, capacity and destinations before any approved action. Test interrupted jobs, recovery receipts, verified restore and rollback before enabling execution. |

V1 never starts a scan or a transfer. It cannot enforce a dependency hold on existing desktop operations. Treat it as a local integration library until the later checks pass. Keep the existing desktop recovery journal intact.
