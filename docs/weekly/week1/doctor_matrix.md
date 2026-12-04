# `make doctor` matrix (W1-02)

One row per member, filled from each member's own `make doctor` output (Fri 4 Dec 2026). The
hash is the `uv.lock sha256` line. All rows must show the same hash and
`ALL PINNED PACKAGES MATCH`.

| Member | OS | Python | Container image | `make doctor` result | `uv.lock` sha256 |
|---|---|---|---|---|---|
| Nikhil | Windows 11 host, WSL2 Ubuntu 26.04.1 LTS, Docker 29.9.3 | 3.12.16 (in container) | `saakshya-dev:local`, image id `7a04aaa30722` (local build; no registry digest) | ALL PINNED PACKAGES MATCH (Fri 4 Dec 2026, branch `docs/week1-checkpoints`) | `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e` |
| Hansika | Windows host (version not checked), WSL2 Ubuntu 26.04.1 LTS, Docker 29.10.1 | 3.12.16 (in container) | `saakshya-dev:local`, image id `49ca7974a43d` (local build; no registry digest) | ALL PINNED PACKAGES MATCH (Fri 4 Dec 2026, branch `feat/hansika-ingestion`) | `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e` |
| Sathwik | Windows 11 Home Single Language, WSL2 Ubuntu 26.04.1 LTS, Docker 29.9.3 | 3.12.16 (in container) | `saakshya-dev:local`, image id `fc8721eec69e` (local build; no registry digest) | ALL PINNED PACKAGES MATCH (Fri 4 Dec 2026, branch `docs/sathwik-week1-resync`, integration `e2ff7d2`) | `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e` |
| Saket | Windows host (version not checked), WSL2 Ubuntu 26.04.1 LTS, Docker 29.9.3 | 3.12.16 (in container) | `saakshya-dev:local`, image id `22c945101ec4` (local build; no registry digest) | ALL PINNED PACKAGES MATCH (Fri 4 Dec 2026, branch `docs/saket-answers-4dec`, after a local merge of integration `f1e5c15`) | `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e` |
| Rishith | Windows 11 Home (10.0.26300), WSL2 Ubuntu 26.04.1 LTS, Docker 29.10.1 | 3.12.16 (in container) | `saakshya-dev:local`, image id `d8bb43f11158` (local build; no registry digest) | ALL PINNED PACKAGES MATCH (Fri 4 Dec 2026, branch `feat/rishith-week1-resync`, integration `e2ff7d2`) | `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e` |

**Result.** Five of five rows show the same `uv.lock` sha256 and ALL PINNED PACKAGES MATCH, and
Python 3.12.16 in every container. Docker server versions differ (29.9.3 and 29.10.1) and image ids
differ because each machine builds `saakshya-dev:local` itself; the lock hash and the package match
are what the matrix checks, so neither difference is a failure.

Notes:
- Saket's and Sathwik's machines print a Docker orphan-container warning (`docker-ollama-1`, left
  over from their Ollama and GPU spikes); it does not affect the result.
- Hansika's and Saket's Windows version was not verified from inside WSL.

Ollama image pinned to 0.40.19, index digest sha256:7e8c7ba3...ee346f4, verified on Docker Hub by Nikhil on 4 Dec 2026 with docker buildx imagetools inspect.
