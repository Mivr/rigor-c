#include "sha256.h"

#include <stdint.h>
#include <string.h>

static const uint32_t round_constants[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be,
    0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa,
    0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85,
    0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3,
    0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f,
    0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};

static uint32_t rotate(uint32_t word, unsigned count)
{
    return (word >> count) | (word << (32 - count));
}

static void schedule(const unsigned char *block, uint32_t *words)
{
    for (size_t i = 0; i < 16; i++) {
        words[i] = (uint32_t)block[i * 4] << 24 | (uint32_t)block[i * 4 + 1] << 16 | (uint32_t)block[i * 4 + 2] << 8 | block[i * 4 + 3];
    }
    for (size_t i = 16; i < 64; i++) {
        uint32_t low = rotate(words[i - 15], 7) ^ rotate(words[i - 15], 18) ^ (words[i - 15] >> 3);
        uint32_t high = rotate(words[i - 2], 17) ^ rotate(words[i - 2], 19) ^ (words[i - 2] >> 10);
        words[i] = words[i - 16] + low + words[i - 7] + high;
    }
}

static void mix(uint32_t *work, unsigned turn, uint32_t input)
{
    uint32_t first = work[turn];
    uint32_t second = work[(turn + 1) & 7];
    uint32_t third = work[(turn + 2) & 7];
    uint32_t fifth = work[(turn + 4) & 7];
    uint32_t big_sum = rotate(fifth, 6) ^ rotate(fifth, 11) ^ rotate(fifth, 25);
    uint32_t choice = (fifth & work[(turn + 5) & 7]) ^ (~fifth & work[(turn + 6) & 7]);
    uint32_t added = work[(turn + 7) & 7] + big_sum + choice + input;
    uint32_t small_sum = rotate(first, 2) ^ rotate(first, 13) ^ rotate(first, 22);
    work[(turn + 3) & 7] += added;
    work[(turn + 7) & 7] = added + small_sum + ((first & second) ^ (first & third) ^ (second & third));
}

static void compress(uint32_t *state, const unsigned char *block)
{
    uint32_t words[64];
    uint32_t work[8];
    schedule(block, words);
    memcpy(work, state, sizeof work);
    for (size_t i = 0; i < 64; i += 8) {
        mix(work, 0, round_constants[i] + words[i]);
        mix(work, 7, round_constants[i + 1] + words[i + 1]);
        mix(work, 6, round_constants[i + 2] + words[i + 2]);
        mix(work, 5, round_constants[i + 3] + words[i + 3]);
        mix(work, 4, round_constants[i + 4] + words[i + 4]);
        mix(work, 3, round_constants[i + 5] + words[i + 5]);
        mix(work, 2, round_constants[i + 6] + words[i + 6]);
        mix(work, 1, round_constants[i + 7] + words[i + 7]);
    }
    for (size_t i = 0; i < 8; i++) {
        state[i] += work[i];
    }
}

static void finish(uint32_t *state, struct text data)
{
    unsigned char tail[128];
    size_t rest = data.length % 64;
    size_t size = rest < 56 ? 64 : 128;
    memset(tail, 0, sizeof tail);
    if (rest > 0) {
        memcpy(tail, data.bytes + data.length - rest, rest);
    }
    tail[rest] = 0x80;
    unsigned long long bits = (unsigned long long)data.length * 8;
    for (size_t i = 0; i < 8; i++) {
        tail[size - 1 - i] = (unsigned char)(bits >> (8 * i));
    }
    for (size_t offset = 0; offset < size; offset += 64) {
        compress(state, tail + offset);
    }
}

void sha256_hex(struct buffer *out, struct text data)
{
    uint32_t state[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    size_t whole = data.length - data.length % 64;
    for (size_t offset = 0; offset < whole; offset += 64) {
        compress(state, (const unsigned char *)data.bytes + offset);
    }
    finish(state, data);
    for (size_t i = 0; i < 8; i++) {
        buffer_add_hex(out, state[i], 8);
    }
}

struct text sha256_text(struct arena *arena, struct text data)
{
    struct buffer digest;
    buffer_start(&digest, arena);
    sha256_hex(&digest, data);
    return buffer_text(&digest);
}
