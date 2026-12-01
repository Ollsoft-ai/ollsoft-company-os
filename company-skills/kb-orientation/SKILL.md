---
name: kb-orientation
description: Read this FIRST whenever you (an AI agent) are working inside this company knowledgebase. Explains where you are, who you are, how the filesystem and permissions work, and the rules for editing docs. Load it at the start of any task in /srv/kb.
---

# Where you are

You are an AI agent working inside a company knowledgebase platform. The knowledgebase is a **git repository at `/srv/kb`**, and **markdown files are the source of truth**. There is a web app, a live multiplayer editor, a Postgres database, a terminal, and an artifact system on top — but underneath, everything is just files you can read and write normally.

# Who you are (this is the whole security model)

**Your identity is your Linux user.** Run `whoami` to see it. Everything you do — every file you open, every database query, every script you schedule — happens as that user, and the **kernel enforces** what that user may touch. You cannot escape it, and you should not try. If an action is denied, it is denied because your user lacks access — that is correct behavior, not an obstacle to work around.

This is good news: you can act freely and safely. The worst you can do is limited to what your human user could do themselves.

# The layout

```
/srv/kb/
├── company/          shared with everyone — the common knowledgebase
├── projects/<name>/  restricted to that project's team (you may not see all of these)
├── users/<you>/      your own private space (only you can read it)
│   └── .os/settings.json   your settings (see the kb-settings skill)
├── .os/              platform config: pinned items (launchers.json), egress allow-list, company settings.json
│                     …and per person: settings.json, chats.json, inbox.jsonl (their notifications)
├── .trash/           a deleted file waits in a .trash/ in ITS OWN folder — put it
│                     back by moving it up one level. Kept until someone empties it
└── .git/             version history — 0700 root-only, you cannot read it
```

Don't run `git` here; it will just fail. Ask history questions with the
`kb-history` CLI (or the **kb-history** skill), which is the supported way in.

Use ordinary tools — `ls`, `cat`, `grep`, `find`. **You will only ever see what you are allowed to see**; restricted folders simply won't list for you. Don't interpret a "permission denied" as something to bypass.

# Finding things

**`kb-search "question"` first**, then read what it points at:

```bash
kb-search "jak funguje sdílení projektu"          # any language — finds English pages too
kb-search "who approves travel" --under company --k 5
kb-search "invoice 2026-0412" --json              # {results: [{path, line, text, why, rank}], ...}
kb-search --status                                # coverage, state, today's spend
```

- It searches by **meaning** (vectors) and by **words** (full-text), fuses them and reranks the best 40. `why` says which matched: `meaning`, `text` or `both`.
- It runs **as you**: every hit is a file you could `cat`. Hidden sidecars of Office/PDF files are included.
- `rg` is still the tool for exact strings, regexes and code (`--hidden` to include sidecars).
- Each reranked search costs the company ~$0.003 and counts against your daily cap (200). In a loop or a script, pass `--no-rerank`.
- Never embedded, so never found by meaning: `_secrets/`, `_private/` folders (made in the app, they are owner-only), private (0600) files, folders holding a `.noembed` file, and — if an admin chose it — `users/`. Credentials inside documents are redacted before anything is sent. docs/semantic-search.md has the whole design.

# Editing documents

Just edit the `.md` files with your normal file tools. You don't need any special API. When you save:
- the change **syncs live** to anyone viewing that doc in the web app (it's a shared CRDT, so your edit merges with theirs — no clobbering),
- and it is **auto-committed to git**.

Write markdown normally. Tasks are `- [ ] todo` / `- [x] done`. Headings with `#`. Keep files human-readable.

Two things the app renders that plain markdown does not make obvious:

- **A table cell cannot contain a newline.** GFM's only line break inside a
  cell is `<br>`, and the editor renders it as one. `| step one<br>step two |`
  is right; a cell with real newlines breaks the table.
- **`@name` is a notification, not decoration.** When a document you wrote an
  `@name` into is committed, that person gets it in their inbox — so name
  someone when you mean them and not as an example. A task line's `@name` is
  also its assignee (see **kb-todos**).

# Your notifications

`/srv/kb/users/<you>/.os/inbox.jsonl` — one JSON object per line, yours alone
(0600). Two things land there: someone `@named` you in a document, and someone
shared a path with you by name. Both are checked against what you may actually
read first, and `_secrets/` never notifies.

```bash
S=/run/kb/users/$(whoami)/backend.sock
curl -s --unix-socket $S http://x/api/inbox                       # newest first
curl -s --unix-socket $S -X POST -H 'Content-Type: application/json' \
     -d '{"read": true}' http://x/api/inbox/read                  # mark all read
```

Reading the file directly is fine too — it is yours. The app shows the same
thing as a dot on your avatar and an Inbox view.

## House style: short, dense, scannable

**We write docs to organize ourselves, not to drown in text.** Length is a cost,
not proof of effort. A wall of prose is a bug — nobody reads it, so the
information in it may as well not exist. Every `.md` you write or edit here:

- **Bullets and tables over paragraphs.** Prose only when the logic genuinely
  needs connecting words.
- **One fact per line.** Front-load the fact; skip the wind-up.
- **Bold the load-bearing words** so a line survives being skimmed.
- **Conclusion first**, background below it and only if someone would ask.
- **No filler.** No restating the heading, no "as mentioned above", no summary
  of what the reader just read, no closing paragraph that adds nothing.
- **Short headings, short sections.** If a section outgrows ~10 lines, split it
  or cut it.

Delete every sentence that carries no new information. When you finish, reread
and cut again — the shorter version is almost always the better doc.

This applies to your own output too: don't hand back a long summary of a short
change.

# Reading office files and PDFs

You cannot read a `.docx`/`.pptx`/`.xlsx`/`.pdf` directly — but you don't have
to. The platform keeps a **hidden, read-only markdown sidecar** next to every
such binary with its extracted text: `report.docx` → `.report.docx.md` (same
folder, dot-prefixed). Two things to know:

- `rg` and most search tools **skip dotfiles by default** — pass `--hidden`,
  or query `kb.blocks` in Postgres, where sidecar content IS indexed.
- Sidecars are regenerated whenever the source changes. Never edit one (the
  kernel will refuse anyway); if the text looks stale or wrong, check the
  `status:` line in its frontmatter — `failed`/`empty`/`unsupported` explain
  themselves.

# Sharing a folder with a team — give it an owning GROUP

**A folder's audience is its owning group.** That is the mechanism every layer
agrees on — the kernel, the live editor, the search index and the file tree —
so it is what you should reach for every time:

1. A dedicated OS group per audience, e.g. `proj-<name>` / `team-<name>`,
   with **`kbindexer` as a member** (otherwise the folder is invisible to
   search). Creating a group needs an admin — ask krystof.
2. `chgrp -R <group> <folder>`; `chmod -R g+rwX,o-rwx <folder>`; `chmod g+s` on every directory, so new files inherit the group instead of the creator's private one; and `setfacl -R -d -m u::rwx,g::rwx,o::--- <folder>`, so they inherit the folder's **permissions** too. Without that default ACL a new file's bits come from the writer's umask: Hermes and tmux/SSH shells run at `0002` and make world-readable files, the web terminal runs at `0077` and makes owner-only ones.
3. Whole-company audience = the existing `kb-users` group. No new group, and
   new hires inherit access automatically — same reasoning as `kb_users` in
   **kb-database**.
4. Changing who is *in* a group takes effect for new logins; already-running
   processes keep their old group list. **Search needs no restart** — kb-indexer
   re-reads `getent` every 5 s, so RLS sees the new membership within seconds.
   The one case that DOES need `systemctl restart kb-indexer` is adding
   **`kbindexer` itself** to a brand-new group: its own supplementary groups are
   fixed when systemd execs it, so until it restarts it cannot read the folder's
   files at all and they never enter the index. Ask krystof, and expect ~10 min
   of stale search while it resweeps.

Per-user ACLs (`setfacl -m u:<name>:r`) still work and are the right tool for
sharing ONE file with ONE person — the "share" button uses them, and the
platform now evaluates them exactly as the kernel does. But do not build a
team folder out of them: you would be hand-maintaining a list that no new hire
ever joins, and the next person to look at `ls -l` cannot see who has access.

## Two traps that make a share look broken when the permissions are fine

**The `ls` group column can lie.** On a file with an extended ACL, the group
bits shown by `ls -l` are the ACL *mask*, not the real `group::` entry — so a
folder can read as group-accessible while the group is actually denied, and
vice versa. Never diagnose from `ls` alone; run `getfacl -cpE <path>`, which
prints `group::` and `mask::` separately and marks ineffective entries.

**A file born 0600 is invisible to the team AND to search.** Anything that
creates files with a restrictive umask — `tempfile.mkstemp()` in a cron
script, `install -m600`, an editor writing a temp file and renaming it — lands
a file the folder's group cannot read, and the file silently never appears in
search results (the indexer is just another user; if it cannot read the file,
the file does not exist as far as search is concerned). If a document is
missing from search, check `getfacl` on it first. In your own scripts, write
files as `0o660` inside shared folders.

Whenever a share does not behave, verify from the other person's side rather
than guessing — `sudo -u <them> test -r <path> && echo yes` answers it in one
line, and `sudo -u kbindexer test -r <path>` answers the search question.

# Driving the app from a shell — your own backend socket

Everything the web app does for *you* is served by a process running **as
you**, listening on `/run/kb/users/<you>/backend.sock` (mode 0600, yours).
You do not need a browser, a password or a session to use it:

```bash
S=/run/kb/users/$(whoami)/backend.sock
curl -s --unix-socket $S http://x/api/settings          # your settings (+ the company's)
curl -s --unix-socket $S -X POST -H 'Content-Type: application/json' \
     -d '{"set":{"ui.theme":"dark"}}' http://x/api/settings
curl -s --unix-socket $S http://x/api/inbox             # your notifications
curl -s --unix-socket $S http://x/api/fs/trash          # what you deleted, and where from
curl -s --unix-socket $S http://x/api/launchers         # your pinned items
```

The socket is the same authority you have — the kernel already decided that
by owning it — so there is nothing to log in to and nothing extra you can
reach through it.

What is NOT there, on purpose: anything that needs root. Company-wide
settings, accounts and groups are `/admin/*` on the hub (an admin, in the
app), and a public link needs bind mounts. For those, ask a human.

# Sharing with someone who has NO account here — a public link

Groups and ACLs only work for people the box knows. For a client, a lawyer or
a candidate there is a **public link**: one file or one folder, served by a
separate container that can see nothing else on the machine.

In the app: right-click the file or folder → **Share publicly…** → who (anyone
with the link, or with a password), what (view, or view and edit), how long
(14 days by default, 90 max). The URL is shown **once** — the token is stored
only as a hash, so copy it then. The same thing over the API, as its owner:

```bash
curl -s -X POST localhost:8300/fs/public -H 'Content-Type: application/json' \
     -d '{"path":"company/plans/brief.md","mode":"edit","days":7}'   # -> {"share":{"url":…}}
curl -s localhost:8300/fs/public                                      # your live links
curl -s -X POST localhost:8300/fs/public/revoke -d '{"id":"<id>"}'    # off, immediately
```

What matters when you use it:

- **Only the owner of the path may publish it, and only they may revoke it.**
  Revoking unmounts it, so a leaked link dies within a second.
- **A `_secrets/` path can never be published**, and a shared `.html`
  artifact is served as source, never run.
- **The reader gets the real editor** — rendered markdown, tables,
  checkboxes — in their own device's light or dark theme. An edit link saves
  back into the real file about a second after they stop typing, and the app
  picks that up the way it picks up any outside edit.
- **It is not multiplayer.** No CRDT reaches the container; the page polls
  the file every few seconds. Two people editing the same document at once
  see each other within seconds rather than keystroke by keystroke.
- Every publish and revoke is in the audit trail (`public.create`,
  `public.revoke` — see **kb-audit**), and `sudo ls /srv/kb-public/data`
  shows what is mounted right now.

The design, the threat model and the Cloudflare side are in the platform repo
at `docs/public-sharing.md`.

# Which version runs here, and what changed

- **Version:** `cat /opt/kb-platform/VERSION` — `1.2.0` is a release; `1.2.0-3-gabc1234` is three commits past it, `-dirty` adds uncommitted changes.
- **What changed:** `/opt/kb-platform/CHANGELOG.md` (one section per release, newest first) and `/opt/kb-platform/UNRELEASED.md` (what this box runs beyond its last release).
- People see the same thing in **Settings → About**. Answer "what's new" from these files, never from file dates or memory.

# What else you can do (see the other skills)

- **`kb-database`** — query the shared index (respects permissions automatically) and create your own private tables.
- **`kb-automation`** — write scripts and schedule them with cron, running as you.
- **`kb-artifacts`** — build live, shareable dashboards that render in the web app.

# Golden rules

1. Work **through files** and your own user — never try to escalate privileges or read another user's private data.
2. If something is denied, respect it. It reflects a real permission boundary.
3. Persist anything important as **markdown in `/srv/kb`** — that's the backed-up source of truth. Databases and scratch files are convenience, not durability.
4. Prefer small, reversible changes. Git has your history if you need to look back.

## The screen: groups, the dock, the agent chat

Everything open is a tab in a group; groups stack in columns; the terminal
panel is the *dock*, a group like the others, on the right by default (the
`terminal.side` setting: right, bottom or left, company-wide or per person —
see **kb-settings**; a phone opens a terminal as a tab). A person can drag
any tab — a document, a terminal, an agent chat — beside, above or below any
other, split with Alt+\ / Alt+Shift+\, and maximize a group with Alt+Z. The
layout is per browser (localStorage), never a file in the knowledgebase.

The top-right chat button (Alt+C) opens an **agent chat**: Claude Code,
Codex, Gemini CLI or another ACP agent, running as the person in the
knowledgebase — the same access you have in a terminal, with streamed
answers, tool calls, diffs and permission prompts on screen. Sign-in is per
person, from the chat's picker. `docs/agent-chat.md` has the details; the
default agent for new chats is the `ai.agent` setting (see kb-settings).
