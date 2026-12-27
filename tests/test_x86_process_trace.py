import unittest

from scripts.check_x86_process import verify_trace


IMAGES = {
    "fixture.exe": {"entry_rva": 0x1700, "tls_callback_rvas": [0x1000, 0x1740, 0x17D0]},
    "fixture.dll": {"entry_rva": 0x1230, "tls_callback_rvas": [0x13D0, 0x1460]},
}


def example_trace():
    rows = []
    for reason in (1, 2, 3, 0):
        thread = 256 if reason < 2 else 260
        reserved = int(reason < 2)
        for module, base in (("fixture.dll", 0x180000000), ("fixture.exe", 0x140000000)):
            for callback in IMAGES[module]["tls_callback_rvas"]:
                rows.append(f"PL_TLS {module} {reason} {thread} {base:x} {base + callback:x} 0")
            if module == "fixture.dll":
                rows.append(f"PL_DLL {module} {reason} {thread} {base:x} {base + 0x1230:x} {reserved:x}")
    return "\n".join([*rows, "PL_THREAD enter 260 140001020 14", "PL_RESULT 0"])


class ProcessTraceTests(unittest.TestCase):
    def test_valid_trace(self):
        verify_trace(example_trace(), IMAGES)

    def test_rejects_wrong_module_address_and_callback_order(self):
        trace = example_trace()
        for changed in (
            trace.replace("180001460", "180001464", 1),
            trace.replace("180000000 180001460", "140000000 180001460", 1),
            "\n".join(reversed(trace.splitlines())),
            trace.replace(" 260 ", " 256 "),
            trace.replace("180001460 0", "180001460 1", 1),
        ):
            with self.subTest(trace=changed), self.assertRaises(ValueError):
                verify_trace(changed, IMAGES)
