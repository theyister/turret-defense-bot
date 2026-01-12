# Prestige Upgrades

This document describes the prestige upgrade system in Turret Defense and the bot's spending priorities.

## Overview

Prestige points are earned when a game run ends. The amount earned depends on:
- Waves completed
- Final score
- Time survived

Prestige points can be spent in the **RESEARCH LAB** accessible from the main menu.

## Available Upgrades

| Upgrade | Code Name | Cost | Effect |
|---------|-----------|------|--------|
| **Plasma Mortar** | `plasma_mortar` | ~100 | Unlocks the powerful Plasma turret type |
| **Damage I** | `damage_1` | ~50 | +10% damage to all turrets |
| **Damage II** | `damage_2` | ~100 | +20% damage to all turrets |
| **Damage III** | `damage_3` | ~200 | +30% damage to all turrets |
| **Slow I** | `slow_1` | ~50 | +10% slow effect duration |
| **Slow II** | `slow_2` | ~100 | +20% slow effect duration |
| **Slow III** | `slow_3` | ~200 | +30% slow effect duration |
| **Range I** | `range_1` | ~75 | +10% turret range |
| **Range II** | `range_2` | ~150 | +20% turret range |
| **Income I** | `income_1` | ~100 | +10% money from kills |
| **Income II** | `income_2` | ~200 | +20% money from kills |
| **Health I** | `health_1` | ~50 | +5 starting health |
| **Health II** | `health_2` | ~100 | +10 starting health |

> **Note**: Costs marked with `~` are estimates and need calibration from actual gameplay.

## Bot Spending Priority

The bot purchases upgrades in the following order based on efficiency analysis:

### Priority Order (High to Low)

1. **Plasma Mortar** (100) - **TOP PRIORITY**
   - Unlocks the most powerful turret type
   - High AoE damage, excellent for late waves
   - Best prestige-to-power ratio

2. **Damage I** (50)
   - Cheap, immediate impact
   - Multiplies effectiveness of all existing turrets

3. **Slow I** (50)
   - Gives turrets more time to damage enemies
   - Synergizes with damage upgrades

4. **Income I** (100)
   - Compounds over time
   - Earlier purchase = more benefit

5. **Damage II** (100)
   - Continues damage scaling

6. **Slow II** (100)
   - Further crowd control improvement

7. **Range I** (75)
   - More map coverage per turret
   - Better positioning flexibility

8. **Health I** (50)
   - Safety margin for early mistakes
   - Cheap insurance

9. **Damage III** (200)
   - Late-game power spike

10. **Slow III** (200)
    - Maximum crowd control

11. **Income II** (200)
    - Significant economy boost

12. **Range II** (150)
    - Maximum coverage

13. **Health II** (100)
    - Maximum survivability buffer

## Strategy Notes

### Early Game (0-500 prestige)
Focus on **Plasma Mortar** first. This single upgrade dramatically increases wave completion potential, leading to more prestige per run.

### Mid Game (500-2000 prestige)
Build core multipliers: **Damage I/II**, **Slow I/II**, **Income I**. These stack multiplicatively with turret upgrades.

### Late Game (2000+ prestige)
Round out remaining upgrades. At this point, you should be consistently reaching high waves.

## Research Lab UI

The Research Lab displays:
- Current prestige balance (top right)
- Upgrade grid with icons
- Purchased upgrades shown differently (grayed out or checkmarked)
- Cost displayed on each unpurchased upgrade

### Button Positions (calibration reference)

```
+----------------------------------+
|  [<]                   123 pts   |
|                                  |
|  [Plasma]  [Damage]   [Range]    |
|  [Mortar]    [I]        [I]      |
|                                  |
|  [Slow I]  [Slow II]  [Income]   |
|                         [I]      |
|                                  |
|  [Health] [Health]   [Damage]    |
|    [I]      [II]       [II]      |
+----------------------------------+
```

## Implementation Details

### Files
- `models.py`: `PrestigeUpgrade` enum defines available upgrades
- `stats.py`: `UPGRADE_COSTS` and `UPGRADE_PRIORITIES` define spending logic
- `browser.py`: `UPGRADE_GRID` maps upgrades to click positions
- `bot.py`: `_handle_research_lab()` orchestrates purchasing

### Adding New Upgrades

1. Add to `PrestigeUpgrade` enum in `models.py`
2. Add cost to `UPGRADE_COSTS` in `stats.py`
3. Insert into `UPGRADE_PRIORITIES` at appropriate position
4. Add click coordinates to `UPGRADE_GRID` in `browser.py`

## Calibration

Upgrade positions and costs need calibration from actual gameplay:

1. Run `python -m turret_bot.bot calibrate`
2. Navigate to Research Lab manually
3. Take screenshots of the upgrade grid
4. Update `UPGRADE_GRID` coordinates in `browser.py`
5. Note actual costs and update `UPGRADE_COSTS` in `stats.py`
