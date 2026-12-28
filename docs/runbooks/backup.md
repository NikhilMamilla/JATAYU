# Runbook: back up and restore

Status: WORKING. Tried with `tests/store/test_backup.py`. Run every command in the Ubuntu terminal, in the repository. The app can keep running while you make a backup.

**A backup on the same laptop is not disaster recovery.** If the laptop is lost or its disk breaks, that copy is lost too. Copy the folder to another place that only the right people can open.

## 1. Find the paths

The live demo writes them into `data/demo-live.state`:

```bash
grep -E '^(db|originals)=' data/demo-live.state
```

For your own store they are the values of `SAAKSHYA_DB_PATH` and `SAAKSHYA_ORIGINALS_DIR`.

## 2. Make a backup

```bash
docker compose -f docker/docker-compose.yml run --rm --no-deps dev python scripts/backup.py backup \
  --db data/demo-live-STAMP.db --originals data/demo-live-STAMP-originals --out data/backup-1
```

`--out` must not exist yet: nothing is ever written over. The folder then holds `saakshya.db`, `originals/` and `manifest.json` (the SHA-256 of each file, the time, and the checkpoint of the audit trail). Only its owner can open it.

## 3. Restore to a new place

```bash
docker compose -f docker/docker-compose.yml run --rm --no-deps dev python scripts/backup.py restore \
  --from data/backup-1 --db data/restored.db --originals data/restored-originals
```

Both new paths must not exist yet. The command compares each file with the manifest, before and after copying. Then it checks the database, the audit trail and the checkpoint. If something does not fit, it removes its own copies and says what is wrong.

| Exit code | Meaning |
|---|---|
| 0 | everything fits |
| 1 | the backup is damaged; do not use it |
| 2 | a path is missing or already used |

## 4. Look at the restored copy

Stop the app first, then start the API on the copy (see section 7b of [SETUP.md](../setup/SETUP.md)):

```bash
docker compose -f docker/docker-compose.yml run --rm --use-aliases --service-ports \
  -e SAAKSHYA_SERVICES=store -e SAAKSHYA_DB_PATH=data/restored.db \
  -e SAAKSHYA_ORIGINALS_DIR=/workspace/data/restored-originals api
```

The passwords are the ones of the old database. Sign in, open a case and one page of a document.

## What it does not do

- It does not run by itself. Somebody has to start it. (PLANNED: a time table.)
- The folder is not encrypted. It holds customer papers, addresses and the password hashes, so treat it like the live database.
- The manifest finds damage. It does not stop a person who changes a file and the manifest together. For that, keep the checkpoint in another place: `scripts/audit_checkpoint.py export`.
- The sample papers of the demo page "Try to fool us" and the mail settings file are not in the backup.
