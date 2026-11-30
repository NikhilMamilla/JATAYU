# ADR 0002: Pin base images by digest

Status: accepted (30 Nov 2026)

Decision D15 requires every developer and CI runner to build from byte-identical base images, not just
a shared tag (a tag can be repointed upstream). We pin both the dev image and the web image by digest.

## Images pinned

- `python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64`
  (`docker/Dockerfile.dev`), pulled 2026-11-30.
- `node:26-bookworm-slim@sha256:0042e17d232a87a2cd485be1da7900fca4d10a4ad11b29e9285da1d2e54798c9`
  (`docker/Dockerfile.web`), pulled 2026-11-30.

## How to update

Only Nikhil updates these digests, and only through a PR that also reruns `make check` (both images
rebuild and the lockfile/import-linter/test gates stay green). To get a fresh digest:

```
docker pull <image>:<tag>
docker inspect --format='{{index .RepoDigests 0}}' <image>:<tag>
```
