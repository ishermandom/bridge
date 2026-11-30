// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// The auction as a grid with a column per seat, West first as bridge sites
// lay it out. Pointing at or tapping a call shows what the bidder meant by it,
// on a line under the grid.

import { useState } from "react";
import { AuctionCall, formatCall } from "../model/auction";
import { SEAT_NAMES, Seat } from "../model/cards";

const COLUMN_ORDER = [Seat.West, Seat.North, Seat.East, Seat.South];
const STRAIN_LETTERS = ["S", "H", "D", "C", "N"];

interface AuctionViewProps {
  readonly auction: readonly AuctionCall[];
  readonly dealer: Seat;
}

export function AuctionView({ auction, dealer }: AuctionViewProps) {
  const [focused, setFocused] = useState<AuctionCall>();

  // Blank cells before the dealer's first call, so each call sits under its
  // seat's column.
  const leadingBlanks = COLUMN_ORDER.indexOf(dealer);
  const cells: (AuctionCall | undefined)[] = [
    ...Array.from({ length: leadingBlanks }, () => undefined),
    ...auction,
  ];
  return (
    <section className="auction-section">
      <table className="auction" onMouseLeave={() => setFocused(undefined)}>
        <thead>
          <tr>
            {COLUMN_ORDER.map((seat) => (
              <th key={seat}>{SEAT_NAMES[seat]}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Array.from({ length: Math.ceil(cells.length / 4) }, (_, row) => (
            <tr key={row}>
              {cells.slice(row * 4, row * 4 + 4).map((entry, column) => (
                <td
                  key={column}
                  className={[
                    entry?.explanation ? "explained" : "",
                    entry !== undefined && entry === focused ? "focused" : "",
                  ].join(" ")}
                  onMouseEnter={() => setFocused(entry)}
                  onClick={() => setFocused(entry)}
                >
                  {entry ? <CallText entry={entry} /> : ""}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="call-meaning">
        {focused?.explanation ? (
          <>
            <span className="call-meaning-call">
              {SEAT_NAMES[focused.seat]} <CallText entry={focused} />
            </span>{" "}
            {focused.explanation}
          </>
        ) : (
          <span className="muted">
            Point at or tap a call to see what it shows.
          </span>
        )}
      </p>
    </section>
  );
}

function CallText({ entry }: { readonly entry: AuctionCall }) {
  const text = formatCall(entry.call);
  if (entry.call.kind !== "bid") {
    return <span className={`call-${entry.call.kind}`}>{text}</span>;
  }
  return (
    <span className={`suit-${STRAIN_LETTERS[entry.call.strain]}`}>{text}</span>
  );
}
