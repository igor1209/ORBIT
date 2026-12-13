# ORBIT — Brand Guidelines

Identity: **Excêntrica** · v1.0 · December 2026

![ORBIT on Void](png/orbit-logo-dark-2400.png)

## 1. Idea

An orbit is not a circle around its middle. The body that holds the system together sits at a
**focus**, off-centre, and that offset is what makes everything move. ORBIT works the same way: one
centre of coordination, placed where the work is, keeping agents, workflows and systems in motion.

The mark is that offset made into a letter: an **O whose counter is pushed 45° up and to the right**.
The heavy wall trails behind, lower-left; the light wall leads, upper-right. It reads as a letter, as
a body in motion and as a centre of gravity, without drawing a planet, a ring, a node graph or a
brain.

One idea runs the whole system:

| Part | How the eccentric O shows up |
|---|---|
| Symbol | The O itself, alone. |
| Wordmark | ORBIT in Archivo Expanded; the font's O is replaced by the symbol. Symbol and name are one object. |
| Colour | One signal colour, Perihelion lime (the point of an orbit nearest the centre, where it moves fastest), on graphite Void. |
| Expression | The offset counter is the only asymmetric element. Everything else is flat, quiet and square. |

## 2. Exploration: three directions

![Three directions](exploration/directions-board.png)

| | A · Excêntrica (chosen) | B · Telemetria | C · Varredura |
|---|---|---|---|
| Concept | The O with a displaced counter: a centre of mass off-centre | The name as a line of telemetry: wide mono capitals over a signal rail | Kepler's second law: a sector swept from the focus, not the centre |
| Mark type | Letter-symbol built into the wordmark | Wordmark only, plus an O + rail monogram | Abstract symbol + lowercase wordmark |
| Type | Archivo Expanded 620 + Geist | Martian Mono Wide 500 + Geist | Figtree 640, one family |
| Colour | Void + Perihelion lime | Paper + graphite + signal orange | Abyssal teal + copper |
| Strengths | Ownable, reads at 16 px, symbol and name are one thing, easy to rebuild (two circles) | Distinctive technical voice, light-first, continues the old orange | Strong story, calm and institutional |
| Limits | Lime fails on light grounds (1.16:1), so light uses ink only | The mono O reads as zero ("0RBIT"); generic at icon sizes; orange is Zapier's territory | First draft read as Pac-Man; the fix reads as a pie chart, an analytics cliché |

**Why A.** It is the only direction whose mark is reconstructable from one sentence ("a circle with a
circle cut out, off-centre at 45°"), survives 16 px, and makes the symbol and the name the same object.
It is not the most complex; it is the one with the least that can go wrong.

Contact sheet of the logo rounds: `exploration/logo-contact-sheet.png`.
Round 1 → 2 fixes: A read "O ORBIT" (symbol beside a font O), so the wordmark's O became the symbol
and the eccentricity rose (thin wall 10% of the diameter); B gained the rail; C's wedge was narrowed.

## 3. Logo system

| Element | File | Use |
|---|---|---|
| Primary logo (horizontal) | `orbit-logo-dark.svg` / `orbit-logo-light.svg` | Default. The wordmark is the horizontal logo; its O is the symbol, so no separate symbol is placed beside it. |
| Vertical logo | `orbit-logo-vertical-dark.svg` / `-light.svg` | Splash, title slides, social covers, square formats. |
| Symbol | `orbit-symbol.svg` (ink), `orbit-symbol-dark.svg` (lime) | Avatars, app chrome, anywhere under 72 px wide. |
| Wordmark | `orbit-wordmark.svg` | Same drawing as the primary logo, one colour. |
| Monochrome | `orbit-logo-mono.svg`, `orbit-symbol-mono.svg` | `currentColor`: inherits the text colour when inlined (black as `<img>`). Print, engraving, partner co-branding. |
| App icon | `orbit-icon.svg`, `png/orbit-icon-*.png`, `png/apple-touch-icon.png` | Void tile, lime symbol. |
| Favicon | `favicon.svg`, `favicon.ico`, `png/favicon-16/32/48.png` | Uses the small cut (see 4). |

On dark grounds the O is lime and the letters are Bone. On light grounds the whole logo is Void ink.
Lime is never used on a light ground (1.16:1 on Paper).

## 4. Construction

![Symbol](png/orbit-symbol-1024.png)

On a 100-unit grid:

- Outer circle: centre (50, 50), radius **50**.
- Counter: radius **28** (0.56 R), centre moved **12 units** (0.24 R) along **45° up-right** → (58.49, 41.51).
- Thin wall 10 (upper-right), thick wall 34 (lower-left). Ratio 1 : 3.4.
- **Small cut** (favicon, ≤ 24 px): counter radius 24 (0.48 R), same offset; thin wall 14 so it stays ≥ 1.5 px at 16 px.
- In the wordmark, the O is drawn at radius 52 cap-units (cap height = 100), overshooting the cap line
  and baseline by 2 units like the font's own rounds, centred at x 75 so it spaces evenly against R.
- In the app icon the symbol is 55% of the tile, nudged 1.2% right and 1.6% up: the heavy lower-left
  wall makes a mathematically centred ring look low.

The geometry is code: `build.py` regenerates every SVG and PNG. Change the numbers there, never in
an exported file.

### Clear space

Half the cap height (**0.5 H**) on every side of the wordmark; for the symbol alone, **0.25 × its
diameter**. Nothing — text, edge, other logos — enters that zone.

### Minimum size

| Item | Screen | Print |
|---|---|---|
| Wordmark | 72 px wide | 20 mm |
| Symbol | 16 px (small cut) / 24 px (full cut) | 5 mm |

### Alignment

- Horizontal: align the wordmark by its cap height to the text band it sits in (cap top and baseline),
  not by the O's overshoot.
- Vertical lockup: symbol diameter = 1.6 H, gap = 0.6 H, centred on the wordmark.
- In UI chrome the symbol sits on the same baseline grid as the 13–14 px nav text, at 20 px.

### Do not

- Centre the counter. A centred O is any donut; the offset *is* the brand.
- Rotate the offset to another direction. It is always up-right, 45°.
- Put a separate symbol next to the wordmark ("O ORBIT").
- Use lime on light or mid-tone grounds; use lime for the letters RBIT.
- Stretch, outline, add gradients, glows, bevels or shadows.
- Retype the wordmark in live text. Always use the SVG.

## 5. Colour

| Name | Role | HEX | RGB | Token |
|---|---|---|---|---|
| Void | Ground, ink on light | `#0B0C0E` | 11 12 14 | `--orbit-void` |
| Bone | Ink on dark | `#F1F1EC` | 241 241 236 | `--orbit-bone` |
| Perihelion | Signal accent (dark only) | `#C6F432` | 198 244 50 | `--orbit-perihelion` |
| Perihelion Strong | Hover/pressed on dark | `#D6FF5C` | 214 255 92 | `--orbit-perihelion-strong` |
| Perihelion Deep | Accent on light | `#435509` | 67 85 9 | `--orbit-perihelion-deep` |
| Paper | Light ground | `#F4F4F1` | 244 244 241 | `--orbit-paper` |
| Graphite 900–600 | Surfaces, lines | `#0D0E11` `#121318` `#181A20` `#23262E` `#30343D` | — | `--orbit-graphite-*` |
| Success / Info / Warning / Danger | Status only | `#3DD68C` `#5EA2FF` `#F5B83D` `#FF5C5C` | — | `--orbit-*` |

Measured contrast (WCAG):

| Pair | Ratio |
|---|---|
| Perihelion on Void | 15.3 : 1 |
| Void text on Perihelion (buttons) | 15.3 : 1 |
| Bone on Void | 17.3 : 1 |
| Void on Paper | 17.8 : 1 |
| Perihelion Deep on Paper | 7.5 : 1 |
| Perihelion on Paper | **1.16 : 1 — not allowed** |

Proportion: Void ~80%, graphite surfaces ~15%, Bone text, Perihelion ≤ 5% — the focus ring, the
active state, the primary action, the O. The loudest colour takes the least area. No gradients.

Why lime: automation competitors own coral/orange (n8n, Zapier) and purple (Make); AI brands default to
blue–violet. Yellow-green is an empty sector there, and it only works on dark — which is where the
product lives. Ask your printer for CMYK/Pantone matches with their profile; lime needs a spot colour
or a fluorescent-free proof to stay clean.

Tokens: `brand-tokens.css` (core + roles), `source/palette-scales.css` (11-step scales).

## 6. Typography

| Role | Family | Setting | Licence |
|---|---|---|---|
| Display / wordmark | **Archivo** (variable, wdth + wght) | wght 620, wdth 118, UPPERCASE, +40/1000 em | OFL-1.1 |
| Text / UI | **Geist** | 400 / 500 / 600, `tnum` for numbers | OFL-1.1 |
| Code | Geist Mono | code blocks, IDs, logs only | OFL-1.1 |

Why Archivo Expanded: a grotesk with a width axis. The expanded cut gives ORBIT the horizontal
stance of infrastructure (wide, planted, calm) without the "futuristic" clichés of Space Grotesk,
Orbitron or Sora. Its round O is wide enough to take a perfect circle without breaking rhythm. Its
straight-sided R and B carry the precision; the O is the only curve with intent.

Why Geist for text: it is already the product's UI face (installed as `@fontsource-variable/geist`),
legible at 13 px, with tabular figures. Changing it would move every layout for no brand gain.

Hierarchy: display type (Archivo) only for marketing headlines, slide titles and covers, in uppercase
or sentence case at ≥ 32 px. Product UI stays Geist. The wordmark is never set in live type.

Sources: https://fonts.google.com/specimen/Archivo · https://fonts.google.com/specimen/Geist

## 7. Applications

| Surface | Rule |
|---|---|
| Sidebar | Wordmark (lime O + Bone RBIT), 14 px cap height area, top-left, 16 px padding. |
| Mobile navbar | Symbol 20 px (lime) beside the organization name. |
| Login / onboarding | Wordmark 24–28 px high, top-left of the form column. |
| Dashboard | No logo in content: the sidebar carries it. Lime only on the active nav item and primary actions. |
| Workflow Studio | Symbol only in the collapsed chrome; canvas stays neutral, lime reserved for the running/selected state. |
| Browser | `favicon.svg` + `favicon.ico` fallback. |
| App | `orbit-icon.svg`, `png/orbit-icon-512/192.png`, `png/apple-touch-icon.png`. |
| Docs | Light theme: `orbit-logo-light.svg`; dark theme: `orbit-logo-dark.svg`. |
| Landing page | Void ground, Archivo display headline, wordmark at full width in the footer. |
| Slides | Void title slides with the vertical logo; content slides on Paper with the ink logo. |
| Social | Avatar = `png/orbit-icon-1024.png`; covers = vertical logo on Void. |

## 8. Files

```
assets/brand/
├── BRAND_GUIDELINES.md         this document
├── brand-tokens.css            CSS tokens
├── build.py                    regenerates every file below
├── orbit-logo.svg              primary, ink (light grounds)
├── orbit-logo-light.svg        primary, ink (light grounds)
├── orbit-logo-dark.svg         primary, Bone + lime O (dark grounds)
├── orbit-logo-mono.svg         currentColor
├── orbit-logo-vertical-light.svg / -dark.svg
├── orbit-wordmark.svg
├── orbit-symbol.svg / -dark.svg / -mono.svg / -small.svg
├── orbit-icon.svg              app icon master (512)
├── favicon.svg / favicon.ico
├── png/                        high-res PNGs (logos 2400 w, symbol and icon 1024, icons 512/192/180, favicons)
├── source/                     wordmark master (outlined Archivo), palette scales, font notes
└── exploration/                three-direction board, logo contact sheet
```
