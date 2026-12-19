/* Compiles shamehash.cl as plain C so the GPU kernel can be checked against Python on any PC. */
#include <stdint.h>
#include <stddef.h>
#define SHAME_HOST_C
typedef uint64_t u64; typedef uint32_t u32; typedef uint8_t u8;
#define DEVFN static inline
#define __kernel
#define __global
#define __constant static const
static size_t g_gid;
#define get_global_id(x) g_gid
#define atomic_inc(p) ((*(p))++)
#include "../shamecoin/shamehash.cl"

void run_batch(const u64 *hdr, u64 nonce_start, const u8 *target, u64 *pads, u32 *count,
               u64 *nonces, u32 store, u64 *hashes, u32 n)
{
  for (g_gid = 0; g_gid < n; g_gid++)
    shamehash_search(hdr, nonce_start, target, pads, count, nonces, store, hashes);
}
