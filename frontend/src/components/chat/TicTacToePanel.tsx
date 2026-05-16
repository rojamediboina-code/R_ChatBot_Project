import { useMemo, useState } from "react";

type Mark = "X" | "O";
type Cell = Mark | "";
type Difficulty = "easy" | "medium" | "hard";

const WIN_LINES: Array<[number, number, number]> = [
  [0, 1, 2],
  [3, 4, 5],
  [6, 7, 8],
  [0, 3, 6],
  [1, 4, 7],
  [2, 5, 8],
  [0, 4, 8],
  [2, 4, 6],
];

function getWinner(board: Cell[]): Mark | null {
  for (const [a, b, c] of WIN_LINES) {
    if (board[a] && board[a] === board[b] && board[b] === board[c]) {
      return board[a];
    }
  }
  return null;
}

function getWinningLine(board: Cell[]): [number, number, number] | null {
  for (const [a, b, c] of WIN_LINES) {
    if (board[a] && board[a] === board[b] && board[b] === board[c]) {
      return [a, b, c];
    }
  }
  return null;
}

function isDraw(board: Cell[]): boolean {
  return board.every((cell) => cell !== "") && !getWinner(board);
}

function getAvailableMoves(board: Cell[]): number[] {
  return board
    .map((cell, idx) => (cell === "" ? idx : -1))
    .filter((idx) => idx >= 0);
}

function getRandomMove(board: Cell[]): number {
  const options = getAvailableMoves(board);
  if (options.length === 0) return -1;
  return options[Math.floor(Math.random() * options.length)];
}

function minimax(board: Cell[], current: Mark, agent: Mark, player: Mark, depth = 0): { index: number; score: number } {
  const winner = getWinner(board);
  if (winner === agent) return { index: -1, score: 10 - depth };
  if (winner === player) return { index: -1, score: depth - 10 };
  if (board.every((c) => c !== "")) return { index: -1, score: 0 };

  const moves: Array<{ index: number; score: number }> = [];

  for (let i = 0; i < board.length; i += 1) {
    if (board[i] !== "") continue;

    board[i] = current;
    const next: Mark = current === agent ? player : agent;
    const result = minimax(board, next, agent, player, depth + 1);
    moves.push({ index: i, score: result.score });
    board[i] = "";
  }

  if (current === agent) {
    return moves.reduce((best, move) => (move.score > best.score ? move : best), {
      index: -1,
      score: -Infinity,
    });
  }

  return moves.reduce((best, move) => (move.score < best.score ? move : best), {
    index: -1,
    score: Infinity,
  });
}

function pickAgentMove(board: Cell[], difficulty: Difficulty, agent: Mark, player: Mark): number {
  if (difficulty === "easy") {
    return getRandomMove(board);
  }

  if (difficulty === "medium" && Math.random() > 0.65) {
    return getRandomMove(board);
  }

  return minimax([...board], agent, agent, player).index;
}

interface Scores {
  player: number;
  agent: number;
  draw: number;
}

const INITIAL_BOARD: Cell[] = Array(9).fill("");

export function TicTacToePanel() {
  const [playerMark, setPlayerMark] = useState<Mark>("X");
  const [difficulty, setDifficulty] = useState<Difficulty>("hard");
  const [board, setBoard] = useState<Cell[]>(INITIAL_BOARD);
  const [turn, setTurn] = useState<Mark>("X");
  const [scores, setScores] = useState<Scores>({ player: 0, agent: 0, draw: 0 });

  const agentMark: Mark = playerMark === "X" ? "O" : "X";
  const winner = useMemo(() => getWinner(board), [board]);
  const winningLine = useMemo(() => getWinningLine(board), [board]);
  const winningSet = useMemo(() => new Set(winningLine ?? []), [winningLine]);
  const draw = useMemo(() => isDraw(board), [board]);
  const gameOver = Boolean(winner || draw);

  const status = winner
    ? winner === playerMark
      ? "You win!"
      : "Agent wins."
    : draw
      ? "Draw game."
      : turn === playerMark
        ? "Your turn."
        : "Agent is thinking...";

  function newRound(nextPlayerMark: Mark = playerMark, nextDifficulty: Difficulty = difficulty) {
    const nextAgent = nextPlayerMark === "X" ? "O" : "X";
    const freshBoard: Cell[] = Array(9).fill("");
    setBoard(freshBoard);
    setTurn("X");

    if (nextAgent === "X") {
      const firstMove = pickAgentMove(freshBoard, nextDifficulty, nextAgent, nextPlayerMark);
      if (firstMove >= 0) {
        const afterFirst = [...freshBoard];
        afterFirst[firstMove] = nextAgent;
        setBoard(afterFirst);
      }
      setTurn(nextPlayerMark);
    }
  }

  function updateScores(nextBoard: Cell[]) {
    const nextWinner = getWinner(nextBoard);
    const nextDraw = isDraw(nextBoard);

    if (nextWinner === playerMark) {
      setScores((prev) => ({ ...prev, player: prev.player + 1 }));
    } else if (nextWinner === agentMark) {
      setScores((prev) => ({ ...prev, agent: prev.agent + 1 }));
    } else if (nextDraw) {
      setScores((prev) => ({ ...prev, draw: prev.draw + 1 }));
    }
  }

  function handleMove(idx: number) {
    if (board[idx] || gameOver || turn !== playerMark) return;

    const afterPlayer = [...board];
    afterPlayer[idx] = playerMark;

    if (getWinner(afterPlayer) || isDraw(afterPlayer)) {
      setBoard(afterPlayer);
      setTurn(agentMark);
      updateScores(afterPlayer);
      return;
    }

    const aiIndex = pickAgentMove(afterPlayer, difficulty, agentMark, playerMark);
    if (aiIndex >= 0) {
      afterPlayer[aiIndex] = agentMark;
    }

    setBoard(afterPlayer);
    setTurn(playerMark);

    if (getWinner(afterPlayer) || isDraw(afterPlayer)) {
      updateScores(afterPlayer);
    }
  }

  function resetScore() {
    setScores({ player: 0, agent: 0, draw: 0 });
  }

  const statusTone = winner
    ? winner === playerMark
      ? "border-emerald-200 bg-emerald-50 text-emerald-800"
      : "border-rose-200 bg-rose-50 text-rose-800"
    : draw
      ? "border-amber-200 bg-amber-50 text-amber-800"
      : turn === playerMark
        ? "border-sky-200 bg-sky-50 text-sky-800"
        : "border-violet-200 bg-violet-50 text-violet-800";

  return (
    <div className="relative flex h-full flex-col overflow-y-auto bg-gradient-to-br from-sky-100 via-slate-100 to-emerald-100 p-6">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_top_left,rgba(255,255,255,0.7),transparent_45%),radial-gradient(circle_at_bottom_right,rgba(56,189,248,0.15),transparent_40%)]" />

      <div className="relative mx-auto w-full max-w-xl rounded-3xl border border-white/70 bg-white/85 p-5 shadow-[0_20px_60px_-30px_rgba(15,23,42,0.55)] backdrop-blur-sm md:p-6">
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight text-slate-900">Tic Tac Toe</h2>
            <p className="mt-1 text-sm text-slate-600">Play against the built-in agent with adjustable difficulty.</p>
          </div>
          <span className="rounded-full border border-cyan-200 bg-cyan-50 px-3 py-1 text-xs font-semibold text-cyan-800">
            VS Agent
          </span>
        </div>

        <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <label className="flex flex-col gap-1 text-sm text-slate-700">
            Your mark
            <select
              value={playerMark}
              onChange={(e) => {
                const next = e.target.value as Mark;
                setPlayerMark(next);
                newRound(next, difficulty);
              }}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm outline-none transition focus:border-cyan-400 focus:ring-2 focus:ring-cyan-100"
            >
              <option value="X">X (first)</option>
              <option value="O">O (second)</option>
            </select>
          </label>

          <label className="flex flex-col gap-1 text-sm text-slate-700">
            Difficulty
            <select
              value={difficulty}
              onChange={(e) => {
                const next = e.target.value as Difficulty;
                setDifficulty(next);
                newRound(playerMark, next);
              }}
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm outline-none transition focus:border-cyan-400 focus:ring-2 focus:ring-cyan-100"
            >
              <option value="easy">Easy</option>
              <option value="medium">Medium</option>
              <option value="hard">Hard</option>
            </select>
          </label>

          <button
            type="button"
            onClick={() => newRound()}
            className="self-end rounded-lg bg-gradient-to-r from-cyan-600 to-blue-600 px-3 py-2 text-sm font-semibold text-white shadow-sm transition hover:from-cyan-700 hover:to-blue-700"
          >
            New Game
          </button>
        </div>

        <div className={`mt-4 rounded-lg border px-3 py-2 text-sm font-semibold transition ${statusTone}`}>
          {status}
        </div>

        <div className="mt-4 grid grid-cols-2 items-center gap-2 rounded-xl border border-slate-200 bg-slate-50/80 px-3 py-3 text-sm sm:grid-cols-4">
          <p className="font-semibold text-slate-700">You: <span className="text-sky-700">{scores.player}</span></p>
          <p className="font-semibold text-slate-700">Agent: <span className="text-rose-700">{scores.agent}</span></p>
          <p className="font-semibold text-slate-700">Draws: <span className="text-amber-700">{scores.draw}</span></p>
          <button
            type="button"
            onClick={resetScore}
            className="justify-self-end rounded-md border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700 transition hover:bg-slate-100"
          >
            Reset Score
          </button>
        </div>

        <div className={`mx-auto mt-4 grid w-full max-w-[360px] grid-cols-3 gap-1.5 rounded-2xl bg-slate-900/5 p-1.5 ${winner === agentMark ? "ttt-board-loss" : ""}`}>
          {board.map((cell, idx) => (
            <button
              key={`cell-${idx}`}
              type="button"
              onClick={() => handleMove(idx)}
              disabled={Boolean(cell) || gameOver || turn !== playerMark}
              className={`aspect-square rounded-lg border text-3xl font-black shadow-sm transition duration-150 disabled:cursor-not-allowed disabled:opacity-80 md:text-[2rem] ${
                cell === "X"
                  ? "border-cyan-300 bg-cyan-50 text-cyan-700"
                  : cell === "O"
                    ? "border-rose-300 bg-rose-50 text-rose-700"
                    : "border-slate-300 bg-white text-slate-600 hover:-translate-y-0.5 hover:bg-slate-50"
              } ${winningSet.has(idx) ? "ring-2 ring-emerald-400 ring-offset-1" : ""} ${cell ? "ttt-mark-pop" : ""}`}
            >
              {cell}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
