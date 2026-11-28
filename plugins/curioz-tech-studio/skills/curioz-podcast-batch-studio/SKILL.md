---
name: curioz-podcast-batch-studio
description: >-
  Run Workflow B (Podcast Batch Studio): plan 2-3 episode kid-free recording
  sessions toward the 6-8 episode vault, generate 90s hooks, clip packs, and
  natural Hearth bridges tracked in curioz-media-analytics-mcp.
---

# Curioz Podcast Batch Studio (`curioz-podcast-batch-studio`)

Execute **DEC-005** (kid-free rotation batch production) with minimal founder prep time:

1. **Check Vault State**: Call `media_get_vault_summary()` and `media_list_episodes()` via `curioz-media-analytics-mcp`.
2. **Plan Batch Slate (`curioz-podcast` + `growth-lead` + `pr-narrative-lead`)**:
   - Group **2–3 episodes** per 3–4 hr kid-free recording block across the 4 lifestyle pillars (*Blended Families*, *Health/Fitness/Nutrition/Breathwork*, *Mental Health & Radical Honesty*, *Playfulness & Contrarian Living*).
   - Ensure each episode has: a **90-second cold-open hook**, **contrarian question** (anti-consensus), space for **playful/silly authenticity**, **3–5 Instagram clip timestamps/angles**, and a **natural Hearth companion bridge** (no forced feature pitches).
3. **Lint & Persist**:
   - Validate episode brief via `python3 ~/dev/curioz-org/scripts/linters/curioz_doc_linter.py --profile podcast_brief <brief_file>`.
   - Save via `media_create_episode_brief(...)` and update status (`planned` -> `recorded` -> `mastered` -> `scheduled` -> `published`) + `media_log_clip_pack(...)`.
   - Remember: any cold outreach sent under Elizabeth or Mark's personal identity requires a `T3A` approval ticket.
