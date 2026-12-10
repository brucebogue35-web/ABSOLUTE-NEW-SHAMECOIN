/*
 * SHAMEHASH v1 - OpenCL GPU kernel for SHAME COIN.
 * Designed by Bruce Bogue (2026). Must give bit-identical results to shamehash.py:
 *
 *   seed   = BLAKE2b-512(header, person="SHAMEHASH.Bogue1")
 *   pad    = SHAKE256(seed) -> 4096 cells x 64 bytes (256 KiB)
 *   state  = seed
 *   1024 rounds: i = LE32(state) % 4096; cell = pad[i];
 *                state = BLAKE2b-512(state || cell || LE32(r)); pad[i] = state ^ cell
 *   result = SHA3-256(state || seed[0..32])
 *
 * One work-item = one nonce. Each work-item owns 256 KiB of the global `pads` buffer.
 * The same source is compiled as plain C by the test-suite to prove it matches Python.
 */

#ifndef SHAME_HOST_C
typedef ulong u64;
typedef uint  u32;
typedef uchar u8;
#define DEVFN
#endif

#define PAD_U64   32768u      /* 256 KiB / 8 */
#define CELLS     4096u
#define ROUNDS    1024u
#define MAX_FOUND 16u

#define PERS0 0x534148454d414853UL   /* "SHAMEHAS" little-endian */
#define PERS1 0x316575676f422e48UL   /* "H.Bogue1" little-endian */
#define B2_PARAM0 0x01010040UL       /* digest 64, key 0, fanout 1, depth 1 */

__constant u64 B2_IV[8] = {
  0x6a09e667f3bcc908UL, 0xbb67ae8584caa73bUL, 0x3c6ef372fe94f82bUL, 0xa54ff53a5f1d36f1UL,
  0x510e527fade682d1UL, 0x9b05688c2b3e6c1fUL, 0x1f83d9abfb41bd6bUL, 0x5be0cd19137e2179UL };

__constant u8 B2_SIGMA[12][16] = {
  { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9,10,11,12,13,14,15},
  {14,10, 4, 8, 9,15,13, 6, 1,12, 0, 2,11, 7, 5, 3},
  {11, 8,12, 0, 5, 2,15,13,10,14, 3, 6, 7, 1, 9, 4},
  { 7, 9, 3, 1,13,12,11,14, 2, 6, 5,10, 4, 0,15, 8},
  { 9, 0, 5, 7, 2, 4,10,15,14, 1,11,12, 6, 8, 3,13},
  { 2,12, 6,10, 0,11, 8, 3, 4,13, 7, 5,15,14, 1, 9},
  {12, 5, 1,15,14,13, 4,10, 0, 7, 6, 3, 9, 2, 8,11},
  {13,11, 7,14,12, 1, 3, 9, 5, 0,15, 4, 8, 6, 2,10},
  { 6,15,14, 9,11, 3, 0, 8,12, 2,13, 7, 1, 4,10, 5},
  {10, 2, 8, 4, 7, 6, 1, 5,15,11, 9,14, 3,12,13, 0},
  { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9,10,11,12,13,14,15},
  {14,10, 4, 8, 9,15,13, 6, 1,12, 0, 2,11, 7, 5, 3} };

__constant u64 KC_RC[24] = {
  0x0000000000000001UL, 0x0000000000008082UL, 0x800000000000808aUL, 0x8000000080008000UL,
  0x000000000000808bUL, 0x0000000080000001UL, 0x8000000080008081UL, 0x8000000000008009UL,
  0x000000000000008aUL, 0x0000000000000088UL, 0x0000000080008009UL, 0x000000008000000aUL,
  0x000000008000808bUL, 0x800000000000008bUL, 0x8000000000008089UL, 0x8000000000008003UL,
  0x8000000000008002UL, 0x8000000000000080UL, 0x000000000000800aUL, 0x800000008000000aUL,
  0x8000000080008081UL, 0x8000000000008080UL, 0x0000000080000001UL, 0x8000000080008008UL };

__constant u32 KC_ROTC[24] = {1,3,6,10,15,21,28,36,45,55,2,14,27,41,56,8,25,43,62,18,39,61,20,44};
__constant u32 KC_PILN[24] = {10,7,11,17,18,3,5,16,8,21,24,4,15,23,19,13,12,2,20,14,22,9,6,1};

#define ROTR64(x, n) (((x) >> (n)) | ((x) << (64 - (n))))
#define ROTL64(x, n) (((x) << (n)) | ((x) >> (64 - (n))))

#define B2G(a, b, c, d, x, y) \
  a = a + b + (x); d = ROTR64(d ^ a, 32); c = c + d; b = ROTR64(b ^ c, 24); \
  a = a + b + (y); d = ROTR64(d ^ a, 16); c = c + d; b = ROTR64(b ^ c, 63);

DEVFN void b2_compress(u64 *h, const u64 *m, u64 t, int last)
{
  u64 v[16];
  for (int i = 0; i < 8; i++) { v[i] = h[i]; v[i + 8] = B2_IV[i]; }
  v[12] ^= t;
  if (last) v[14] = ~v[14];
  for (int r = 0; r < 12; r++) {
    B2G(v[0], v[4], v[ 8], v[12], m[B2_SIGMA[r][ 0]], m[B2_SIGMA[r][ 1]]);
    B2G(v[1], v[5], v[ 9], v[13], m[B2_SIGMA[r][ 2]], m[B2_SIGMA[r][ 3]]);
    B2G(v[2], v[6], v[10], v[14], m[B2_SIGMA[r][ 4]], m[B2_SIGMA[r][ 5]]);
    B2G(v[3], v[7], v[11], v[15], m[B2_SIGMA[r][ 6]], m[B2_SIGMA[r][ 7]]);
    B2G(v[0], v[5], v[10], v[15], m[B2_SIGMA[r][ 8]], m[B2_SIGMA[r][ 9]]);
    B2G(v[1], v[6], v[11], v[12], m[B2_SIGMA[r][10]], m[B2_SIGMA[r][11]]);
    B2G(v[2], v[7], v[ 8], v[13], m[B2_SIGMA[r][12]], m[B2_SIGMA[r][13]]);
    B2G(v[3], v[4], v[ 9], v[14], m[B2_SIGMA[r][14]], m[B2_SIGMA[r][15]]);
  }
  for (int i = 0; i < 8; i++) h[i] ^= v[i] ^ v[i + 8];
}

DEVFN void keccakf(u64 *st)
{
  u64 bc[5], t;
  for (int round = 0; round < 24; round++) {
    for (int i = 0; i < 5; i++)
      bc[i] = st[i] ^ st[i + 5] ^ st[i + 10] ^ st[i + 15] ^ st[i + 20];
    for (int i = 0; i < 5; i++) {
      t = bc[(i + 4) % 5] ^ ROTL64(bc[(i + 1) % 5], 1);
      for (int j = 0; j < 25; j += 5) st[j + i] ^= t;
    }
    t = st[1];
    for (int i = 0; i < 24; i++) {
      u32 j = KC_PILN[i];
      bc[0] = st[j];
      st[j] = ROTL64(t, KC_ROTC[i]);
      t = bc[0];
    }
    for (int j = 0; j < 25; j += 5) {
      for (int i = 0; i < 5; i++) bc[i] = st[j + i];
      for (int i = 0; i < 5; i++) st[j + i] ^= (~bc[(i + 1) % 5]) & bc[(i + 2) % 5];
    }
    st[0] ^= KC_RC[round];
  }
}

/*
 * hdr        : 16 x u64 = 124-byte header (prefix + 8-byte nonce area zeroed) + 4 zero bytes
 * nonce_start: first nonce of this batch; work-item g tries nonce_start + g
 * target     : 32-byte big-endian target; hash <= target is a solution
 * pads       : global scratch, PAD_U64 u64 per work-item
 * found_count/found_nonces: solutions (up to MAX_FOUND)
 * store      : 1 = also write each 32-byte hash to `hashes` (self-test), 0 = don't
 */
__kernel void shamehash_search(__global const u64 *hdr, const u64 nonce_start,
                               __global const u8 *target, __global u64 *pads,
                               __global volatile u32 *found_count, __global u64 *found_nonces,
                               const u32 store, __global u64 *hashes)
{
  const size_t gid = get_global_id(0);
  const u64 nonce = nonce_start + (u64)gid;
  __global u64 *pad = pads + gid * (size_t)PAD_U64;

  /* ---- seed = BLAKE2b-512(header, person) : 124 bytes, one final block ---- */
  u64 m[16];
  for (int i = 0; i < 16; i++) m[i] = hdr[i];
  m[14] |= (nonce & 0xffffffffUL) << 32;   /* header bytes 116..119 = nonce low 4 bytes  */
  m[15] |= nonce >> 32;                    /* header bytes 120..123 = nonce high 4 bytes */
  u64 seed[8];
  for (int i = 0; i < 8; i++) seed[i] = B2_IV[i];
  seed[0] ^= B2_PARAM0;
  seed[6] ^= PERS0;
  seed[7] ^= PERS1;
  b2_compress(seed, m, 124UL, 1);

  /* ---- pad = SHAKE256(seed), 262,144 bytes (rate 136 = 17 lanes) ---- */
  u64 st[25];
  for (int i = 0; i < 25; i++) st[i] = 0;
  for (int i = 0; i < 8; i++) st[i] = seed[i];
  st[8]  ^= 0x1FUL;                  /* SHAKE domain byte at offset 64   */
  st[16] ^= 0x8000000000000000UL;    /* final pad bit at offset 135      */
  u32 k = 0;
  while (k < PAD_U64) {
    keccakf(st);
    for (int i = 0; i < 17 && k < PAD_U64; i++) pad[k++] = st[i];
  }

  /* ---- 1,024 data-dependent read / write-back rounds ---- */
  u64 state[8], c[8], h[8], mb[16];
  for (int i = 0; i < 8; i++) state[i] = seed[i];
  for (u32 r = 0; r < ROUNDS; r++) {
    const u32 idx = ((u32)(state[0] & 0xffffffffUL)) % CELLS;
    __global u64 *cell = pad + (size_t)idx * 8u;
    for (int i = 0; i < 8; i++) { c[i] = cell[i]; mb[i] = state[i]; mb[i + 8] = c[i]; }
    for (int i = 0; i < 8; i++) h[i] = B2_IV[i];
    h[0] ^= B2_PARAM0;
    b2_compress(h, mb, 128UL, 0);            /* bytes 0..127: state || cell          */
    for (int i = 0; i < 16; i++) mb[i] = 0;
    mb[0] = (u64)r;                          /* bytes 128..131: LE32(r), final block */
    b2_compress(h, mb, 132UL, 1);
    for (int i = 0; i < 8; i++) { state[i] = h[i]; cell[i] = h[i] ^ c[i]; }
  }

  /* ---- result = SHA3-256(state || seed[0..32]) : 96 bytes ---- */
  for (int i = 0; i < 25; i++) st[i] = 0;
  for (int i = 0; i < 8; i++) st[i] = state[i];
  for (int i = 0; i < 4; i++) st[8 + i] = seed[i];
  st[12] ^= 0x06UL;                  /* SHA3 domain byte at offset 96 */
  st[16] ^= 0x8000000000000000UL;
  keccakf(st);

  if (store) for (int i = 0; i < 4; i++) hashes[gid * 4 + i] = st[i];

  /* ---- compare as 256-bit big-endian numbers: hash <= target ---- */
  int ok = 1;
  for (int j = 0; j < 32; j++) {
    const u8 d = (u8)(st[j >> 3] >> (8 * (j & 7)));
    const u8 tg = target[j];
    if (d < tg) { ok = 1; break; }
    if (d > tg) { ok = 0; break; }
  }
  if (ok) {
    const u32 slot = atomic_inc(found_count);
    if (slot < MAX_FOUND) found_nonces[slot] = nonce;
  }
}
