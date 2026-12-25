import random
import struct


MASK = 0xFFFFFFFF


def cases():
    edges = [0, 1, 0x7FFFFFFF, 0x80000000, MASK]
    lanes = (0, 1, 0x80000000, MASK)
    for seed in edges:
        for bias in edges:
            for initial in edges:
                yield seed, bias, struct.pack("<9I", initial, *lanes, 9, 8, 7, 6)
    rng = random.Random(0xA15)
    for i in range(1024):
        seed = rng.getrandbits(32) if i % 4 else 0
        yield seed, rng.getrandbits(32), rng.randbytes(36)


def expected(seed, bias, initial):
    word, *lanes = struct.unpack_from("<5I", initial)
    adjusted = (((seed + word) & MASK) ^ bias) + seed
    result = tuple((lane + adjusted) & MASK for lane in lanes)
    return result[0], initial[:20] + struct.pack("<4I", *result)
