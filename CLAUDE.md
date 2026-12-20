# Time Loop game (repo: hyperLoop)

A 2D top-down Pygame game, built step by step. The owner designs the game and gives
instructions; **Claude writes the Python code**. The owner will write the C port of the
final game themselves, so keep the code readable and well commented.

- **Design doc (source of truth for rules and the Build plan):**
  https://claude.ai/artifact/5g33H2zLpNE8cJ8tRcAWVd
- **GitHub:** https://github.com/PurnimaM-0012/hyperLoop

## How we work

1. Before building a step, Claude explains what it adds, why, the ideas it teaches,
   the files involved, and how to test it, and asks about open design choices.
2. Once the owner says go, Claude implements it, tests it headlessly, commits and
   pushes to GitHub, and updates the design doc's Build plan.
3. After each step, Claude summarises what changed and explains the next step.
4. The owner makes all design decisions; record new ones in the design doc.

## Run it

Python: `D:\Code_projects\Py\python\myvir\Scripts\python.exe` (Pygame 2.6.1 is installed there).

```
cd d:\github\time_loop_game
D:\Code_projects\Py\python\myvir\Scripts\Activate.ps1
python main.py
```

Keys in a level: WASD/arrows move, Q drop item, C use a utility, E unlock a door / read a terminal, X skip to the race,
Y/N answer "Race?", R race from the "cleared" screen, F5 save, Esc menu.
Start sequence: Enter next line, Space skip.
On the track: WASD drive, Space drift, Shift use weapon, Tab tuning panel, Esc give up, Enter leave results.
Debug keys: R reset loop, B +1 bag slot.

## Code map

| File | What it does |
|---|---|
| `main.py` | Window, `Game` object (fonts, progress, current scene), the game loop |
| `scenes.py` | `MenuScene` and `LevelScene` (timer, `reset_loop()`, portals, parts, HUD) |
| `level.py` | Loads levels from `levels/*.json`: areas (text maps), walls, parts, machine, portals, trap tiles (`l` laser, `o` mirror stand, `~` moat, `r` rope post), `robots` and `utilities`, each level's `track` (null = no race) and `loop_cap`; any number of areas, joined by the P `portal` pair and `links` (stairs/doorways); `lamps`; `Track` loads a race track: finish line, checkpoints, rival starts, waypoints |
| `traps.py` | Prison traps: `LaserGroup` + `MirrorStand`, the moat + `RopePost` bridges, `PoliceBot` (patrol route, 4-tile 60-degree view cone, line of sight, EMP stun) |
| `story.py` | `Intro` (start sequence: an NPC wakes you, names HELIOS-7, flees; a police bot's light in the distance), wall-drawing hints (sun, flask, light) |
| `puzzles.py` | `Lock` (door tiles + puzzle, optional `effect`) and the puzzles: `CodePuzzle` (keypad, fingerprint smudges), `MixPuzzle` (chemicals), `LensPuzzle` (mirrors + beam), `FlowPuzzle` (valves routing coolant and power), `DialPuzzle` (pick a setting), `BlueprintPuzzle` (order torn strips; no penalty), `GaugePuzzle` (calibrate dials by test runs that cost loop time), plus readable `Terminal`s (optionally showing signal `flags`); a lock may have a separate `station`; 3 wrong = loop resets |
| `production.py` | Remaking destroyed parts: `ProductionChain` of `Step`s at stations, used in order (a `persistent` step survives loops as a `Progress` flag); torn blueprint `Page`s to find |
| `dock.py` | Dock hazards: tides (`t` boards flooded 4 s in every 12), `Crane` (a container swinging across a walkway), container drawing, the Morse lamp (`morse_lit()`); `W` sea and `K` container stacks are solid tiles |
| `factory.py` | Manufacturing Unit hazards: conveyor belts (`e` `w` `n` `s` tiles; on tracks they shove cars sideways), `Press` (slams on a rhythm, red warning first), `RobotArm` (swings round a pivot) |
| `hazards.py` | Nuclear Plant hazards: `Dosimeter` (radiation `z` tiles), steam vents (`%`, bursting in a wave), the flooding basement (`f`), and the `Reactor` temperature (the second timer) |
| `utilities.py` | `Utility` bag item: owned for good once picked up (in `Progress.utilities`), back in the bag every loop, single-use per loop |
| `levels/` | Level files, `areas/` maps, and `tiles.json` (the tile legend: symbol -> solid, colour, image) |
| `player.py` | Movement with `dt`, axis-by-axis wall collision, `teleport()` |
| `bag.py` | Limited-slot inventory; items have `kind` and `persistent` |
| `machine.py` | `Part` (states ON_GROUND / CARRIED / INSTALLED, dropping) and `Machine` |
| `camera.py` | World -> screen coordinates, follows the player, clamps at map edges; smooth follow and screen shake for racing |
| `car.py` | Arcade car: angle + velocity, eased steering, grip/handbrake drift, grass slowdown, barrier bounce; damage = slow-downs (`bump()`, `take_hit()`), hit streak -> `broken` (half speed), mine spin-out; one weapon + ammo + cooldown; `bump_cars()` for car-to-car crashes |
| `rival.py` | `RivalDriver`: steers a rival car along the track's waypoints; the 6-tile, 15% coin-flip rubber band; when to shoot / drop mines; 50% chance a broken rival is repaired after 3 s |
| `weapons.py` | Mystery `Crate` (gun or mines, replaces your weapon), `Bullet` (path check against tunnelling), `Mine`, `use_weapon()`, `gun_hit()`, `mine_hit()` |
| `tuning.py` | Live tuning panel on the track (Tab); F6 writes `tuning.txt` |
| `levels/tracks/` | Race tracks as text maps (`=` start/finish line, digits `1` `2` `3` = checkpoints in order, `>` `v` `<` `^` arrows, `,` grass at 25% speed, `e` `w` `n` `s` conveyor strips), plus `rival_starts`, `waypoints` (with optional `alt` lanes), `crates`, `steam` and `drops` (containers cranes lower onto the road) |
| `time_loop.py` | The countdown and `format_time()` |
| `progress.py` | Persistent state (never touched by `reset_loop()`), saved to `save.json`; `best_bonus` per level, and `loop_length()` worked out from it; `flags` for things time can't undo (pages found, the chrono-alloy mould) |
| `settings.py` | Every tunable number and colour |

Key rule: **loop state** is reset by `reset_loop()`; **persistent state** lives only in `Progress`.

## Status

Steps 1-11 done (loop, movement, timer, parts, progress/saving, levels/menu, research
facility + portals + camera, bag, arcade car with live tuning, race rules: "Race? Y/N"
at the 40% mark with the timer paused, 1 lap with checkpoints, bonus = slot + time left,
best bonus per level, loop cap 160 s placeholder, skip to race, race after clearing;
rival AI with the same car settings; weapons: front gun and mines from mystery crates,
Shift fires, the rival shoots too; no health bar: hits slow a car (gun 25%/1.5 s, mine
spin + 60%/2 s, hard bump 20%/1 s), 4 hits each within 3 s (mine = 2) break it to half
speed; your repairs need scrap/fuel (later step), a broken rival is repaired 50% of the time).
Race rules: no race in the Prison (races start at the Research Facility); a bonus only
counts on the first visit to a level (replays are practice).
Step 13 done: the Prison redesigned (40 x 24) with traps and utilities: a laser corridor
(mirror shard on the stand switches the laser off for the loop), a poisonous moat (bedsheet
rope = 5 s bridge), 2 police robots (EMP from the charging station stuns robots within
3 tiles for 5 s). Any trap or being seen resets the loop. Owned utilities start each loop
in the bag (this level's only; locker later); used in the clearing loop = gone for good.
Step 14 done: the Prison's start sequence (a prisoner wakes you, names the machine
HELIOS-7, runs from a police bot; replays every loop, Space skips), the armoury door
keypad (code SUN7: S, U, N smudged; sun drawing in cell B; 7 from HELIOS-7; 3 wrong
= ambush, loop resets), and a dead robot on the moat island whose power cell (an EMP)
carries over into later levels if unused.
Step 15 done: locked doors are "locks" in the level file (door tiles + puzzle). Research
Facility: subject files on a terminal give the pump vault code 104; an optical bench (turn
4 mirrors, one right answer: \ \ / /) opens the Lens array room; a whiteboard formula
(R2 B4 G3) for the coolant mixer opens both Cryo cell doors. The Prison keypad is now a lock;
the dead robot was removed.
Step 16 done: Level 3, the Nuclear Plant (machine room + 48 x 30 plant). Control rod behind
radiation (hot corridor, safe nook, hot store: you must rest in the nook); Steam regulator past
a basement that floods at 25 s and a band of steam vents; Core coupling behind the valve
puzzle (open 1 3 5 6), which also cools the reactor and stops the flood. Reactor meltdown at
55 s of loop time unless cooled. Race track: the Cooling Ring, with steam bursts hiding the road.
Fix: a loop reset while a puzzle is open no longer crashes the game.
Step 17 done: Level 4, the Manufacturing Unit (machine room + 48 x 30 factory), no puzzles
yet. Chrono-alloy ingot at the end of the press line (ride the belt east on the presses'
wave; come back along the walkway beside it, waiting between presses); Field emitter across
the assembly hall's three swinging robot arms; Phase capacitor past belts that push you into
a band of presses. Race track: the Assembly Line, with conveyor strips shoving cars sideways.
Step 18 done: the factory's puzzles (the owner's "recreate destroyed parts" premise).
Chrono-alloy ingot: destroyed; make it again at 3 stations in order (production log + process
chart): mould press "Bar" (a chrono-alloy mould: persistent, survives loops), temper bath 650,
pour. Field emitter: vault keypad FE12B; the design document says 14 coil turns but was
tampered with (an engineer's note says 12 and that someone wanted HELIOS-7 to fail); a scorched
label gives class B. Phase capacitor: find 4 torn blueprint pages (one in the arm hall), order
the strips at the drafting table (lines must join: 7-3-9-1) to open the capacitor bay.
Step 19 done: a 4th factory machine, the capacitor fabricator (gauge calibration: 3 dials,
each test costs 1 s and shows how far off spec; target 6-2-8), so the Phase capacitor needs
the blueprint AND calibration. Level 5, the Dock (machine room + 48 x 30 dock), no puzzles
yet: Field stabiliser past cranes swinging across the container-yard aisles; Gyro housing at
the end of a tidal pier; Signal relay on the ship, past a crane over the pier and a tidal
gangway. Empty harbour master's office and warehouse wait for puzzles. Race track: the
Container Yard, where cranes drop containers into one lane of a split, then the other;
rivals pick the open lane. HUD key hints moved to the top row.
Step 20 done: the Dock rebuilt as a building with two floors and two extra places. Top floor:
entrance (portal), harbour master's office (signal flag chart), warehouse (cargo manifest),
canteen/lockers, customs, stairs down. Ground floor (quay): stairs up, the container yard with
its cranes, tidal piers, the weighbridge office, a hatch into the ship, the breakwater (tidal)
to the lighthouse. Ship: crew quarters, galley, engine room, cargo hold, bridge, and the
captain's cabin. Lighthouse: a lamp flashing HELM in Morse, a Morse chart, the keeper's log.
Puzzles: Field stabiliser in container TRK 5530 (the manifest says 8,000 kg of fish, the
weighbridge says 9,350); Gyro housing in a tool crate (the mast's flags read TIDE with the
chart); Signal relay in the captain's cabin (HELM, from the lamp). The captain's log reveals
the saboteur's motive. Level files are read as UTF-8.
Next: to be decided with the owner (town movement: sneak/dash; NPCs; the language puzzles;
levels after the Research Facility). Later: repairs/fuel/salvage. See the design doc.

## Conventions

- Beginner-friendly code with comments explaining *why*.
- Numbers go in `settings.py`; level content goes in `levels/`.
- Test headlessly with `SDL_VIDEODRIVER=dummy`. Don't touch the owner's `save.json`.
