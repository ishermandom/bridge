// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// Credit, with license texts, for the open-source work the site runs on and
// redistributes.

import ddsLicenseUrl from "../generated/dds/LICENSE.txt?url";
import saycbridgeLicenseUrl from "../../third_party/saycbridge/LICENSE?url";

export function Credits() {
  return (
    <footer className="credits muted small">
      Double-dummy solver: <a href="https://github.com/dds-bridge/dds">DDS</a>{" "}
      by Bo Haglund, Soren Hein and contributors (
      <a href={ddsLicenseUrl}>Apache-2.0</a>). Bidding: the knowledge-based
      bidder from{" "}
      <a href="https://github.com/eseidel/saycbridge">SAYC Bridge</a> by Eric
      Seidel and contributors (<a href={saycbridgeLicenseUrl}>BSD</a>), ported
      to Python 3. Python in the browser:{" "}
      <a href="https://github.com/pyodide/pyodide">Pyodide</a> (MPL-2.0).
    </footer>
  );
}
