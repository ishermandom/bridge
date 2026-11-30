// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// The deal id in the page's URL, as `?deal=7fq2m9kc`, so a deal can be
// bookmarked, shared, and reached with the browser's back button.

import { isDealId } from "../game/seeds";

const DEAL_PARAMETER = "deal";

/** The deal id the page's URL names, if it names a well-formed one. */
export function dealIdFromUrl(): string | undefined {
  const id = new URL(window.location.href).searchParams.get(DEAL_PARAMETER);
  return id !== null && isDealId(id) ? id : undefined;
}

/** The page's URL for deal `id`, keeping its path and anything else. */
export function dealLink(id: string): string {
  const url = new URL(window.location.href);
  url.searchParams.set(DEAL_PARAMETER, id);
  return url.href;
}

/**
 * Points the page's URL at deal `id`: as a new history entry when the player
 * moves to another deal, or in place when the page first settles on one.
 */
export function showDealInUrl(id: string, entry: "push" | "replace"): void {
  const link = dealLink(id);
  if (link === window.location.href) {
    return;
  }
  if (entry === "push") {
    window.history.pushState(null, "", link);
  } else {
    window.history.replaceState(null, "", link);
  }
}
