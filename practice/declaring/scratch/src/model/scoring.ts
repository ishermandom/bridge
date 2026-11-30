// Copyright 2026 Ilya Sherman (ishermandom@)
// SPDX-License-Identifier: MIT

// Duplicate bridge scoring for one contract's result.

import { Contract, Doubling, Strain } from "./auction";

/**
 * The declaring side's duplicate score: positive when the contract makes,
 * negative when it fails. For example, 4♠ making 5 not vulnerable scores 450,
 * and 3NT down 2 vulnerable scores -200.
 */
export function duplicateScore(
  contract: Contract,
  tricksTaken: number,
  isVulnerable: boolean,
): number {
  const tricksNeeded = contract.level + 6;
  const multiplier = { "": 1, X: 2, XX: 4 }[contract.doubling];

  if (tricksTaken < tricksNeeded) {
    return -undertrickPenalty(
      tricksNeeded - tricksTaken,
      contract.doubling,
      isVulnerable,
    );
  }

  const trickValue =
    contract.strain === Strain.Clubs || contract.strain === Strain.Diamonds
      ? 20
      : 30;
  const notrumpBonus = contract.strain === Strain.NoTrump ? 10 : 0;
  const contractPoints =
    (contract.level * trickValue + notrumpBonus) * multiplier;

  const isGame = contractPoints >= 100;
  const gameOrPartscoreBonus = isGame ? (isVulnerable ? 500 : 300) : 50;
  const slamBonus =
    contract.level === 7
      ? isVulnerable
        ? 1500
        : 1000
      : contract.level === 6
        ? isVulnerable
          ? 750
          : 500
        : 0;
  const insultBonus = { "": 0, X: 50, XX: 100 }[contract.doubling];

  const overtricks = tricksTaken - tricksNeeded;
  const overtrickValue =
    contract.doubling === Doubling.Undoubled
      ? trickValue
      : (isVulnerable ? 200 : 100) * (multiplier / 2);

  return (
    contractPoints +
    gameOrPartscoreBonus +
    slamBonus +
    insultBonus +
    overtricks * overtrickValue
  );
}

function undertrickPenalty(
  undertricks: number,
  doubling: Doubling,
  isVulnerable: boolean,
): number {
  if (doubling === Doubling.Undoubled) {
    return undertricks * (isVulnerable ? 100 : 50);
  }
  // Doubled penalties per undertrick: the first, the second and third, then
  // each one after; redoubling twice these.
  const perTrick = isVulnerable ? [200, 300, 300] : [100, 200, 200];
  const laterTrick = 300;
  let penalty = 0;
  for (let i = 0; i < undertricks; i++) {
    penalty += i < perTrick.length ? perTrick[i] : laterTrick;
  }
  return doubling === Doubling.Redoubled ? penalty * 2 : penalty;
}
