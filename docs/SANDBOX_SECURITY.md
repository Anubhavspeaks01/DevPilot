# DevPilot Sandbox Security & Production Isolation

## 1. MVP Isolation Controls (`docker/sandbox.Dockerfile` & `backend/sandbox/docker_manager.py`)
Every repository test run launches an ephemeral container with:
- **Non-root execution**: `--user 10001:10001` matching `USER sandbox` in `docker/sandbox.Dockerfile`.
- **Network disabled**: `--network none` prevents SSRF, data exfiltration, or downloading unvetted payloads.
- **No Docker socket**: `/var/run/docker.sock` is never mounted into any execution container.
- **Privilege & capability stripping**: `--cap-drop=ALL` and `--security-opt=no-new-privileges:true`.
- **Read-only root filesystem**: `--read-only` with an ephemeral non-executable `/tmp` (`--tmpfs /tmp:rw,noexec,nosuid,size=128m`) and only the task workspace mounted at `/workspace`.
- **Resource & time bounds**: `--cpus`, `--memory`, `--memory-swap`, `--pids-limit 128`, plus a strict wall-clock timeout that forcefully removes timed-out containers (`docker rm -f`).
- **Fail-closed behavior**: If the Docker daemon is unreachable, `DockerManager` raises `docker_unavailable` and refuses to execute untrusted code on the backend or worker host.

## 2. Production Hardening: gVisor & Firecracker
Standard Linux namespaces (`runc`) share the host kernel. For multi-tenant production workloads running arbitrary public repositories, upgrade the container runtime:

### Option A: gVisor (`runsc`)
gVisor intercepts container syscalls in a user-space Go kernel, drastically reducing host kernel attack surface while staying compatible with Docker flags.
1. Install `runsc` on the worker host and register it in `/etc/docker/daemon.json`.
2. Set `SANDBOX_RUNTIME=runsc` in `.env`. `DockerManager` automatically appends `--runtime runsc`.

### Option B: Firecracker MicroVMs (Kata Containers / AWS Nitro)
Firecracker provides hardware-virtualized KVM isolation with dedicated guest kernels per execution (~125ms boot time):
- Configure Kata Containers with the Firecracker hypervisor (`kata-fc`) as a Docker/containerd runtime, or dispatch sandbox jobs to ephemeral Firecracker microVMs over a minimal vsock runner.
- Set `SANDBOX_RUNTIME=kata-fc` when using Kata + Firecracker.
