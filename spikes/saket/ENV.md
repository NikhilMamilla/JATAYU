# ENV: Saket's reference machine (recorded 2026-12-02, inside WSL2 only)

| Item | Value | Source |
|---|---|---|
| OS (inside WSL) | Ubuntu 26.04.1 LTS | `/etc/os-release` |
| Kernel | 6.18.58.1-microsoft-standard-WSL2 | `uname -r` |
| Windows host | WSL2 with Docker Desktop (Docker `Operating System: Docker Desktop`) | `docker info` |
| Docker | 29.9.3 (build 5457199); runtimes: runc, **nvidia**, io.containerd.runc.v2 | `docker --version`, `docker info` |
| CPU | Intel Core 5 320, 6 logical cores | `/proc/cpuinfo`, `nproc` |
| RAM visible to WSL | 7.6 GiB (Docker VM sees 7.58 GiB) | `free -h`, `docker info` |
| Disk free | about 950 GB on `/` (WSL VHD) | `df -h` |
| GPU | **NOT VISIBLE from WSL** (see below) | |
| NVIDIA driver | **not detected in WSL** | `nvidia-smi: command not found` |
| `uv.lock` sha256 | `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e` | `make doctor` |
| Branch | `feat/saket-llm-policy-cam` @ `0409359` (equals `origin/feat/saket-llm-policy-cam`) | git |

## GPU in Docker: result of the Phase A check

Command: `docker run --rm --gpus all ubuntu:24.04 nvidia-smi`

Result: **FAILED.** Exact error:

```
nvidia-container-cli: initialization error: WSL environment detected but no adapters were found
```

What I checked (all from inside WSL, nothing run on Windows):

- `/dev/dxg` exists (the WSL GPU bridge device is present).
- `/usr/lib/wsl/lib/` holds only `libd3d12.so`, `libd3d12core.so`, `libdxcore.so`. The file `libcuda.so.1` and
  `nvidia-smi` that a working NVIDIA-on-WSL setup injects are **missing**. That means the Windows side is not
  exposing an NVIDIA CUDA driver to WSL.
- No `.wslconfig` exists. Docker's `nvidia` runtime IS registered, so the container toolkit part is fine.

Likely causes (to be confirmed by Saket on the Windows side, which this session does not touch):

1. This laptop has no NVIDIA discrete GPU (the CPU is an Intel Core 5 320; many such laptops are Intel-graphics only), or
2. it has one but the Windows NVIDIA driver is missing, too old, or the laptop runs the iGPU only.

Status: `[UNVERIFIED]` GPU-in-Docker. The 90-minute fix window and the section 7.1 fallback (native Ollama on the
host) both still need an NVIDIA GPU, so neither fixes cause 1. See `docs/architecture/llm/STATUS.md` (BLOCKED row)
and the open question in `docs/architecture/llm/WEEK1_REPORT.md`.
