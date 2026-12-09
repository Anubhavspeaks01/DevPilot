"""Hardened Docker container manager for isolated repository test execution."""

import contextlib
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings
from app.core.exceptions import AppError, ValidationError
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass(slots=True)
class ContainerExecutionResult:
    """Raw execution result captured from an ephemeral sandbox container."""

    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False
    container_name: str = ""


class DockerManager:
    """Builds and runs ephemeral, non-root, network-disabled Docker test containers."""

    def __init__(self, settings: Settings) -> None:
        self.image = settings.sandbox_image
        self.runtime = settings.sandbox_runtime
        self.timeout_seconds = settings.sandbox_timeout_seconds
        self.memory_limit = settings.sandbox_memory_limit
        self.cpu_limit = settings.sandbox_cpu_limit
        self.workspace_root = Path(settings.workspace_root).resolve()

    def is_docker_available(self) -> bool:
        """Return True if the Docker daemon responds to `docker info`."""
        try:
            proc = subprocess.run(
                ["docker", "info", "--format", "{{.ServerVersion}}"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            return proc.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    def build_run_command(
        self,
        workspace_path: Path,
        command: list[str],
        *,
        container_name: str,
        network_disabled: bool = True,
    ) -> list[str]:
        """Construct a hardened `docker run` invocation with strict isolation flags."""
        resolved_workspace = workspace_path.resolve()
        if not resolved_workspace.is_dir():
            raise ValidationError(f"Workspace path does not exist: {workspace_path}")
        if not command:
            raise ValidationError("Sandbox execution command must not be empty")

        cmd: list[str] = [
            "docker",
            "run",
            "--rm",
            "--name",
            container_name,
            "--user",
            "10001:10001",
            "--cpus",
            str(self.cpu_limit),
            "--memory",
            self.memory_limit,
            "--memory-swap",
            self.memory_limit,
            "--pids-limit",
            "128",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges:true",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,noexec,nosuid,size=128m",
            "-e",
            "PYTHONDONTWRITEBYTECODE=1",
            "-e",
            "HOME=/tmp",
            "-w",
            "/workspace",
            "-v",
            f"{resolved_workspace}:/workspace:rw",
        ]

        if network_disabled:
            cmd.extend(["--network", "none"])

        if self.runtime:
            cmd.extend(["--runtime", self.runtime])

        cmd.append(self.image)
        cmd.extend(command)
        return cmd

    def _force_remove_container(self, container_name: str) -> None:
        """Ensure timed-out containers are terminated and removed."""
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run(
                ["docker", "rm", "-f", container_name],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )

    def run_in_container(
        self,
        workspace_path: Path,
        command: list[str],
        *,
        timeout_seconds: int | None = None,
    ) -> ContainerExecutionResult:
        """Execute a command inside an isolated Docker container (never on the host)."""
        if not self.is_docker_available():
            raise AppError(
                "Docker daemon is unavailable. Refusing to run untrusted repository code on host.",
                code="docker_unavailable",
                status_code=503,
            )

        container_name = f"devpilot-sbx-{uuid.uuid4().hex[:12]}"
        effective_timeout = timeout_seconds or self.timeout_seconds
        docker_cmd = self.build_run_command(
            workspace_path,
            command,
            container_name=container_name,
            network_disabled=True,
        )

        logger.info(
            "sandbox_container_starting",
            container_name=container_name,
            image=self.image,
            timeout_seconds=effective_timeout,
        )

        try:
            proc = subprocess.run(
                docker_cmd,
                capture_output=True,
                text=True,
                timeout=effective_timeout,
                check=False,
            )
            return ContainerExecutionResult(
                exit_code=proc.returncode,
                stdout=proc.stdout,
                stderr=proc.stderr,
                timed_out=False,
                container_name=container_name,
            )
        except subprocess.TimeoutExpired as exc:
            self._force_remove_container(container_name)
            stdout = (
                exc.stdout.decode("utf-8", errors="replace")
                if isinstance(exc.stdout, bytes)
                else (exc.stdout or "")
            )
            stderr = (
                exc.stderr.decode("utf-8", errors="replace")
                if isinstance(exc.stderr, bytes)
                else (exc.stderr or "")
            )
            logger.warning(
                "sandbox_container_timed_out",
                container_name=container_name,
                timeout_seconds=effective_timeout,
            )
            return ContainerExecutionResult(
                exit_code=124,
                stdout=stdout,
                stderr=f"{stderr}\nExecution timed out after {effective_timeout}s.".strip(),
                timed_out=True,
                container_name=container_name,
            )
