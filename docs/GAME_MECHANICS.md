# TurretDefense Game Mechanics

_Documentation extracted from game analysis and codebase inspection._

## Overview

TurretDefense is a tower defense game hosted on Reddit (r/TurretDefense). Players place turrets on a grid to defend against waves of enemies. The goal is to survive as many waves as possible while maximizing score.

## Game Interface

### Main Menu
- **START GAME** - Begin a new game session
- **HOW TO PLAY** - View game instructions
- **RESEARCH LAB** - Spend prestige points on permanent upgrades
- **ACHIEVEMENTS** - View unlocked achievements
- **LEADERBOARD** - View high scores

### In-Game UI
- **Money** - Current currency for buying/upgrading turrets (shown with $ prefix)
- **Health** - Lives remaining (heart icon)
- **Wave** - Current wave number
- **Score** - Total points earned
- **Speed Controls** - 0x (paused), 1x (normal), 2x (fast), 3x (fastest)

### Grid
- 28x20 cell playable grid (30x22 full battlefield including borders)
- Turrets block enemy movement and attack nearby enemies
- Enemies follow paths toward the core/base
- Strategic maze building extends enemy travel distance

---

## Tower Types

### Cryo Emitter (CRYO)
- **Cost**: $50
- **Color**: Blue/Cyan
- **Role**: Crowd control, slowing enemies
- **Best For**: Early game, creating chokepoints
- **Strategy**: Place near maze entrances to slow incoming waves

### Scatter Shot / Pulse Cannon (SCATTER)
- **Cost**: $75
- **Color**: Yellow/Gold
- **Role**: Area damage, early defense
- **Best For**: Early game (waves 1-30)
- **Strategy**: Primary DPS tower in early waves, good coverage

### Laser Turret (LASER)
- **Cost**: $100
- **Color**: Red
- **Role**: Single-target high damage
- **Best For**: Mid game (waves 30-100)
- **Strategy**: Focus fire on tough enemies, combine with slowing towers

### Plasma Mortar (PLASMA)
- **Cost**: $150
- **Color**: Purple
- **Role**: Area of effect damage
- **Best For**: Mid to late game
- **Strategy**: Place to hit grouped enemies, unlockable via prestige
- **Note**: May require PLASMA_MORTAR prestige upgrade to unlock

### Temporal Field (TEMPORAL)
- **Cost**: $200
- **Color**: Cyan/Teal
- **Role**: Time manipulation, extreme slowdown
- **Best For**: Mid to late game (priority upgrade target)
- **Strategy**: Strategic placement to maximize enemy time in kill zones

### Moat / Fire Pit (MOAT)
- **Cost**: $300
- **Color**: Orange/Fire
- **Role**: Persistent damage zone
- **Best For**: Late game (waves 100+)
- **Strategy**: Place along paths for continuous damage over time

### Singularity Tower (Theoretical)
- **Status**: High-tier tower, possibly prestige-locked
- **Role**: Likely gravity/pull effects or massive damage
- **Note**: Not yet implemented in current bot codebase

---

## Game Phases

### Early Game (Waves 1-30)
- **Focus**: Establish maze structure
- **Priority Turrets**: SCATTER, CRYO
- **Strategy**:
  - Build initial defenses with cheap turrets
  - Create a maze to extend enemy path length
  - Aim for 10+ turrets to form a solid maze

### Mid Game (Waves 30-100)
- **Focus**: Upgrade existing turrets, add DPS
- **Priority Turrets**: LASER, TEMPORAL, PLASMA
- **Strategy**:
  - Upgrade key turrets for increased damage
  - Add TEMPORAL towers to create kill zones
  - Use LASER for tough individual enemies

### Late Game (Waves 100+)
- **Focus**: Maximize damage output
- **Priority Turrets**: MOAT, TEMPORAL, PLASMA
- **Strategy**:
  - MOAT towers for persistent path damage
  - Keep TEMPORAL towers upgraded for slowdown
  - Dense turret placement for maximum coverage

---

## Prestige System

Prestige points are earned at the end of each run based on performance. These are spent in the **Research Lab** for permanent upgrades.

### Upgrade Categories

#### Tower Unlocks
- **PLASMA_MORTAR** - Unlocks the Plasma Mortar turret

#### Damage Upgrades
- **DAMAGE_1** - +10% damage to all turrets
- **DAMAGE_2** - +15% damage to all turrets
- **DAMAGE_3** - +20% damage to all turrets

#### Slow/Utility Upgrades
- **SLOW_1** - Increased slow effect on enemies
- **SLOW_2** - Further slow enhancement
- **SLOW_3** - Maximum slow potency

#### Range Upgrades
- **RANGE_1** - +1 tile turret range
- **RANGE_2** - +2 tile turret range

#### Economy Upgrades
- **INCOME_1** - +10% money from kills
- **INCOME_2** - +20% money from kills

#### Health Upgrades
- **HEALTH_1** - +10 starting health
- **HEALTH_2** - +20 starting health

---

## Strategy Guide

### Maze Building
1. Identify the core/base position (center of grid)
2. Build a ring of turrets around the core with one opening
3. Extend the maze to force enemies into a longer path
4. Leave exactly one path open - blocking all paths may fail the level

### Turret Placement
1. Place CRYO towers at maze entrance for initial slow
2. Fill maze interior with SCATTER/LASER for damage
3. Add TEMPORAL towers at strategic chokepoints
4. Use MOAT along long straightaways in late game

### Resource Management
- Don't spend all money - keep reserve for emergencies
- Upgrade existing turrets before placing new ones (late game)
- Use 2x speed when health is above 80%
- Pause (0x speed) to plan placements

### Wave Survival
- **Speed**: Increase speed (2x) when safe to farm faster
- **Pause**: Use 0x speed to plan during difficult waves
- **Upgrade Priority**: Upgrade high-value turrets over placing new cheap ones

---

## Technical Notes

### Grid Coordinates
- Playable grid is 28x20 (0-27 for x, 0-19 for y)
- Full battlefield is 30x22 (includes border/UI elements)
- Origin (0,0) is top-left corner
- Core typically located at grid center (14, 10)

### Color Detection (for bot)
| Turret | RGB Range |
|--------|-----------|
| CRYO | (100-150, 150-200, 200-255) Blue |
| SCATTER | (200-255, 180-220, 0-100) Yellow |
| LASER | (200-255, 50-100, 50-100) Red |
| PLASMA | (150-200, 50-100, 200-255) Purple |
| TEMPORAL | (50-100, 150-200, 200-255) Cyan |
| MOAT | (200-255, 100-150, 0-50) Orange |
| ENEMY | (50-150, 50-150, 50-150) Dark gray |

### Game Speed
- 0x: Paused
- 1x: Normal speed
- 2x: Double speed
- 3x: Triple speed (if available)

---

## Screenshot References

Screenshots captured during game analysis are stored at:
`~/.turret_bot/wiki_screenshots/`

- `main_menu.png` - Main menu with all options
- `wiki_page_XX.png` - Gameplay screenshots showing turret placement

---

_Last updated: 2026-01-11_
_Source: Game analysis via automated screenshot capture and existing bot codebase_
