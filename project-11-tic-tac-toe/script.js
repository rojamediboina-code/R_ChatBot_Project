const WIN_LINES = [
  [0, 1, 2],
  [3, 4, 5],
  [6, 7, 8],
  [0, 3, 6],
  [1, 4, 7],
  [2, 5, 8],
  [0, 4, 8],
  [2, 4, 6],
];

const boardEl = document.getElementById("board");
const statusEl = document.getElementById("status-text");
const markSelect = document.getElementById("player-mark");
const difficultySelect = document.getElementById("difficulty");
const newGameBtn = document.getElementById("new-game");
const playerScoreEl = document.getElementById("player-score");
const agentScoreEl = document.getElementById("agent-score");
const drawScoreEl = document.getElementById("draw-score");
const resetScoreBtn = document.getElementById("reset-score");
const SCORE_STORAGE_KEY = "tic_tac_toe_scores_v1";
const SETTINGS_STORAGE_KEY = "tic_tac_toe_settings_v1";

const state = {
  board: Array(9).fill(""),
  player: "X",
  agent: "O",
  turn: "X",
  difficulty: "hard",
  isOver: false,
  resultRecorded: false,
  scores: {
    player: 0,
    agent: 0,
    draw: 0,
  },
};

function getWinner(board) {
  for (const [a, b, c] of WIN_LINES) {
    if (board[a] && board[a] === board[b] && board[b] === board[c]) {
      return board[a];
    }
  }
  return null;
}

function isDraw(board) {
  return board.every((cell) => cell !== "") && !getWinner(board);
}

function getAvailableMoves(board) {
  return board
    .map((cell, idx) => (cell === "" ? idx : -1))
    .filter((idx) => idx >= 0);
}

function getRandomMove(board) {
  const options = getAvailableMoves(board);
  if (options.length === 0) return -1;
  return options[Math.floor(Math.random() * options.length)];
}

function createBoard() {
  boardEl.innerHTML = "";
  for (let i = 0; i < 9; i += 1) {
    const cell = document.createElement("button");
    cell.className = "cell";
    cell.type = "button";
    cell.dataset.index = String(i);
    cell.setAttribute("role", "gridcell");
    cell.setAttribute("aria-label", `Cell ${i + 1}`);
    cell.addEventListener("click", onCellClick);
    boardEl.appendChild(cell);
  }
}

function render() {
  const cells = boardEl.querySelectorAll(".cell");
  cells.forEach((cell, idx) => {
    const mark = state.board[idx];
    cell.textContent = mark;
    cell.disabled = Boolean(mark) || state.isOver || state.turn !== state.player;
    cell.classList.toggle("x", mark === "X");
    cell.classList.toggle("o", mark === "O");
  });

  const winner = getWinner(state.board);
  if (winner) {
    state.isOver = true;
    if (!state.resultRecorded) {
      if (winner === state.player) {
        state.scores.player += 1;
      } else {
        state.scores.agent += 1;
      }
      state.resultRecorded = true;
      persistScores();
      renderScores();
    }
    statusEl.textContent = winner === state.player ? "You win!" : "Agent wins.";
    return;
  }

  if (isDraw(state.board)) {
    state.isOver = true;
    if (!state.resultRecorded) {
      state.scores.draw += 1;
      state.resultRecorded = true;
      persistScores();
      renderScores();
    }
    statusEl.textContent = "Draw game.";
    return;
  }

  statusEl.textContent =
    state.turn === state.player ? "Your turn." : "Agent is thinking...";
}

function minimax(board, current, agent, player, depth = 0) {
  const winner = getWinner(board);
  if (winner === agent) {
    return { score: 10 - depth };
  }
  if (winner === player) {
    return { score: depth - 10 };
  }
  if (board.every((c) => c !== "")) {
    return { score: 0 };
  }

  const moves = [];
  for (let i = 0; i < board.length; i += 1) {
    if (board[i] !== "") continue;

    board[i] = current;
    const next = current === agent ? player : agent;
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

function getAgentMove() {
  if (state.difficulty === "easy") {
    return getRandomMove(state.board);
  }

  if (state.difficulty === "medium") {
    const shouldPlayBest = Math.random() < 0.65;
    if (!shouldPlayBest) {
      return getRandomMove(state.board);
    }
  }

  const best = minimax([...state.board], state.agent, state.agent, state.player);
  return best.index;
}

function renderScores() {
  playerScoreEl.textContent = String(state.scores.player);
  agentScoreEl.textContent = String(state.scores.agent);
  drawScoreEl.textContent = String(state.scores.draw);
}

function persistScores() {
  try {
    localStorage.setItem(SCORE_STORAGE_KEY, JSON.stringify(state.scores));
  } catch {
    // Ignore storage failures so gameplay still works.
  }
}

function loadScores() {
  try {
    const raw = localStorage.getItem(SCORE_STORAGE_KEY);
    if (!raw) return;

    const parsed = JSON.parse(raw);
    if (
      typeof parsed?.player === "number" &&
      typeof parsed?.agent === "number" &&
      typeof parsed?.draw === "number"
    ) {
      state.scores.player = parsed.player;
      state.scores.agent = parsed.agent;
      state.scores.draw = parsed.draw;
    }
  } catch {
    // Ignore invalid storage content and keep default scores.
  }
}

function persistSettings() {
  const settings = {
    player: markSelect.value,
    difficulty: difficultySelect.value,
  };

  try {
    localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(settings));
  } catch {
    // Ignore storage failures so gameplay still works.
  }
}

function loadSettings() {
  try {
    const raw = localStorage.getItem(SETTINGS_STORAGE_KEY);
    if (!raw) return;

    const parsed = JSON.parse(raw);
    if (parsed?.player === "X" || parsed?.player === "O") {
      markSelect.value = parsed.player;
    }

    if (["easy", "medium", "hard"].includes(parsed?.difficulty)) {
      difficultySelect.value = parsed.difficulty;
    }
  } catch {
    // Ignore invalid storage content and keep default settings.
  }
}

function doAgentMove() {
  if (state.isOver || state.turn !== state.agent) return;

  const index = getAgentMove();
  if (index >= 0) {
    state.board[index] = state.agent;
  }
  state.turn = state.player;
  render();
}

function onCellClick(event) {
  const idx = Number(event.currentTarget.dataset.index);
  if (Number.isNaN(idx) || state.board[idx] || state.turn !== state.player || state.isOver) {
    return;
  }

  state.board[idx] = state.player;
  state.turn = state.agent;
  render();

  if (!state.isOver) {
    setTimeout(doAgentMove, 250);
  }
}

function startGame() {
  persistSettings();
  state.player = markSelect.value;
  state.agent = state.player === "X" ? "O" : "X";
  state.difficulty = difficultySelect.value;
  state.board = Array(9).fill("");
  state.turn = "X";
  state.isOver = false;
  state.resultRecorded = false;

  render();

  if (state.turn === state.agent) {
    setTimeout(doAgentMove, 250);
  }
}

function resetScores() {
  state.scores.player = 0;
  state.scores.agent = 0;
  state.scores.draw = 0;
  persistScores();
  renderScores();
}

newGameBtn.addEventListener("click", startGame);
markSelect.addEventListener("change", startGame);
difficultySelect.addEventListener("change", startGame);
resetScoreBtn.addEventListener("click", resetScores);

createBoard();
loadScores();
loadSettings();
renderScores();
startGame();
