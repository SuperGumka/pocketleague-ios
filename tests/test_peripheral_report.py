import copy
import unittest

from scripts.check_peripheral_report import validate_audio, validate_identity, validate_input


def example():
    return {
        "schema_version": 1, "diagnostic": "guest-adapters", "environment": "iphone",
        "hardware_model": "iPhone14,5", "ios": "27.3", "app_build": "1",
        "sdk": "iphoneos 27.3", "source_revision": "a" * 40, "fixture_identity": "b" * 64,
        "identity_matches": True, "jit_used": False, "dynamic_executable_mapping": False,
        "fallback_attempted": False, "bridge_calls": 100, "controller_result": 0,
        "input_count": 40, "pressed": 0xf00f, "released": 0xf00f, "axes": 15,
        "connections": [
            {"seconds": 0, "controller": 1, "state": "already_connected", "result": 0},
            {"seconds": 2, "controller": 1, "state": "disconnected", "result": 1167},
            {"seconds": 4, "controller": 2, "state": "connected", "result": 0},
        ],
        "input_samples": [
            {"seconds": 4.1, "controller": 2, "packet": 5, "axes": [1, 0, 0, 0], "buttons": 0},
            {"seconds": 4.2, "controller": 2, "packet": 6, "axes": [0, 0, 0, 0], "buttons": 4096},
        ],
        "audio": {
            "rate": 48000, "channels": 1, "bits": 16, "frames_per_buffer": 12000,
            "init_result": 0, "submit_results": [0, 0], "start_result": 0, "stop_result": 0,
            "close_result": 0, "underruns": 0,
            "events": [{"seconds": i + 6, "stage": stage} for i, stage in enumerate(
                ("initializing", "initialized", "started", "completed")
            )],
        },
    }


class PeripheralReportTests(unittest.TestCase):
    def test_identity_and_flags(self):
        manifest = {"CFBundleVersion": "1", "PocketSignedAOTSDK": "iphoneos 27.3",
                    "PocketSignedAOTSource": "a" * 40, "PocketPeripheralIdentity": "b" * 64}
        validate_identity(example(), manifest)
        for field, value in (("fallback_attempted", True), ("jit_used", True),
                             ("dynamic_executable_mapping", True), ("fixture_identity", "c" * 64),
                             ("environment", "simulator"), ("identity_matches", False)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_identity({**example(), field: value}, manifest)

    def test_connected_and_reconnected(self):
        validate_input(example())
        report = example()
        for field, value in (("controller_result", 1167), ("connections", report["connections"][:2]),
                             ("pressed", 0xf000), ("axes", 0), ("input_samples", [])):
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_input({**report, field: value})
        modified = copy.deepcopy(report)
        modified["connections"][1]["result"] = 0
        with self.assertRaisesRegex(ValueError, "disconnect"):
            validate_input(modified)

    def test_invalid_input_samples(self):
        for field, value in (("axes", [32768, 0, 0, 0]), ("buttons", 0x10), ("packet", 5),
                             ("seconds", float("nan"))):
            report = example()
            report["input_samples"][1][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_input(report)

    def test_audio_completion_and_errors(self):
        validate_audio(example())
        for field, value in (("rate", 44100), ("frames_per_buffer", -1), ("submit_results", [0, 87]),
                             ("submit_results", [False, 0]), ("underruns", 1), ("close_result", 87)):
            report = example()
            report["audio"][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_audio(report)
        for stage in ("interrupted", "stopped", "decode_error"):
            report = example()
            report["audio"]["events"][-1]["stage"] = stage
            with self.subTest(stage=stage), self.assertRaisesRegex(ValueError, "complete"):
                validate_audio(report)
