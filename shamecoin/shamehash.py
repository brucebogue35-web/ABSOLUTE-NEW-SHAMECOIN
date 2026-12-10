"""SHAMEHASH v1 - the SHAME COIN proof-of-work algorithm.

Designed for SHAME COIN by Bruce Bogue (2026).

SHAMEHASH is a memory-touching hash built only from standard, well-studied
primitives (BLAKE2b, SHAKE256, SHA3-256), so it needs no third-party code and
gives identical results on every machine.

    input  = block header bytes (nonce included)
    seed   = BLAKE2b-512(input, personalisation "SHAMEHASH.Bogue1")
    pad    = SHAKE256(seed) expanded to 256 KiB  (4,096 cells x 64 bytes)
    state  = seed
    repeat 1,024 rounds (r = 0..1023):
        i      = little-endian uint32(state[0:4]) mod 4,096
        cell   = pad[i]
        state  = BLAKE2b-512(state || cell || uint32_le(r))
        pad[i] = state XOR cell                 # write-back: pad must be held
    result = SHA3-256(state || seed[0:32])

A block is valid when int.from_bytes(result, "big") <= target.

The data-dependent reads and write-backs force a miner to keep the whole
256 KiB pad in fast memory for every nonce, which blunts simple ASIC
shortcuts while staying light enough for CPUs and GPUs.
"""

import hashlib

PERSONALISATION = b"SHAMEHASH.Bogue1"   # exactly 16 bytes (BLAKE2b maximum)
CELL_SIZE = 64
CELLS = 4096
PAD_SIZE = CELL_SIZE * CELLS           # 256 KiB
ROUNDS = 1024
VERSION = 1


def shamehash(data: bytes) -> bytes:
    seed = hashlib.blake2b(data, digest_size=64, person=PERSONALISATION).digest()
    pad = bytearray(hashlib.shake_256(seed).digest(PAD_SIZE))
    state = seed
    blake = hashlib.blake2b
    for r in range(ROUNDS):
        i = int.from_bytes(state[0:4], "little") % CELLS
        off = i * CELL_SIZE
        cell = bytes(pad[off:off + CELL_SIZE])
        state = blake(state + cell + r.to_bytes(4, "little"), digest_size=64).digest()
        mixed = int.from_bytes(state, "little") ^ int.from_bytes(cell, "little")
        pad[off:off + CELL_SIZE] = mixed.to_bytes(CELL_SIZE, "little")
    return hashlib.sha3_256(state + seed[:32]).digest()


def shamehash_hex(data: bytes) -> str:
    return shamehash(data).hex()


def meets_target(digest: bytes, target: int) -> bool:
    return int.from_bytes(digest, "big") <= target
