# Project 11 - Tic Tac Toe Agent

A simple browser app where you play tic tac toe against an AI agent.

## Features
- Play as `X` or `O`
- Three AI difficulties:
   - `Easy`: random moves
   - `Medium`: mix of random and optimal moves
   - `Hard`: Minimax (unbeatable)
- Live score tracker (You, Agent, Draws)
- Score persistence across browser refreshes (localStorage)
- Mark and difficulty persistence across browser refreshes (localStorage)
- Responsive UI for desktop and mobile
- Instant restart with mark selection

## Run
No build step is required.

1. Open `index.html` directly in a browser

or

1. Start a static server in this folder, for example:
   - `npx serve .`
   - then open the URL shown in terminal

## Notes
- If you choose `O`, the agent (`X`) moves first.
- Minimax guarantees optimal play, so the best possible result is a draw.
