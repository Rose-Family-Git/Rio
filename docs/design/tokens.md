# Design tokens

The Next app keeps its design tokens in `web/app/globals.css`, on `:root`. Each group is marked `token table:`. Paper and orange stay. Manrope is the only webfont. Cards are flat. Motion animates opacity and transform only.

`web/lib/token-guard.test.ts` is the token guard. It reads the contract below and the stylesheet. A mismatch fails the test. CI runs it as `npm run test:tokens` in `.github/workflows/ci.yml`, and `npm run test:unit` runs the same file.

## D3 texture

Grain is `--pattern`, sized by `--pattern-size`. Quiet days keep `--hatch`. Paper, the legal pages, and the public reviews page paint that grain. Photo heroes set their own image and do not take the grain.

The oversized number is `--fs-num`. The home countdown (`.rio-display-num`) uses it. Its smallest size is larger than the headline it sits in, including the signed-in home headline and the phone headline.

## Contract

The fence is the light-theme contract for this guard. Values match the `:root` declarations, including a reference such as `var(--font)`.

`--race` is the race-day gold. `--on-race` is the ink on that gold, and the pair is 8.20:1. The home button uses them on race day, in both themes. Every other day the same button stays the orange `--button`.

```tokens
--pattern: radial-gradient(rgba(18, 17, 16, 0.045) 0.55px, transparent 0.7px), radial-gradient(rgba(18, 17, 16, 0.03) 0.55px, transparent 0.7px)
--pattern-size: 7px 7px, 11px 11px
--hatch: repeating-linear-gradient(135deg, #f4f1ec 0 6px, #e6dfd3 6px 7px)
--fs-num: clamp(4.75rem, 10vw, 8.5rem)
--fs-hero: clamp(2.6rem, 5.6vw, 4.6rem)
--paper: #f4f1ec
--accent: #e25a32
--race: #d9a21b
--on-race: #121110
```
