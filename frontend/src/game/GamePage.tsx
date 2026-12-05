/*
 * frontend/src/game/GamePage.tsx - #/game: the full-scale island (GameScene) with the HUD (GameHud) on top.
 * Entered by clicking the island on the cover page; frontend only, no backend calls.
 */
import { Suspense, useState } from "react";
import GameHud from "./GameHud";
import GameScene from "./GameScene";

export default function GamePage({ onExit }: { onExit: () => void }) {
  const [lost, setLost] = useState(false);
  return (
    <main className="gamepage" aria-label="Strategy game">
      <div className="gamefade" />
      {lost ? (
        <div className="loading">The graphics card dropped the 3D view. <button onClick={() => setLost(false)}>Try again</button></div>
      ) : (
        <Suspense fallback={<div className="loading">Landing on the island…</div>}>
          <GameScene onContextLost={() => setLost(true)} />
        </Suspense>
      )}
      <GameHud onExit={onExit} />
    </main>
  );
}
