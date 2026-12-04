# `make doctor` matrix (W1-02)

One row per member. Run `make doctor` in the pinned dev container and paste the output. The
hash is the `uv.lock sha256` line. All rows must show the same hash and
`ALL PINNED PACKAGES MATCH`.

| Member | OS | Python | Container image | `make doctor` result | `uv.lock` sha256 |
|---|---|---|---|---|---|
| Nikhil | Windows 11 host, WSL2 Ubuntu 26.04.1 LTS, Docker 29.9.3 | 3.12.16 (in container) | `saakshya-dev:local`, image id `7a04aaa30722` (local build; no registry digest) | ALL PINNED PACKAGES MATCH (Fri 4 Dec 2026, branch `docs/week1-checkpoints`) | `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e` |
| Hansika | pending | pending | pending | pending, run `make doctor` and paste the output | pending |
| Sathwik | pending | pending | pending | pending, run `make doctor` and paste the output | pending |
| Saket | pending | pending | pending | pending, run `make doctor` and paste the output | pending |
| Rishith | pending | pending | pending | pending, run `make doctor` and paste the output | pending |

Ollama image pinned to 0.40.19, index digest sha256:7e8c7ba3...ee346f4, verified on Docker Hub by Nikhil on 4 Dec 2026 with docker buildx imagetools inspect.
