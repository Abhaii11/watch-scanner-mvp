# Growth notes (drafts)

Short, ready-to-use drafts to help Watch Scanner reach more people and
contributors. Copy a draft, make it sound like you, and post it yourself.
Nothing here is auto-posted.

**Demo link to use everywhere:** https://abhaii11.github.io/watch-scanner-mvp/demo/
**Repo link:** https://github.com/Abhaii11/watch-scanner-mvp

Keep every post honest: the browser demo runs in mock mode with sample numbers,
and real watch IDs need `SCAN_MODE=vision_api` with your own Gemini key.

---

## 1. Manual steps in the GitHub web UI

- Settings → Social preview → upload `docs/demo/og-image.png`.
- Pin Discussions #11 and #12 (the API cannot pin Discussions).
- Add these topics to the repo (Settings → Topics): `watch`, `vintage-watches`,
  `computer-vision`, `gemini`, `fastapi`, `python`, `flea-market`, `open-source`.

---

## 2. Launch posts (one per day, not all at once)

### Show HN

Title: `Show HN: Watch Scanner – snap a watch, get a buy/check/pass offer price`

Body:
> I hunt vintage watches at flea markets and always guess the resale value in my
> head. Watch Scanner takes one photo and the seller's asking price, then returns
> a watch ID, a conservative working/parts resale range, net profit after fees
> and a repair buffer, and a "walk-away" offer price.
>
> Profit math is deterministic (one Python module), not AI. The AI only suggests
> the watch and range. Everything runs locally in mock mode with no API key, and
> there is a browser demo with no install: <demo link>.
>
> It is an early MVP. Feedback on the pricing model and the tray scan is welcome.
> Code: <repo link>

### r/coolgithubprojects and r/SideProject

Title: `I built a free app that tells you the max price to pay for a vintage watch`

Body:
> You enter the seller's price, the app gives a BUY / CHECK_FIRST / PASS verdict,
> net profit after marketplace fees, and the highest offer that still keeps a 30%
> margin. Python + FastAPI backend, plain HTML/JS frontend, MIT license.
> Try the demo in your browser (no install): <demo link>
> I would love feedback on the numbers. Code: <repo link>

### r/Watches or a watch forum

Title: `Free tool: check if a flea-market watch is worth the asking price`

Body:
> Made this for my own hunting: photo + asking price -> rough resale range,
> repair buffer, fees, net profit, and a walk-away price. It also lists the red
> flags and a physical checklist to use before you pay. It is rough estimates,
> not a price guide, and the demo uses sample numbers: <demo link>
> What would you add to the checklist? <repo link>

### dev.to / blog announcement

Title: `Why my watch scanner does the profit math in code, not in the AI`

Body:
> The AI model suggests a watch and a resale range. It never does the money
> math. One Python module (`backend/pricing.py`) computes fees, repair buffer,
> net profit and the walk-away price, so the same input always gives the same
> answer and the numbers can be tested. The browser demo copies those formulas
> so it can run with no server. Code and demo: <repo link>

---

## 3. Short blog post drafts

### Post A: deterministic pricing for resale apps

1. The problem: an LLM that does fee and margin math gives a different answer
   each time, and you cannot test it.
2. The split: AI = identification + a conservative range. Code = all money math.
3. The formulas: fee %, tiered fixed fee, repair buffer, target margin, and the
   walk-away price.
4. Worst-case view: parts-only profit is shown next to the working profit, so a
   dead movement does not turn a "BUY" into a big loss.
5. How to keep a browser copy in sync with the server (`docs/demo/demo.js` vs
   `backend/pricing.py`) and the CI check that watches it (#7).
6. Link the repo and the demo.

### Post B: what I check before buying a vintage watch

1. A simple photo of the dial.
2. Movement runs for 30+ seconds; crown winds smoothly.
3. Dial print and hands: moisture, redial signs, mismatched lume.
4. Case and caseback: plating wear, caseback closes flush, engravings.
5. Why a 30% target margin and a repair buffer matter.
6. Call to action: try the demo and send a wrong-result report.

---

## 4. Message to watch creators and sellers

Send as a DM or email, one at a time. No mass copy-paste.

> Hi [name], I made a free, open-source tool for watch hunters: you enter the
> asking price and it shows the max offer to pay, net profit after fees and a
> repair buffer, plus a checklist for the flea market. There is a browser demo
> that needs no install: <demo link>. If it is useful for your audience, feel
> free to try it in a video. I would also love your feedback on the numbers.

---

## 5. Awesome lists (open a small PR with one line)

Entry text:

```markdown
- [Watch Scanner](https://github.com/Abhaii11/watch-scanner-mvp) - Local-first watch photo scanner with deterministic resale profit and walk-away price math (Python, FastAPI).
```

Read each list's contributing rules first. Good candidates:
- `awesome-selfhosted` (needs a real server app, check the rules)
- `awesome-python` (check the exact category and entry format)
- `awesome-fastapi` (small projects list)
- `awesome-watches` / watch-tool lists if one fits
- `awesome-foss` style lists for self-hosted tools

## 6. Keep the good first issue queue full

Add one or two small issues every time one closes. Each should fit in about one
hour and name the exact file to change.
