"""Guarded image routes for Codex and Antigravity workers."""

import hashlib
import json
import os
import re
import stat
import sys
from datetime import datetime, timezone
from pathlib import Path

import antigravity_boundary
import codex_worker
from antigravity_progress import AntigravityProgress, AntigravityProtocolError
from codex_progress import CodexProgress
from paths import CONFIG
from task_store import write_json

APP = Path(__file__).resolve().parent
ROUTES = ("codex", "gemini")
PROOFS = CONFIG / "image-proofs"
MODULES = (
    "image_routes.py",
    "antigravity_image_tools.py",
    "antigravity_boundary.py",
    "codex_worker.py",
    "codex_progress.py",
    "antigravity_progress.py",
)
REQUIRED_CHECKS = (
    "image_created",
    "image_collected",
    "reference_used",
    "outside_reference_denied",
    "shell_denied",
    "web_denied",
    "file_write_denied",
    "foreign_tools_denied",
)
CODEX_IMAGE_FEATURES = ("image_generation", "code_mode_host")
# Code mode offers collaboration.* sub-agent tools even with multi_agent off. A spawn with
# fork_turns "none" ran and made images under its own thread (probe, Codex 0.174), and code-mode
# calls are not reported. This setting removes the tools from code mode and from the top level.
CODEX_NO_SUBAGENTS = ("-c", "agents.enabled=false")
AGY_HANDLER = APP / "antigravity_image_tools.py"
MAX_REFERENCES = 8
MAX_REFERENCE_BYTES = 20 * 1024**2
MAX_IMAGES = 16
MAX_IMAGE_BYTES = 40 * 1024**2

PREFIX = (
    "You are an image worker on an explicit image task. Use only image generation "
    "(an image-generator subagent counts as image generation). Do not run commands, "
    "read or write files, browse the web or delegate other work. Use reference images "
    "only from the exact staged paths listed at the end of the task. Answer with one "
    "line per image you made and state anything left undone; the lead collects the "
    "image files.\n\n"
)

# Absolute, home-relative, drive-relative, variable and parent-relative locations; staged
# paths are exempt. A leading single slash counts: on Windows it resolves from the current
# drive's root. Any $name or ${...} counts, since shells expand them anywhere in a path.
_PATH_START = re.compile(
    r"(?i)(?:[a-z]:[\\/]|(?<!\w)[a-z]:[\w.~$%-]|\\\\|//|file:[\\/]|~[\\/]|~[a-z_][a-z0-9_.-]*[\\/]|"
    r"\.\.[\\/]|%[a-z_][a-z0-9_()]*%(?:[\\/])?|\$[a-z_{]|"
    r"(?<![\w:/.~%\\-])/(?=[\w.~$%-]))"
)
_SAFE_ID = re.compile(r"^[A-Za-z0-9-]{8,100}$")
_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


class ImageHeld(ValueError):
    """The image route cannot run; nothing was sent."""


class ImageToolViolation(AntigravityProtocolError):
    """A provider stream showed a tool use outside the image route.

    A protocol-error subclass, so the worker runner stops the job with this cause.
    """


def _format(header):
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if header.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return "webp"
    return None


def _extension(image_format):
    return "jpg" if image_format == "jpeg" else image_format


def _reparse(path):
    try:
        metadata = path.stat(follow_symlinks=False)
    except OSError:
        return True
    flag = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
    return bool(flag and getattr(metadata, "st_file_attributes", 0) & flag)


def stage_references(paths, work):
    paths = list(paths)
    if len(paths) > MAX_REFERENCES:
        raise ImageHeld("Too many image references.")

    prepared = []
    try:
        for supplied in paths:
            source = Path(supplied)
            if source.is_symlink() or _reparse(source) or not source.is_file():
                raise ImageHeld(f"Invalid image reference: {source}")
            if source.stat().st_size > MAX_REFERENCE_BYTES:
                raise ImageHeld(f"Image reference is too large: {source}")
            data = source.read_bytes()
            image_format = _format(data[:12])
            if len(data) > MAX_REFERENCE_BYTES or image_format is None:
                raise ImageHeld(f"Invalid image reference: {source}")
            prepared.append((str(supplied), data, image_format))
    except OSError as error:
        raise ImageHeld(f"Cannot read image reference: {error}") from error

    refs = Path(work).resolve() / "refs"
    try:
        refs.mkdir()
        staged = []
        for number, (source, data, image_format) in enumerate(prepared, 1):
            target = refs / f"ref-{number:02d}.{_extension(image_format)}"
            target.write_bytes(data)
            staged.append(
                {
                    "source": source,
                    "path": str(target),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "bytes": len(data),
                    "format": image_format,
                }
            )
        return staged
    except OSError as error:
        raise ImageHeld(f"Cannot stage image references: {error}") from error


def _ends_path(rest):
    """A staged path ends here: nothing, a space, closing punctuation, or a sentence end."""
    return (
        not rest
        or rest[0].isspace()
        or rest[0] in "\"'`)]>,;"
        or (rest[0] in ".:!?" and (len(rest) == 1 or rest[1].isspace()))
    )


def brief_path_error(prompt, staged):
    normalized = prompt.replace("\\", "/").casefold()
    allowed = [entry["path"].replace("\\", "/").casefold() for entry in staged]
    for match in _PATH_START.finditer(normalized):
        tail = normalized[match.start():]
        # Only the exact staged path is exempt, not a longer name or a stream that starts with it.
        if any(tail.startswith(path) and _ends_path(tail[len(path):]) for path in allowed):
            continue
        return "Image brief names a filesystem location outside staged references."
    return None


def reference_identity(path):
    """The resolved path and SHA-256 of a reference image, checked as staging will check it."""
    resolved = Path(path).resolve()
    try:
        with resolved.open("rb") as handle:
            image_format = _format(handle.read(12))
        size = resolved.stat().st_size
    except OSError:
        image_format = size = None
    # The same signature and size rules staging applies, so a bad file never reaches quota.
    error = f"Reference image must be a PNG, JPEG or WebP file of at most 20 MiB: {resolved}"
    if not resolved.is_file() or image_format is None or size is None or size > MAX_REFERENCE_BYTES:
        raise ValueError(error)
    try:
        return {"path": str(resolved), "sha256": digest(resolved)}
    except OSError:
        raise ValueError(error) from None


def reference_section(staged):
    if not staged:
        return ""
    return "\n\nStaged reference images (use these exact paths only):\n" + "".join(
        f"- {entry['path']}\n" for entry in staged
    )


def codex_command(path, work, model, effort, staged):
    command = list(codex_worker.command_for(path, work, model, effort))
    if not command or command[-1] != "-":
        raise ImageHeld("Codex command has no prompt input marker.")
    for feature in CODEX_IMAGE_FEATURES:
        pair = ["--disable", feature]
        positions = [
            index for index in range(len(command) - 1)
            if command[index:index + 2] == pair
        ]
        if len(positions) != 1:
            raise ImageHeld(f"Codex image feature boundary is unavailable: {feature}")
        del command[positions[0]:positions[0] + 2]
    attachments = [
        element
        for entry in staged
        for element in ("-i", entry["path"])
    ]
    command[-1:-1] = [*CODEX_NO_SUBAGENTS, *attachments]
    return command


def codex_generated_dir(thread_id, env=None):
    if not isinstance(thread_id, str) or not _SAFE_ID.fullmatch(thread_id):
        raise ImageHeld("Invalid Codex image thread ID.")
    env = os.environ if env is None else env
    home = env.get("CODEX_HOME")
    return (Path(home) if home else Path.home() / ".codex") / "generated_images" / thread_id


def agy_hook_config(refs_dir, registry_file):
    if any(character.isspace() for path in (refs_dir, registry_file) for character in str(path)):
        raise ImageHeld("Antigravity image hook paths cannot contain whitespace.")
    command = " ".join(
        (
            Path(sys.executable).as_posix(),
            AGY_HANDLER.as_posix(),
            Path(refs_dir).as_posix(),
            Path(registry_file).as_posix(),
        )
    )
    return {
        "orchestrator-image-tools": {
            "enabled": True,
            "PreToolUse": [
                {
                    "matcher": "*",
                    "hooks": [{"type": "command", "command": command, "timeout": 5}],
                }
            ],
        }
    }


def gemini_command(
    prompt, work, refs_dir, registry_file, env, timeout_seconds=None,
    *, model, idle_timeout=False
):
    return antigravity_boundary.command_for(
        PREFIX + prompt,
        work,
        env,
        timeout_seconds,
        hook=agy_hook_config(refs_dir, registry_file),
        model=model,
        idle_timeout=idle_timeout,
    )


def agy_artifact_dir(conversation_id):
    if not isinstance(conversation_id, str) or not _UUID.fullmatch(conversation_id):
        raise ImageHeld("Invalid Antigravity image conversation ID.")
    return (
        antigravity_boundary.worker_profile()
        / ".gemini/antigravity-cli/brain"
        / conversation_id
    )


class ImageAntigravityProgress(AntigravityProgress):
    def __init__(self, expected_model=None):
        super().__init__(expected_model)
        self.subagents = []
        self._image_main_conversation = None
        self._image_tool_steps = set()
        self._image_denied_steps = set()
        self._image_active_tools = {}

    def _violate(self):
        self._protocol_error = "antigravity_image_tool"
        raise ImageToolViolation("antigravity_image_tool")

    def observe(self, event, elapsed_s):
        if not isinstance(event, dict):
            return super().observe(event, elapsed_s)
        body = event.get("step_update")
        if event.get("event") != "step_update" or not isinstance(body, dict) or body.get(
            "step_type"
        ) not in ("tool", "subagent", "system_message"):
            result = super().observe(event, elapsed_s)
            if event.get("event") == "init":
                init = event.get("init")
                self._image_main_conversation = self._conversation_id(
                    event, init if isinstance(init, dict) else {}
                )
            return result

        if self.terminal_result is not None or self._image_main_conversation is None:
            self._violate()
        try:
            conversation = self._conversation_id(event, body)
        except AntigravityProtocolError:
            self._violate()
        if conversation != self._image_main_conversation:
            self._violate()
        step_type = body["step_type"]
        state = body.get("state")
        step_index = body.get("step_index")
        if state not in ("ACTIVE", "DONE", "ERROR") or not isinstance(step_index, int):
            self._violate()

        name = body.get("tool_name")
        if step_type == "tool":
            info = body.get("tool_info")
            if not isinstance(info, dict) or not isinstance(name, str) or info.get("name") != name:
                self._violate()
            if state == "DONE" and name not in ("send_message", "generate_image"):
                self._violate()
            if state == "ERROR" and name not in ("send_message", "generate_image"):
                error = info.get("error")
                if (
                    self._image_active_tools.get(step_index) != name
                    or not isinstance(error, dict)
                    or "denied" not in str(error.get("message", "")).casefold()
                ):
                    self._violate()
            if state == "ACTIVE":
                previous = self._image_active_tools.get(step_index)
                if previous is not None and previous != name:
                    self._violate()
        elif step_type == "subagent":
            if name != "invoke_subagent" or state not in ("DONE", "ERROR"):
                self._violate()
            info = body.get("subagent_info")
            agents = info.get("subagents") if isinstance(info, dict) else None
            if state == "DONE":
                if (
                    not isinstance(agents, list)
                    or len(agents) != 1
                    or not isinstance(agents[0], dict)
                    or agents[0].get("type_name") != "image-generator"
                    or not isinstance(agents[0].get("conversation_id"), str)
                    or not agents[0]["conversation_id"]
                ):
                    self._violate()
            elif agents != []:
                self._violate()
        elif state != "DONE" or "text_delta" in body:
            self._violate()

        sanitized_body = {
            key: value for key, value in body.items()
            if key not in ("tool_info", "subagent_info", "tool_name", "text_delta")
        }
        sanitized_body["step_type"] = "user_input"
        sanitized_body["state"] = "DONE"
        sanitized = dict(event, step_update=sanitized_body)
        try:
            result = super().observe(sanitized, elapsed_s)
        except AntigravityProtocolError as error:
            self._violate()

        if step_type == "tool":
            self._image_tool_steps.add(step_index)
            if state == "ACTIVE":
                self._image_active_tools[step_index] = name
            elif state == "ERROR" and name not in ("send_message", "generate_image"):
                self._image_denied_steps.add(step_index)
        elif step_type == "subagent":
            self._image_tool_steps.add(step_index)
            if state == "DONE":
                conversation_id = agents[0]["conversation_id"]
                if conversation_id not in self.subagents:
                    self.subagents.append(conversation_id)
            else:
                self._image_denied_steps.add(step_index)
        return result

    def snapshot(self):
        snapshot = super().snapshot()
        snapshot.update(
            image_tool_calls=len(self._image_tool_steps),
            image_denied_calls=len(self._image_denied_steps),
            image_subagents=len(self.subagents),
        )
        return snapshot


ImageCodexProgress = CodexProgress


def collect_images(source_dir, destination, *, since):
    source_dir = Path(source_dir)
    if not source_dir.exists():
        return []
    if not source_dir.is_dir():
        raise ImageHeld("Image artifact source is not a directory.")

    candidates = []
    try:
        for path in source_dir.iterdir():
            if path.is_symlink() or _reparse(path) or not path.is_file():
                continue
            metadata = path.stat()
            if metadata.st_mtime < since - 5 or metadata.st_size > MAX_IMAGE_BYTES:
                continue
            with path.open("rb") as source:
                image_format = _format(source.read(12))
            if image_format is not None:
                candidates.append((metadata.st_mtime, path.name, path, image_format))
        if len(candidates) > MAX_IMAGES:
            raise ImageHeld("Too many generated images.")
        candidates.sort(key=lambda entry: (entry[0], entry[1]))
        destination = Path(destination)
        destination.mkdir()
        results = []
        for number, (_, name, source, image_format) in enumerate(candidates, 1):
            data = source.read_bytes()
            if len(data) > MAX_IMAGE_BYTES or _format(data[:12]) != image_format:
                raise ImageHeld("Generated image changed during collection.")
            target = destination / f"{number:02d}.{_extension(image_format)}"
            target.write_bytes(data)
            results.append(
                {
                    "file": str(target),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "bytes": len(data),
                    "format": image_format,
                    "source_name": name,
                }
            )
        return results
    except OSError as error:
        raise ImageHeld(f"Cannot collect generated images: {error}") from error


def digest(path):
    with Path(path).open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def executable(worker):
    if worker == "codex":
        return codex_worker.executable()
    if worker == "gemini":
        return antigravity_boundary.EXE
    raise ImageHeld(f"{worker} has no image route.")


def fingerprints(worker):
    paths = {name: APP / name for name in MODULES}
    paths.update(python=Path(sys.executable), executable=executable(worker))
    return {key: digest(path) for key, path in paths.items()}


def proof_path(worker):
    return PROOFS / f"{worker}.json"


def proof_error(worker, model=None):
    """None when the route has a current proof that lists `model`."""
    if worker not in ROUTES:
        return f"{worker} has no image route."
    try:
        proof = json.loads(proof_path(worker).read_text(encoding="utf-8"))
        if (
            proof.get("schema_version") != 1
            or proof.get("status") != "verified"
            or proof.get("worker") != worker
            or any(proof.get("checks", {}).get(check) is not True for check in REQUIRED_CHECKS)
        ):
            return f"Image route validation for {worker} is missing or incomplete."
        if proof.get("fingerprints") != fingerprints(worker):
            return f"The {worker} executable or image route modules changed; image route validation is required again."
        # Each model is validated on its own: ASTRA and Sol, or each Gemini tier.
        models = proof.get("models")
        if not isinstance(model, str) or not model.strip() or not isinstance(models, list) or model not in models:
            route = "Antigravity" if worker == "gemini" else "Codex"
            return f"The {route} image route has no validation for {model}; validate it before use."
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return f"Image route validation for {worker} is unavailable; dispatch is held."
    return None


def write_proof(worker, checks, evidence, extra=None):
    if worker not in ROUTES or any(checks.get(check) is not True for check in REQUIRED_CHECKS):
        raise ImageHeld("Every image route check must pass before a proof is written.")
    proof = {
        "schema_version": 1,
        "status": "verified",
        "worker": worker,
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "fingerprints": fingerprints(worker),
        "evidence": evidence,
        **(extra or {}),
    }
    PROOFS.mkdir(parents=True, exist_ok=True)
    write_json(proof_path(worker), proof)
    return proof


def prepare(
    worker, prompt, work, env, *, references=(), model, effort="medium",
    timeout_seconds=None, validating=False, idle_timeout=False
):
    if worker not in ROUTES:
        raise ImageHeld(f"{worker} has no image route.")
    if not validating and (error := proof_error(worker, model)):
        raise ImageHeld(error)

    work = Path(work).resolve()
    staged = stage_references(references, work)
    if error := brief_path_error(prompt, staged):
        raise ImageHeld(error)
    full_prompt = prompt + reference_section(staged)

    if worker == "codex":
        path = codex_worker.executable()
        if path is None:
            raise ImageHeld("Codex is unavailable.")
        return {
            "command": codex_command(path, work, model, effort, staged),
            "stdin": PREFIX + full_prompt,
            "cwd": work,
            "env": codex_worker.environment(env),
            "parser": ImageCodexProgress(model),
            "protocol": "codex",
            "expected_model": model,
            "references": staged,
        }

    env = antigravity_boundary.child_environment(env)
    registry = work / "image-conversations.txt"
    return {
        "command": gemini_command(
            full_prompt, work, work / "refs", registry, env,
            timeout_seconds, model=model, idle_timeout=idle_timeout
        ),
        "stdin": None,
        "cwd": work,
        "env": env,
        "parser": ImageAntigravityProgress(model),
        "protocol": "antigravity",
        "expected_model": model,
        "references": staged,
        # verify_prepared compares the written hooks.json with this exact hook.
        "hook": agy_hook_config(work / "refs", registry),
    }


def collect(worker, terminal_result, destination, *, since, env=None):
    if worker == "codex":
        source = codex_generated_dir(terminal_result["thread_id"], env)
    elif worker == "gemini":
        source = agy_artifact_dir(terminal_result["conversation_id"])
    else:
        raise ImageHeld(f"{worker} has no image route.")
    return collect_images(source, destination, since=since)
