// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// Deal ids, and the seeded randomness derived from them.
//
// A deal id names a deal: it seeds the shuffle, the dealer, and the
// vulnerability, and together with the cards played so far it seeds every
// robot decision. So the same id gives the same deal, the same auction, and
// the same robot answers to the same plays, on any machine. For example,
// `seededRandom("7fq2m9kc/deal")` always yields the same sequence.

import { cardKey } from "../model/cards";
import { Play } from "../model/play";

/** Crockford's base-32 alphabet: digits and letters, minus i, l, o, and u. */
const ID_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz";
const ID_LENGTH = 8;

/** What a typed or linked id may look like: short, and safe in a URL. */
const ID_PATTERN = /^[A-Za-z0-9-]{1,40}$/;

/** A fresh random id, such as `7fq2m9kc`: eight characters, 40 bits. */
export function newDealId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(ID_LENGTH));
  // 256 is a multiple of 32, so taking each byte modulo 32 stays uniform.
  return Array.from(bytes, (byte) => ID_ALPHABET[byte % 32]).join("");
}

export function isDealId(text: string): boolean {
  return ID_PATTERN.test(text);
}

/**
 * The id to try after `id` when its deal is passed out, `attempt` steps on.
 * Passed-out deals are skipped, and the board finally played carries its own
 * id, so a link to it never depends on the bidder passing out the ones
 * before it.
 */
export function derivedDealId(id: string, attempt: number): string {
  const random = seededRandom(`${id}/redeal/${attempt}`);
  return Array.from(
    { length: ID_LENGTH },
    () => ID_ALPHABET[Math.floor(random() * 32)],
  ).join("");
}

/**
 * A random source fully determined by `seed`: uniform numbers in [0, 1).
 *
 * The seed is hashed with cyrb128 into the 128-bit state of sfc32, a small
 * generator that passes standard statistical tests; both are from bryc's
 * public-domain collection (github.com/bryc/code, jshash/PRNGs.md).
 */
export function seededRandom(seed: string): () => number {
  let [a, b, c, d] = hash128(seed);
  return () => {
    const t = (((a + b) | 0) + d) | 0;
    d = (d + 1) | 0;
    a = b ^ (b >>> 9);
    b = (c + (c << 3)) | 0;
    c = (c << 21) | (c >>> 11);
    c = (c + t) | 0;
    return (t >>> 0) / 4294967296;
  };
}

/** cyrb128: a 128-bit hash of `text`, as four 32-bit words. */
function hash128(text: string): [number, number, number, number] {
  let h1 = 1779033703;
  let h2 = 3144134277;
  let h3 = 1013904242;
  let h4 = 2773480762;
  for (let i = 0; i < text.length; i++) {
    const code = text.charCodeAt(i);
    h1 = h2 ^ Math.imul(h1 ^ code, 597399067);
    h2 = h3 ^ Math.imul(h2 ^ code, 2869860233);
    h3 = h4 ^ Math.imul(h3 ^ code, 951274213);
    h4 = h1 ^ Math.imul(h4 ^ code, 2716044179);
  }
  h1 = Math.imul(h3 ^ (h1 >>> 18), 597399067);
  h2 = Math.imul(h4 ^ (h2 >>> 22), 2869860233);
  h3 = Math.imul(h1 ^ (h3 >>> 17), 951274213);
  h4 = Math.imul(h2 ^ (h4 >>> 19), 2716044179);
  h1 ^= h2 ^ h3 ^ h4;
  h2 ^= h1;
  h3 ^= h1;
  h4 ^= h1;
  return [h1 >>> 0, h2 >>> 0, h3 >>> 0, h4 >>> 0];
}

/**
 * The seed for a robot's decision: the deal id plus every card played so far,
 * so the same play always meets the same answer, after an undo or on another
 * machine. For example, `7fq2m9kc/defense/SAH2` after the ♠A and ♥2.
 */
export function defenseSeed(dealId: string, play: Play): string {
  const cardsPlayed = play.plays.map((played) => cardKey(played.card));
  return `${dealId}/defense/${cardsPlayed.join("")}`;
}
