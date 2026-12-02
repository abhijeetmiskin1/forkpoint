# External acceptance

The closure audit confirmed a Darwin ARM64 host and local Linux AArch64 Docker daemon. The exact Linux AMD64 image passed under emulation. The recorded GPU probe returned exit 125 because CDI found no GPU vendor. No authorized native Linux x86_64 or NVIDIA T4 execution environment was available. [Closure evidence](../validation/campaign/closure.json)

On an authorized Linux x86_64 T4 host with Docker and NVIDIA Container Toolkit, load the saved archive and run the gates together. For a CPU-only AMD64 host omit the T4 flag and retain the T4 gate as pending.

```sh
docker load -i runs/campaign/forkpoint-amd64.tar.gz
python3.11 -m benchmarks.directive04_deployment --kit "$FORKPOINT_KIT" \
  --image forkpoint:campaign-amd64 --out /tmp/forkpoint-native-t4 \
  --require-native-amd64 --require-t4
```

Retain the generated matrix and deployment JSON. Supplement them with `uname -a`, `lscpu`, `free -b`, Docker host information and `nvidia-smi -q`. Record a timed fresh offline container startup and sample `nvidia-smi` utilization and memory during the matrix. Inference runs on the CPU. Existing deployment evidence contains process RSS, and the official matrices include method timings, timeout validation, replay and ranking results.

The official Docker submission is a Git repository with the root Dockerfile, a latency report covering per-candidate preparation, suggestions, memory and VRAM, and participant-authored `RESEARCH.md` and `SOLUTION.md`. The official example explicitly permits Git installation from the pinned Debian release without a package version. The saved image manifest records every installed package version. The [campaign report](../CAMPAIGN.md) links measured latency and RSS. VRAM is unmeasured until T4 acceptance. The owner must supply the two personal documents, authorize hardware access or run the checks, and submit the repository and latency evidence. The video is optional.
