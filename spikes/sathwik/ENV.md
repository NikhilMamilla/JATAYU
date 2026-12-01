# Sathwik's machine (recorded Tue 1 Dec 2026)

| Item | Value |
|---|---|
| OS | Windows 11 Home Single Language 10.0.26300 (build 26300); project runs in WSL2 Ubuntu |
| WSL | 3.0.5.0, kernel 6.18.58.1-1 |
| RAM | 15.7 GB |
| CPU | Intel Core i7-11800H @ 2.30 GHz, 8 cores / 16 threads |
| GPU | NVIDIA GeForce RTX 3050 Ti Laptop GPU, **4096 MiB VRAM** (plus Intel UHD integrated) |
| NVIDIA driver | 566.07 (Windows), CUDA 12.7 reported by `nvidia-smi` |
| Docker | client 29.9.3 / server 29.9.3 (Docker Desktop, WSL2 engine) |
| Docker disk image | `D:\Docker\DockerDesktopWSL\disk\docker_data.vhdx` (moved off C: on 1 Dec, C: was full) |
| Free disk (1 Dec) | C: about 12 GB, D: about 210 GB |

## Docker GPU test
Command: `docker run --rm --gpus all ubuntu:24.04 nvidia-smi`
Result (1 Dec 2026, 08:41 UTC): **works**. The container sees `NVIDIA GeForce RTX 3050 Ti Laptop GPU`, 4096 MiB, driver 566.07, CUDA 12.7.

## Notes for Week 3 (LLM benchmarks, backup for Saket)
- 4 GB VRAM is small. Models that fit fully in VRAM are roughly up to 3-4B parameters at 4-bit quantisation; larger models will partly offload to CPU and run much slower. Benchmark numbers from this machine are therefore not comparable to Saket's for speed, only for output quality/consistency.
- C: has little free space. Keep Docker data on D: (done) and keep Ollama model storage off C: when it is set up.
