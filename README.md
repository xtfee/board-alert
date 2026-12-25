# board-alert

[![tests](https://github.com/xtfee/board-alert/actions/workflows/tests.yml/badge.svg)](https://github.com/xtfee/board-alert/actions/workflows/tests.yml)

Watches second-hand marketplaces (OLX, Vinted) for sports gear that actually fits one person, and
sends only those listings to Telegram. A language model reads the ads. Ordinary, tested code
decides.

<img src="docs/telegram.png" width="420" alt="Three alerts: price, why the size fits, link">

<sub>Output of the demo below, drawn as a chat. The listings are made up.</sub>

## Why

It started as an n8n workflow that looked for a used snowboard, hence the name. Then I needed bindings
for a 42.5 boot, and that turned out to be much harder. Search filters do not help, because the facts
that matter sit in free text:

- An "M" ends at size 41 at one brand and 44 at another. An "L (26.5–28.5)" fits me, an "M (37–41)" does not.
- Some Burton bindings only mount on Burton boards. Sellers rarely put that in the title.
- "K2 Cinch Tryst, M" is a women's model, and the ad does not say so.

The first bindings version was a growing pile of regular expressions. It kept sending bindings that did not
fit, and later measurements showed it was also silently dropping good ones. This is the rewrite.
(I did find my bindings.)

## How it works

```mermaid
flowchart LR
    S[OLX + Vinted] --> P[Prefilter<br/>price, title]
    P --> M[Model reads the ad<br/>returns facts as JSON]
    M --> V[Checks<br/>schema, quotes, units]
    V --> D{Rules<br/>from the profile}
    D -->|match| T[Telegram]
    D -->|size not stated| A[ask the seller]
    D -->|reject| X[dropped]
```

- **The model extracts, code decides.** The model returns facts: offered sizes, mount type, who the
  model is made for, condition. [`decide.py`](board_alert/decide.py) compares them with the profile
  and gives a reason for each decision, so a wrong alert can be traced to a wrong fact or a wrong rule.
- **Sizes need evidence.** The model has to quote the part of the ad a size came from. If the quote
  is not in the ad, the size is thrown away.
- **Ads are untrusted input.** An ad can say "ignore your instructions". Codex runs without shell,
  web or plugins, in a read-only sandbox and an empty folder, and can only fill in a fixed schema.
  The worst a malicious ad can achieve is a wrong or missing alert.
- **Nothing gets lost.** A listing counts as seen only after it was read and, if it matched,
  delivered. If the model is unavailable or Telegram is down, it is tried again on the next run.
- **New gear is a new file.** Queries, facts to extract and rules live in a
  [profile](profiles/snowboard-bindings.toml), and the JSON schema is generated from it.
  [Snowboard boots](profiles/snowboard-boots.toml) were added without touching the code.

## Why Codex, and where not

The part that reads ads is replaceable. Which one runs depends on where the bot runs:

| Reader | Used for | Why |
|---|---|---|
| `codex`: Codex CLI with a ChatGPT login | building and testing on my own computer | Included in a plan I already had, so I could repeat the measurements on real ads without counting tokens |
| `openai`: Responses API with a key | the scheduled bot on GitHub Actions | A Codex login is effectively the key to a whole ChatGPT account, and OpenAI advises against using it in public repositories. An API key can be limited and revoked on its own |
| `rules`: regular expressions | fallback when no model answers, and the baseline in the results | Free, instant and works offline, but misses more |

Where a model is **not** used at all:

- **Price and obvious titles.** Plain code drops ski bindings, dresses and expensive ads first: 295 of
  440 listings in one live run.
- **The decision itself.** Whether 42.5 lies between 38 and 43 is arithmetic. A model would only make it
  slower and harder to check.
- **Photos.** I tried reading sizes from them. On 8 listings without a size in the text it helped once,
  on a screenshot of a spec sheet, and it needed a separate call per listing.

Why GitHub Actions and not my own server: OLX answered 403 to a Hetzner server, but not to GitHub's
runners. GitHub's built-in schedule skipped runs, so an n8n workflow starts the bot every 15 minutes
through the API.

## Results

Real OLX listings, labelled *match / ask / reject* before any system was run on them.

| Set | System | Correct | Good listings found | False alerts |
|---|---|---|---|---|
| A: 80 listings | rules | 71 | 22 of 23 | 0 |
| | Codex, two runs | **80** and **78** | 23 and 22 of 23 | 0 |
| B: 60 harder listings | rules | 43 | 4 of 10 | 1 |
| | Codex, two runs | **55** and **56** | 8 and 9 of 10 | 2 |

How to read this:

- **The two sets lean in opposite directions.** A was sampled by the old bot's verdict, so it is rich
  in listings the rules handle well. B was drawn from what was left, mostly listings the old bot had
  rejected. The fair comparison lies somewhere in between.
- On easy ads the rules are nearly as good. The model earns its place on long shop descriptions,
  several sizes in one ad and negations: the rules read "no cracks" as "cracked".
- The prompt was written on 40 other listings. The Codex numbers are from the first runs on each set.
  What they revealed was then fixed (a cm range labelled EU, bulk packs for rental shops), and the
  same sets now give 80/80 and 59/60, which is no longer a blind result. The rules were also
  repaired along the way; the table shows the repaired version.
- Labels were drafted with an AI assistant from the ad text, and one was corrected when the model
  turned out to be right about a women's model. The sample is small, so treat the numbers as an
  indication.
- Cost: about 1,200 input tokens per listing in batches of ten, 60 listings in about 30 seconds.

Real ads belong to the people who wrote them, so they are not in this repository.
[`evals/public.json`](evals/public.json) has 36 made-up ads that reproduce the same traps, including a
prompt injection. Rules get 28 of 36, Codex 36 of 36, after its prompt was adjusted to one of them.

## Try it

Python 3.12. The demo needs no accounts: it replays answers Codex gave for 12 made-up listings.

```
pip install -r requirements.txt
python -m board_alert demo
```

With [Codex CLI](https://developers.openai.com/codex/cli) logged in:

```
python -m board_alert demo --live          # the real model reads the demo listings
python -m board_alert dry                  # real search, results printed, nothing sent
python -m board_alert run                  # real search, new matches go to Telegram
python -m board_alert dry --profile snowboard-boots
```

`run` needs `TELEGRAM_TOKEN` and `TELEGRAM_CHAT` in the environment or in `.env`. It does one pass and
exits. On GitHub, [`bot.yml`](.github/workflows/bot.yml) does the same with repository secrets, plus
`OPENAI_API_KEY` and the variable `OPENAI_MODEL`; without them it falls back to the rules. The bot is
switched off while I am not looking for anything.

```
pip install -r requirements-dev.txt
python -m pytest                              # 91 tests, no network
python -m evals.run evals/public.json rules codex
```

## Code map

| | |
|---|---|
| [`pipeline.py`](board_alert/pipeline.py) | one run from search to message; start reading here |
| [`profile.py`](board_alert/profile.py), [`profiles/`](profiles) | what to look for, and the JSON schema made from it |
| [`assessors/`](board_alert/assessors) | the prompt, answer checks and the three backends |
| [`decide.py`](board_alert/decide.py) | facts + rules → match, ask or reject |
| [`sources/`](board_alert/sources) | OLX and Vinted |
| [`store.py`](board_alert/store.py) | SQLite: seen listings, cached facts, source health |

## Limits

- Neither site offers a public API for this. The bot reads what their web pages load, slowly and for
  one person's use. Page changes will break it; it then reports that the source stopped answering.
- The results above were measured with Codex. The `openai` reader uses the same prompt and schema and is
  covered by tests with a fake server, but it has not been run against the live API or measured yet.
- Model knowledge (women's models, stiffness) can be wrong, and the quote check covers only sizes.

Built with AI coding tools. I set the requirements, tested it on my own search and made the decisions
described above.
