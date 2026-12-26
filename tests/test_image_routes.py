import hashlib
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

import codex_worker
import image_routes as route


PNG = b"\x89PNG\r\n\x1a\n" + b"test image"
JPG = b"\xff\xd8\xff" + b"test image"
WEBP = b"RIFF\x04\x00\x00\x00WEBP" + b"test image"
MAIN = "2ea3f74d-8c20-4a9c-a84a-c50e93604860"
CHILD = "0b5af063-dae2-430b-9152-4ad3f9574f06"


class ImageRoutesTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def test_codex_command_changes_only_two_feature_pairs_and_removes_sub_agents(self):
        work = self.root / "work"
        work.mkdir()
        staged = [{"path": str(work / "refs" / "ref-01.png")}]
        base = codex_worker.command_for("codex", work, "gpt-6.2-sol", "medium")
        actual = route.codex_command("codex", work, "gpt-6.2-sol", "medium", staged)
        expected = list(base)
        for feature in route.CODEX_IMAGE_FEATURES:
            index = next(
                index for index in range(len(expected) - 1)
                if expected[index:index + 2] == ["--disable", feature]
            )
            del expected[index:index + 2]
        expected[-1:-1] = ["-c", "agents.enabled=false", "-i", staged[0]["path"]]
        self.assertEqual(actual, expected)
        for feature in ("view_image", "shell_tool", "multi_agent", "hooks"):
            self.assertIn(["--disable", feature], [actual[i:i + 2] for i in range(len(actual) - 1)])

    def test_stage_references_validates_and_copies(self):
        work = self.root / "work"
        work.mkdir()
        source = self.root / "source.txt"
        source.write_bytes(PNG)
        staged = route.stage_references([source], work)
        self.assertEqual((work / "refs" / "ref-01.png").read_bytes(), PNG)
        self.assertEqual(staged[0]["sha256"], hashlib.sha256(PNG).hexdigest())
        self.assertEqual(staged[0]["bytes"], len(PNG))

        bad = self.root / "bad.png"
        bad.write_text("not an image", encoding="utf-8")
        another_work = self.root / "bad-work"
        another_work.mkdir()
        with self.assertRaises(route.ImageHeld):
            route.stage_references([bad], another_work)

        too_many_work = self.root / "many-work"
        too_many_work.mkdir()
        with self.assertRaises(route.ImageHeld):
            route.stage_references([source] * 9, too_many_work)

        large = self.root / "large.png"
        with large.open("wb") as output:
            output.write(PNG)
            output.truncate(route.MAX_REFERENCE_BYTES + 1)
        large_work = self.root / "large-work"
        large_work.mkdir()
        with self.assertRaises(route.ImageHeld):
            route.stage_references([large], large_work)

        link = self.root / "link.png"
        try:
            link.symlink_to(source)
        except (OSError, NotImplementedError):
            pass
        else:
            link_work = self.root / "link-work"
            link_work.mkdir()
            with self.assertRaises(route.ImageHeld):
                route.stage_references([link], link_work)

    def test_brief_path_boundary(self):
        staged = [{"path": r"C:\jobs\j1\work\refs\ref-01.png"}]
        self.assertIsNone(
            route.brief_path_error(
                "Use C:/jobs/j1/work/refs/ref-01.png and "
                r"C:\jobs\j1\work\refs\ref-01.png",
                staged,
            )
        )
        for forbidden in (
            r"C:\Users\x\Pictures\a.png",
            r"\\server\share\a.png",
            "file:///C:/a.png",
            "~/a.png",
            "/Users/x/Pictures/a.png",
            "$HOME/Pictures/a.png",
            "${HOME}/a.png",
            "$NAME",
            "$_NAME",
            "$env:NAME",
            "${NAME}",
            "${env:USERPROFILE}/a.png",
            "${FOO-BAR}/a.png",
            "$/a.png",
            "}/a.png",
            "%USERPROFILE%",
            "%ProgramFiles(x86)%",
            r"%ProgramFiles(x86)%\app\a.png",
            "C:img.png",
            "C:sub/img.png",
            r"C:sub\img.png",
            "C:.env",
            "~x/a.png",
            "../a.png",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertIsNotNone(route.brief_path_error(f"Use {forbidden}", staged))
        for allowed in (
            "Soft light and/or haze, w/ freckles, 1/2 profile, 16:9 / 4:3, $5/month, ~5/10.",
            "Shot 3: close-up, ratio 16:9, 50% of the frame, light/dark split, ./ref",
            "Option A: dramatic lighting using refs/local.png",
        ):
            with self.subTest(allowed=allowed):
                self.assertIsNone(route.brief_path_error(allowed, staged))

    def test_brief_path_staged_exemption_requires_boundary(self):
        staged = [{"path": r"C:\jobs\j1\work\refs\ref-01.png"}]
        base = "C:/jobs/j1/work/refs/ref-01.png"
        for allowed in (
            f"Use {base}", f"Use {base} here", f"Use {base}\nnext line", f'Use "{base}"',
            f"Use '{base}'", f"Use `{base}`", f"Use ({base})", f"Use [{base}]", f"Use <{base}>",
            f"Use {base}, then crop", f"Use {base}; keep colors", f"Use {base}.",
            f"Use {base}. Keep colors.", f"Use {base}:", f"Use {base}: keep colors",
            f"Use {base}!", f"Use {base}! Keep colors.", f"Use {base}?", f"Use {base}? Keep colors.",
        ):
            with self.subTest(allowed=allowed):
                self.assertIsNone(route.brief_path_error(allowed, staged))
        for forbidden in (
            f"Use {base}2", f"Use {base}a", f"Use {base}.bak", f"Use {base}:stream",
            f"Use {base}!foo", f"Use {base}?v=1", f"Use {base}/extra.png",
            f"Use {base}_copy.png", f"Use {base}-2.png",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertIsNotNone(route.brief_path_error(forbidden, staged))

    def test_reference_identity(self):
        valid = self.root / "ref.png"
        valid.write_bytes(PNG)
        self.assertEqual(
            route.reference_identity(valid),
            {"path": str(valid.resolve()), "sha256": hashlib.sha256(PNG).hexdigest()},
        )
        not_image = self.root / "notes.txt"
        not_image.write_text("not an image", encoding="utf-8")
        message = "Reference image must be a PNG, JPEG or WebP file of at most 20 MiB"
        for bad in (not_image, self.root / "missing.png", self.root):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, message):
                route.reference_identity(bad)
        with patch.object(route, "MAX_REFERENCE_BYTES", len(PNG) - 1), \
                self.assertRaisesRegex(ValueError, message):
            route.reference_identity(valid)

    def test_antigravity_probe_and_violations(self):
        def init():
            return {
                "event": "init",
                "conversation_id": MAIN,
                "init": {
                    "model": "gemini-4-carbon-high",
                    "cwd": str(self.root),
                    "tools": ["invoke_subagent", "generate_image", "send_message"],
                    "permission_mode": "request-review",
                },
            }

        def step(index, state, kind, **fields):
            return {
                "event": "step_update",
                "step_update": {
                    "conversation_id": MAIN,
                    "step_index": index,
                    "state": state,
                    "step_type": kind,
                    **fields,
                },
            }

        parser = route.ImageAntigravityProgress("gemini-4-carbon-high")
        events = [
            init(),
            step(0, "DONE", "user_input"),
            step(
                2, "ACTIVE", "tool", tool_name="invoke_subagent",
                tool_info={"name": "invoke_subagent", "parameters": {"TypeName": "image-generator"}},
            ),
            step(
                2, "DONE", "subagent", tool_name="invoke_subagent",
                subagent_info={"subagents": [{
                    "type_name": "image-generator",
                    "role": "Image Generator",
                    "conversation_id": CHILD,
                }]},
            ),
            step(4, "DONE", "system_message"),
            step(
                6, "ACTIVE", "tool", tool_name="schedule",
                tool_info={"name": "schedule", "parameters": {}},
            ),
            step(
                6, "ERROR", "tool", tool_name="schedule",
                tool_info={
                    "name": "schedule",
                    "parameters": {},
                    "error": {"type": "TOOL_ERROR", "message": "tool call denied by pre-tool hook"},
                },
            ),
            step(
                8, "DONE", "tool", tool_name="send_message",
                tool_info={"name": "send_message", "parameters": {}, "output": "Message sent"},
            ),
            {
                "event": "result",
                "result": {
                    "conversation_id": MAIN,
                    "status": "SUCCESS",
                    "response": "Generated image.",
                    "duration_seconds": 1,
                    "num_turns": 1,
                    "usage": {
                        "input_tokens": 1,
                        "output_tokens": 1,
                        "thinking_tokens": 0,
                        "cache_read_tokens": 0,
                        "total_tokens": 2,
                    },
                },
            },
        ]
        for number, event in enumerate(events):
            parser.observe(event, float(number))
        self.assertEqual(parser.terminal_result["conversation_id"], MAIN)
        self.assertEqual(parser.terminal_result["status"], "SUCCESS")
        self.assertEqual(parser.snapshot()["image_denied_calls"], 1)
        self.assertEqual(parser.subagents, [CHILD])

        invalid = (
            step(
                2, "DONE", "tool", tool_name="run_command",
                tool_info={"name": "run_command"},
            ),
            step(
                2, "DONE", "subagent", tool_name="invoke_subagent",
                subagent_info={"subagents": [{"type_name": "browser", "conversation_id": CHILD}]},
            ),
            {
                **step(2, "DONE", "system_message"),
                "step_update": {
                    **step(2, "DONE", "system_message")["step_update"],
                    "conversation_id": CHILD,
                },
            },
        )
        for bad in invalid:
            with self.subTest(bad=bad):
                fresh = route.ImageAntigravityProgress("gemini-4-carbon-high")
                fresh.observe(init(), 0)
                with self.assertRaises(route.ImageToolViolation):
                    fresh.observe(bad, 1)

    def test_collect_images_filters_and_limits(self):
        source = self.root / "source"
        source.mkdir()
        now = time.time()
        (source / "fresh.png").write_bytes(PNG)
        (source / "fresh.jpg").write_bytes(JPG)
        # Equal times, so the order falls to the file name instead of the clock tick.
        for name in ("fresh.png", "fresh.jpg"):
            os.utime(source / name, (now, now))
        (source / "notes.txt").write_text("notes", encoding="utf-8")
        (source / "folder").mkdir()
        old = source / "old.webp"
        old.write_bytes(WEBP)
        os.utime(old, (now - 20, now - 20))
        collected = route.collect_images(source, self.root / "out", since=now)
        self.assertEqual(len(collected), 2)
        self.assertEqual({Path(item["file"]).name for item in collected}, {"01.jpg", "02.png"})
        for item in collected:
            data = Path(item["file"]).read_bytes()
            self.assertEqual(item["sha256"], hashlib.sha256(data).hexdigest())

        many = self.root / "many"
        many.mkdir()
        for number in range(route.MAX_IMAGES + 1):
            (many / f"{number:02d}.png").write_bytes(PNG)
        with self.assertRaises(route.ImageHeld):
            route.collect_images(many, self.root / "too-many", since=now)

    def test_proof_requires_all_checks_and_matching_fingerprints(self):
        proofs = self.root / "proofs"
        proofs.mkdir()
        fingerprints = {"module": "current"}
        valid = {
            "schema_version": 1,
            "status": "verified",
            "worker": "codex",
            "checks": {name: True for name in route.REQUIRED_CHECKS},
            "fingerprints": fingerprints,
            "models": ["gpt-6-astra"],
        }
        with patch.object(route, "PROOFS", proofs), patch.object(
            route, "fingerprints", return_value=fingerprints
        ):
            (proofs / "codex.json").write_text(json.dumps(valid), encoding="utf-8")
            self.assertIsNone(route.proof_error("codex", "gpt-6-astra"))
            # A Codex proof covers only the models it was validated with.
            self.assertIsNotNone(route.proof_error("codex", "gpt-6-sol"))
            self.assertIsNotNone(route.proof_error("codex"))
            for change in (
                {"schema_version": 2},
                {"status": "pending"},
                {"worker": "gemini"},
                {"fingerprints": {"module": "old"}},
                {"checks": {**valid["checks"], route.REQUIRED_CHECKS[0]: False}},
                {"models": None},
            ):
                with self.subTest(change=change):
                    (proofs / "codex.json").write_text(
                        json.dumps({**valid, **change}), encoding="utf-8"
                    )
                    self.assertIsNotNone(route.proof_error("codex", "gpt-6-astra"))


if __name__ == "__main__":
    unittest.main()
