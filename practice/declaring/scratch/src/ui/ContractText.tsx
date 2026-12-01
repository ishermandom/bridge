// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

import { Contract, STRAIN_SYMBOLS, strainLetter } from "../model/auction";

/** A contract such as 4♠X, with the strain's symbol in its suit's color. */
export function ContractText({ contract }: { readonly contract: Contract }) {
  return (
    <>
      {contract.level}
      <span className={`suit-${strainLetter(contract.strain)}`}>
        {STRAIN_SYMBOLS[contract.strain]}
      </span>
      {contract.doubling}
    </>
  );
}
