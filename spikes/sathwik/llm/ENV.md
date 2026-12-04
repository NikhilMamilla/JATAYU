# GPU spike environment (Sathwik's laptop)

Recorded 3 Dec 2026 from the WSL terminal. All values are as printed by the commands named.

| Item | Value | Command |
|---|---|---|
| Windows | Microsoft Windows [Version 10.0.26300.10075] | `cmd.exe /c ver` |
| WSL | WSL 3.0.5.0, kernel 6.18.58.1-microsoft-standard-WSL2 | `wsl.exe --version`, `uname -r` |
| Distro | Ubuntu 26.04.1 LTS | `/etc/os-release` |
| CPU | 11th Gen Intel(R) Core(TM) i7-11800H @ 2.30GHz, 16 logical CPUs visible in WSL | `/proc/cpuinfo`, `nproc` |
| RAM visible in WSL | 7.6 GiB total; swap 2.0 GiB | `free -h` |
| GPU | NVIDIA GeForce RTX 3050 Ti Laptop GPU, compute capability 8.6 | `nvidia-smi --query-gpu=name,...`; Ollama log |
| VRAM | 4096 MiB total; 3289 MiB free when Ollama loads a model (the rest is held by Windows) | `nvidia-smi`; Ollama log `CUDA0 ... (4095 MiB, 3289 MiB free)` |
| NVIDIA driver | 566.07 (Windows driver, seen through WSL), CUDA 12.7; nvidia-smi 565.65 | `nvidia-smi` |
| Docker | Docker Desktop 4.100.1 (247138), engine 29.9.3 (linux/amd64), Compose v5.7.1; runtimes include `nvidia` | `docker version`, `docker info` |

No driver was installed inside WSL.

## GPU visible to Docker: YES

`docker run --rm --gpus all ubuntu:24.04 nvidia-smi` printed the GPU table:

```
| NVIDIA-SMI 565.65                 Driver Version: 566.07         CUDA Version: 12.7     |
|   0  NVIDIA GeForce RTX 3050 ...    On  |   00000000:01:00.0 Off |                  N/A |
| N/A   49C    P8              3W /   35W |      13MiB /   4096MiB |      0%      Default |
```

## The limit that matters

4 GiB of VRAM, 3289 MiB of it free, and Ollama keeps a 1024 MiB free-memory target. Neither
chosen model fits on the GPU in full: see GPU_RESULTS.md S1 (small 25/37 layers on the GPU,
large 12/29). This laptop is a weak reference machine for the 7-8B model.
