# Berserk Storage API v1

[Roadmap](../ROADMAP.md) · [Python interface](../storage_api.py) · [Filesystem checks](../storage_files.py) · [Tests](../test_storage_api.py)

Use this local Python library to reference a recording across tools. A trusted owner selects folders, assigns the client and controls permissions. Clients can check a reference without receiving a real path. No Qt, network, plug-in discovery, account or background service is involved.

## Try a disposable handoff

From the repository root, run `python -B -m unittest test_storage_api` using Python 3.10 or later. The following example runs as Python in the same directory.

```python
from pathlib import Path
from tempfile import TemporaryDirectory
from storage_api import AssetRef, StorageAPI

with TemporaryDirectory(dir=Path.home()) as temp:
    base = Path(temp).resolve()
    profile, media, archive = (base / name for name in ("private", "media", "archive"))
    for folder in (profile, media, archive):
        folder.mkdir()
    (media / "sample.mov").write_bytes(b"synthetic fixture")

    # In this isolated fixture there are no managed stores.
    options = dict(profile=profile, roots={"media": media, "archive": archive},
                   protected_roots=[])
    owner = StorageAPI(**options, client="intake",
                       authorize=lambda c, op, pin: c == "intake")
    original = owner.register_asset("media", "sample.mov", role="source")
    shared = original.to_dict()

    def permit(client, operation, pin):
        return client == "viewer" and operation == "resolve_asset" and pin == original

    reader = StorageAPI(**options, client="viewer", authorize=permit)
    ref = AssetRef.from_dict(shared)
    assert reader.resolve_asset(ref) == "available"
    print(reader.read_asset(ref).decode())
    assert owner.verify_integrity(original)
    print(owner.request_archive(original, "archive")["status"])
    assert not (archive / "sample.mov").exists()
```

## Owner setup

Create an existing private local profile outside all media and protected trees. Keep its contents outside Git and synced folders. Construction initializes `storage-api-v1.sqlite3` in that directory. It never uses the desktop Reports folder by default. Use a separate disposable profile for each unrelated test. Only one owner should administer a given inventory and its folder aliases. All clients resolve through the same trusted host configuration.

- Supply `roots` as a small map of logical names to absolute local folders beneath a drive root. Every configured folder is in scope for permitted operations. For narrower grants, bind a different subset. Never expose a whole disk or let a caller select a profile, policy, client identity or unrestricted folder.
- Supply a complete `protected_roots` list. Include every managed data store. An empty list asserts that there are none. A configured folder overlapping a protected path in either direction is blocked. Select a disjoint sibling. Rebuild trusted configuration before use when exclusions change. V1 cannot discover relocated managed stores automatically.
- Use standard relative filenames with forward slashes, such as `day1/A.mov`. No absolute paths, alternate streams, traversal, reserved device names, backslashes or empty components. File links, reparse points, cloud placeholders, multiple hard links and nonregular files are refused. Use operator-controlled directories. This code is unsuitable for directories an adversarial process could swap during access.
- The host supplies a fresh `authorize(client, operation, ref)` decision. Only literal `True` permits access. Exceptions and missing grants deny. Operation names match methods, except that `read_asset` uses `resolve_asset`. Root requests and initial registration have no pin. For registration the host approves the selected folder and filename before calling. Only the registering client may replace or relink its record. Do not give a reader a registration grant.
- This is a trusted in-process interface. Do not expose Python objects or the database to untrusted clients. There is no user authentication, remote transport or permission to open a file via a status response. Pass only approved response fields across application boundaries. Keep OS errors and database diagnostics local.

## Calls and outcomes

| Call | Behavior |
| --- | --- |
| `register_asset(root, name, role=...)` | Read one selected file and record its SHA-256, volume, folder identity and file stamp. Repeating an unchanged selection for the same client and role returns the same pin. Another role gets its own ID. |
| `register_asset(..., previous=pin)` | After explicit review, accept changed bytes at the same location. Require the current pin. Preserve the ID and issue a new revision. Old pins go stale. |
| `relink_asset(pin, root, name)` | After an operator-verified move or restore, compare the replacement bytes with the registered digest. Keep the same pin if they match. No search or file write. |
| `resolve_asset(pin)` | Check current availability by metadata. States include available, stale, changed, protected, missing and offline. Use integrity verification before relying on the contents. |
| `read_asset(pin)` | Return a closed UTF-8 JSON response as bytes. No paths, hashes or grants. An unregistered content change raises instead of inventing a new revision. |
| `verify_integrity(pin)` | Stream and verify the selected recording. Return true on success. An error means the check did not pass. |
| `check_duplicate(a, b)` | Verify both selected recordings and compare content. Equality does not authorize cleanup or remove intentional variants. No full-drive hashing. |
| `register_dependency(pin, label)` / `release_dependency(pin, label)` | Idempotent hold for this client and label. A hold follows its asset across revisions and blocks API archive previews for the same registered file identity. Other clients cannot release it. |
| `get_storage_status(root)` | Return root alias, total bytes and free bytes for the selected online folder's volume. |
| `request_storage(root, required, reserve=0)` | Check whether the requested byte count fits after the free-space margin. No reservation or directory creation. |
| `request_archive(pin, archive_root, reserve=0)` | Check origin integrity, holds, target absence and capacity. Propose a mirror copy under the same relative name. |
| `request_restore(pin, archive_root, reserve=0)` | Require a verified mirror matching the registered digest and an absent original at the bound online root. Refuse overwrite. |
| `get_operation_history(pin, limit=50)` | Return up to 200 newest metadata receipts for this client and asset. Fields are number, action, revision and recorded_ns. Changes and receipts commit together. Reads, previews and idempotent retries do not add receipts. |

Archive and restore return `review_required` or `insufficient_space` and a capacity summary. A preview grants no execution rights and reserves no space. No job is queued. Revalidate with the owning application before a transfer. Offload speed and separate physical backup devices are outside this check. Use a worker for large-file operations. V1 hashes synchronously.

## Compatibility and recovery

`AssetRef.to_dict()` produces exactly `schema` (`berserk.hub.reference/v1`), `owner` (`library-sorter`), `record_type` (`asset`), `namespace` (canonical UUIDv4), `stable_id` and `revision`. Opaque identifiers use 1–96 ASCII letters, digits, underscores or hyphens, starting with a letter or digit. Parse a trusted decoded dictionary with `AssetRef.from_dict()`. Reject duplicate JSON keys before decoding external messages. Compare the complete pin, including namespace and revision. Never repin automatically.

The availability reply contains exactly `schema` (`berserk.library-sorter.asset/v1`), `asset` (a reference) and `status`. Only an available reply can report a newer authorized revision. Missing, protected and offline echo the supplied pin. Reject unsupported schemas. A denied reader receives `PermissionError`. Invalid references, mismatches and unsafe targets raise `StorageError`. Treat I/O or SQLite errors as unavailable and discard old results.

Keep existing aliases mapped to the same drive-relative roots. After a drive-letter change, supply the rebound trusted folders and recheck volume and directory identities. Keep a verified backup of the private catalog while all clients are stopped. Restore it only for the same inventory lineage. Start an independent inventory with a fresh profile. Metadata receipts are separate from desktop transfer receipts. This release does not migrate existing data or add desktop cleanup protections. To roll back, stop the integration, preserve its profile and return to the prior checkout.
