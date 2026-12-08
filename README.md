# voicestream

**An always-on executive assistant for your meetings.** It listens to your microphone *and* your
computer's audio (so it hears everyone on the call), transcribes everything live in French or
English, and has Claude turn it into action items, decisions and notes.

- Your tasks become **Google Calendar** reminders, **Apple Reminders** and **HubSpot** tasks.
- The notes become a **Google Doc** and a recap in **Gmail**, plus a ready-to-send follow-up
  draft for the other attendees.
- Anything else on your Mac (an app like Promethee) is reachable through **Shortcuts**, a URL
  scheme or a command.
- When someone says "il nous faut une analyse concurrentielle d'ici vendredi", a Claude agent
  can start on it while you're still in the meeting.
- The notes take the shape of the meeting (a sales call gets pain points, budget and competitors; a
  one-on-one gets wins and blockers), led by the **AI fields** you choose ("Budget", "Next step").
- **Ask your meetings** anything ("Qu'a dit Acme sur nos prix ?"): Claude answers from all of them and
  shows the exact lines it read. **Claude Desktop and Claude Code** can read them too, over MCP.

```
 your mic ──┐                                        ┌─ live extraction (Claude Haiku) ─┬─ Google Calendar · Apple Reminders · HubSpot · Shortcuts/apps
            ├─ VAD ─ speech-to-text ─ echo filter ───┤   (French/English, auto)         ├─ Google Docs · Gmail recap + follow-up draft
 system  ───┘   (only speech is sent)                │                                  └─ agents that do the work (Claude, sandboxed on your Mac)
 audio                                               └─ transcript.md · notes.md · TODO.md (local, always)
```

It costs **about $0.80 per day for 8 hours of meetings** with speech-to-text on your Mac (free,
the app's default): about $0.15 for live extraction and $0.60 for the wrap-up notes. Cloud
speech-to-text adds about $1.40 a day (OpenAI). `voicestream cost` shows the estimate for your
settings. Agent work is extra and has its own budget.

---

## Contents

- [Install the app (Mac)](#install-the-app-mac) · [Installer l'application](#installer-lapplication-mac)
- [Install the app (Windows)](#install-the-app-windows) · [Installer l'application (Windows)](#installer-lapplication-windows)
- [Quick start](#quick-start)
- [What happens during a meeting](#what-happens-during-a-meeting)
- [Capturing system audio](#capturing-system-audio-what-the-others-say)
- [Speech-to-text backends](#speech-to-text-backends)
- [Sending items to your tools](#sending-items-to-your-tools)
- [Your to-dos with AI](#your-to-dos-with-ai)
- [Agents that do the work mid-meeting](#agents-that-do-the-work-mid-meeting)
- [Notes templates and AI fields](#notes-templates-and-ai-fields)
- [A summary to send, and the transcript](#a-summary-to-send-and-the-transcript)
- [Ask your meetings](#ask-your-meetings)
- [Your meetings in Claude Desktop and Claude Code (MCP)](#your-meetings-in-claude-desktop-and-claude-code-mcp)
- [How the conversation went](#how-the-conversation-went)
- [Dashboard and terminal commands](#dashboard-and-terminal-commands)
- [Recordings and existing transcripts](#recordings-and-existing-transcripts)
- [Costs and budget](#costs-and-budget)
- [Privacy and consent](#privacy-and-consent)
- [Configuration reference](#configuration-reference)
- [Development](#development)

## Install the app (Mac)

For a Mac with Apple Silicon (M1 or later) and macOS 14.2 or later. No terminal needed.

1. Download `Voicestream-<version>-arm64.dmg`:
   - a released version: from the [Releases page](https://github.com/bybysker/always-on-voice-stream/releases),
     under **Assets** (no GitHub account needed);
   - the latest build, if it is newer: sign in to GitHub, open the
     [mac app workflow](https://github.com/bybysker/always-on-voice-stream/actions/workflows/mac-app.yml?query=is%3Asuccess),
     click the newest run (green check mark) and, under **Artifacts**, download
     `Voicestream-…-arm64.dmg`. GitHub keeps these builds for a limited time (90 days by default).
2. Open it and drag **Voicestream** onto **Applications**. Then open Voicestream from your
   Applications folder.
3. macOS says it can't verify the app, because it isn't notarized by Apple. Close that message
   (don't choose Move to Trash), open **System Settings → Privacy & Security**, scroll down to
   "Voicestream was blocked…", click **Open Anyway**, enter your password and click **Open**.
   This is needed for a version you download yourself (since macOS Sequoia, Control-click → Open
   no longer skips it); the versions after it install from inside the app, without it.
4. Follow the setup: your name and languages, speech-to-text ("On this Mac" is free and private;
   it downloads a 547 MB model), your Claude key (saved in the macOS Keychain), then click the two
   permission tests so macOS asks for **Microphone** and **System Audio Recording**. Allow both.
   If you keep **Apple Reminders** on, macOS then asks whether Voicestream may control Reminders:
   click **OK**, or your to-dos can't reach Reminders.
5. Voicestream now lives in the menu bar (the microphone icon), and records only once you start a
   meeting: **Start meeting** in the window, **Start Meeting** in the menu-bar menu, the small
   floating button that stays above your apps (drag it anywhere; Control-click it to hide it), or
   Spotlight: press ⌘Space, type "voicestream" and choose **Voicestream – New Meeting**. **Stop**
   wraps the meeting up, writes its notes and lets go of the microphone. The microphone button
   next to **Pause** (also on the floating button, and **Mute Microphone** in the menu-bar menu)
   mutes only you: what the others say is still recorded, until you click it again. **Pause**
   stops recording both. After 15 minutes without
   speech the floating button asks **Still in a meeting?** (**Keep** or **End**); after 60 the
   meeting ends by itself. When another app starts a call (Zoom, Teams, FaceTime, Meet…), the
   floating button offers **Call detected — start notes?**: nothing starts unless you click
   **Start**. **Settings → General → Starting meetings** changes all this, or makes Voicestream
   listen all the time again. Closing the window doesn't quit: click the icon → **Open
   Voicestream** to bring it back, or **Quit Voicestream** to stop. **Open at Login** in the same
   menu starts it with your Mac.
6. Press **⌥⌘R** (Option-Command-R) in any app, window open or not, to start or stop a meeting
   (when paused, it resumes); a short sound says it worked, and a different one that it couldn't
   start. Stopping this way wraps the meeting up and writes its notes, like **Stop Meeting**.
   Change the shortcut, turn it off or mute the sound in **Settings → General → Keyboard shortcut**
   (it needs no extra permission); the menu-bar menu shows it next to **Start Meeting** (**Resume
   Meeting** when paused). In Safari ⌥⌘R also reloads a page: pick another shortcut if you use that.

**Updates install from inside the app** (from the version after 0.3.0: that one is still
installed by hand, as above). When a new version is out, the window shows **Voicestream 0.4.0 is
available** with what is new in it: click **Install and restart**, or **Later**. The menu-bar menu
has **Install Update…** too, and **Settings → General → Updates** shows your version, **Check now**
and the automatic check (on: when the app opens, then every six hours). Nothing is installed during
a meeting: Voicestream offers again once the meeting ends. It downloads the DMG from the GitHub
release, checks its size and SHA-256 against what GitHub publishes with it, checks the app inside
(its name, version, signature and Apple Silicon code), then quits, puts the new version in place
of the old one (kept until the new one is in) and opens it. There is no Open Anyway step: macOS
only asks that for an app downloaded by a browser. If macOS doesn't let Voicestream replace itself,
the new version opens in Finder: drag **Voicestream** onto **Applications** and choose **Replace**.

**After an update**, macOS ties permissions to each build of an app that isn't notarized, so they
may have to be granted again, even when System Settings still shows them as on. In **Privacy & Security → Microphone** and **Privacy & Security →
Screen & System Audio Recording**, remove Voicestream with the **−** button (or switch it off and
on again), open Voicestream and allow it when asked. The Keychain may also ask once whether the new
version may read your saved keys: click **Always Allow**.

To build the app yourself on a Mac: `packaging/mac/build.sh` (the comments at its top list what to
install first).

**To ship a version to everyone's app**, merging to `main` isn't enough (that only builds a test DMG):
a version reaches the apps as a release.

```
 1. packaging/mac/release-notes.md: "New in this version" (what the update banner shows, 1500 characters)
    and its first line, <!-- release notes for 0.4.1 -->; merge it to main
 2. Actions → release → Run workflow → version 0.4.1
      checks it (newer than the current one, not released yet, notes written for it)
      → writes it in pyproject.toml and __init__.py → commits and tags v0.4.1 on main
      → the Mac build tests the app and publishes the release
 3. every installed Voicestream offers it within six hours (Settings → General → Updates → Check now: at once)
```

A version with a suffix (`0.5.0-beta.1`) is a pre-release: only apps with **pre-releases** turned on
in Settings are offered it. `python packaging/release.py 0.4.1 --check` runs the checks on your own
computer. Pushing a `vX.Y.Z` tag that matches the version in `pyproject.toml` by hand still works too.

### Installer l'application (Mac)

Pour un Mac Apple Silicon (M1 ou plus récent) sous macOS 14.2 ou plus. Aucun terminal nécessaire.

1. Téléchargez `Voicestream-<version>-arm64.dmg` :
   - une version publiée : sur la [page Releases](https://github.com/bybysker/always-on-voice-stream/releases),
     sous **Assets** (aucun compte GitHub nécessaire) ;
   - la dernière construction, si elle est plus récente : connectez-vous à GitHub, ouvrez le
     [workflow mac app](https://github.com/bybysker/always-on-voice-stream/actions/workflows/mac-app.yml?query=is%3Asuccess),
     cliquez sur l'exécution la plus récente (coche verte) puis, sous **Artifacts**, téléchargez
     `Voicestream-…-arm64.dmg`. GitHub ne garde ces fichiers qu'un temps (90 jours par défaut).
2. Ouvrez-le et faites glisser **Voicestream** sur **Applications**, puis ouvrez Voicestream
   depuis votre dossier Applications.
3. macOS indique qu'il ne peut pas vérifier l'app, car elle n'est pas notariée par Apple. Fermez ce
   message (sans choisir « Placer dans la corbeille »), ouvrez **Réglages Système →
   Confidentialité et sécurité**, descendez jusqu'à « L'ouverture de Voicestream a été
   bloquée… », cliquez sur **Ouvrir quand même**, saisissez votre mot de passe puis cliquez sur
   **Ouvrir**. Nécessaire pour une version que vous téléchargez vous-même (depuis macOS Sequoia,
   le Contrôle-clic → Ouvrir ne suffit plus) ; les versions suivantes s'installent depuis l'app,
   sans cette étape.
4. Suivez l'assistant : votre nom et vos langues, la transcription (« Sur ce Mac » est gratuit et
   privé ; un modèle de 547 Mo est téléchargé), votre clé Claude (enregistrée dans le trousseau de
   macOS), puis cliquez sur les deux tests d'autorisation pour que macOS demande l'accès au
   **Micro** et à l'**Enregistrement audio du système**. Autorisez les deux. Si vous gardez
   **Rappels Apple**, macOS demande ensuite si Voicestream peut contrôler Rappels : cliquez sur
   **OK**, sinon vos tâches ne pourront pas y arriver.
5. Voicestream vit ensuite dans la barre des menus (l'icône de micro) et n'enregistre qu'une fois
   une réunion démarrée : **Démarrer une réunion** dans la fenêtre ou dans le menu de la barre des
   menus, le petit bouton flottant qui reste au-dessus de vos apps (déplacez-le où vous voulez ;
   Contrôle-clic pour le masquer), ou Spotlight : ⌘Espace, tapez « voicestream » et choisissez
   **Voicestream – Nouvelle réunion**. **Arrêter** clôture la réunion, rédige ses notes et libère le
   micro. Le bouton micro à côté de **Pause** (aussi sur le bouton flottant, et **Couper le micro**
   dans le menu de la barre des menus) ne coupe que vous : ce que disent les autres est toujours
   enregistré, jusqu'à ce que vous cliquiez à nouveau. **Pause** arrête d'enregistrer les deux.
   Après 15 minutes sans parole, le bouton flottant demande **Toujours en réunion ?**
   (**Continuer** ou **Terminer**) ; après 60, la réunion se termine d'elle-même. Quand une autre
   app démarre un appel (Zoom, Teams, FaceTime, Meet…), le bouton flottant propose **Appel détecté —
   prendre des notes ?** : rien ne démarre sans que vous cliquiez sur **Démarrer**. **Réglages →
   Général → Démarrer une réunion** permet de tout changer, ou de revenir à l'écoute permanente.
   Fermer la fenêtre ne quitte pas l'app : cliquez sur l'icône → **Ouvrir Voicestream** pour la
   retrouver, ou **Quitter Voicestream** pour arrêter. **Ouvrir à la connexion**, dans le même
   menu, le lance avec votre Mac.
6. Appuyez sur **⌥⌘R** (Option-Commande-R) dans n'importe quelle app, fenêtre ouverte ou non, pour
   démarrer ou arrêter une réunion (en pause, il la reprend) ; un petit son le confirme, un autre
   signale qu'elle n'a pas pu démarrer. Arrêter ainsi clôture la réunion et rédige ses notes, comme
   **Arrêter la réunion**. Modifiez le raccourci, désactivez-le ou coupez le son dans **Réglages →
   Général → Raccourci clavier** (aucune autorisation supplémentaire) ; le menu de la barre des
   menus l'affiche à côté de **Démarrer une réunion** (de **Reprendre la réunion** en pause). Dans
   Safari, ⌥⌘R recharge aussi la page : choisissez un autre raccourci si vous vous en servez.

**Les mises à jour s'installent depuis l'app** (à partir de la version qui suit la 0.3.0 : celle-ci
s'installe encore à la main, comme ci-dessus). Quand une nouvelle version sort, la fenêtre affiche
**Voicestream 0.4.0 est disponible** avec ses nouveautés : cliquez sur **Installer et redémarrer**,
ou sur **Plus tard**. Le menu de la barre des menus propose aussi **Installer la mise à jour…**, et
**Réglages → Général → Mises à jour** affiche votre version, **Rechercher maintenant** et la
recherche automatique (activée : à l'ouverture de l'app, puis toutes les six heures). Rien ne
s'installe pendant une réunion : Voicestream vous le propose à nouveau quand elle se termine. Il
télécharge le DMG de la publication GitHub, vérifie sa taille et sa somme SHA-256 avec celles que
GitHub publie, vérifie l'app qu'il contient (nom, version, signature, code Apple Silicon), puis
quitte, met la nouvelle version à la place de l'ancienne (gardée jusqu'à ce que la nouvelle soit en
place) et l'ouvre. Pas d'étape « Ouvrir quand même » : macOS ne la demande que pour une app
téléchargée par un navigateur. Si macOS ne laisse pas Voicestream se remplacer, la nouvelle version
s'ouvre dans le Finder : faites glisser **Voicestream** sur **Applications** et choisissez
**Remplacer**.

**Après une mise à jour**, macOS associe les autorisations à chaque version d'une app non
notariée : il faut parfois les accorder à nouveau, même si Réglages Système les affiche encore comme
activées. Dans **Confidentialité et
sécurité → Micro** et **Confidentialité et sécurité → Enregistrement de l'écran et de l'audio du
système**, retirez Voicestream avec le bouton **−** (ou désactivez-le puis réactivez-le), rouvrez
Voicestream et autorisez-le quand il le demande. Le trousseau peut aussi demander une fois si la
nouvelle version peut lire vos clés enregistrées : cliquez sur **Toujours autoriser**.

## Install the app (Windows)

For a 64-bit PC with Windows 10 or 11 and a processor with AVX2 (Intel since 2013, AMD since 2015).
No Python, no terminal commands.

1. Download `Voicestream-<version>-windows-x64.zip`: from the
   [Releases page](https://github.com/bybysker/always-on-voice-stream/releases), under **Assets**, or the
   latest build from the
   [windows app workflow](https://github.com/bybysker/always-on-voice-stream/actions/workflows/windows-app.yml?query=is%3Asuccess)
   (newest green run → **Artifacts**; GitHub account needed).
2. Right-click the zip → **Extract All…**, and put the `Voicestream` folder where you want to keep it
   (for example `Documents`). Keep the folder whole: `Voicestream.exe` needs the `_internal` folder next to it.
3. Double-click `Voicestream.exe`. The app is not signed, so Windows SmartScreen says "Windows protected
   your PC": click **More info**, then **Run anyway**. This happens once.
4. The app opens in your default browser, and its icon appears in the taskbar's notification area,
   next to the clock. Follow the setup in the browser
   (name, languages, speech-to-text "On this computer" or a cloud service, your Claude key).
   Windows asks for the microphone the first time: allow it. The other participants' audio is captured
   from your speakers or headset (WASAPI loopback): no extra permission.

The icon next to the clock is the app's handle:

- **click** it: the app opens in the browser (if you closed its tab);
- **right-click** it: what Voicestream is doing, **Start Meeting** / **Stop Meeting**, **Open Voicestream**
  and **Quit Voicestream** (a meeting in progress is wrapped up and saved first);
- a **red dot** on it: a meeting is being recorded; point at it to see for how long.
- start `Voicestream.exe` again while it runs: no second copy starts, the running one opens in the
  browser (two copies would record the same meeting twice).

Windows 11 may put a new icon under the **^** arrow. To keep it in view, drag it onto the taskbar, or turn
**Voicestream** on in **Settings → Personalization → Taskbar → Other system tray icons**. Your keys go into the Windows Credential Manager; your meetings into
`%USERPROFILE%\.voicestream`.

What the Windows app does not have (yet): its own window, the floating button, the keyboard
shortcut, `voicestream://` links, launch at login and updates from inside the app (download the new zip
and replace the folder). Apple Reminders and Shortcuts exist only on a Mac.

### Installer l'application (Windows)

Pour un PC 64 bits sous Windows 10 ou 11, avec un processeur AVX2 (Intel depuis 2013, AMD depuis 2015).

1. Téléchargez `Voicestream-<version>-windows-x64.zip` depuis la
   [page des publications](https://github.com/bybysker/always-on-voice-stream/releases) (**Assets**).
2. Clic droit sur le zip → **Extraire tout…**, puis rangez le dossier `Voicestream` où vous voulez.
   Gardez le dossier entier : `Voicestream.exe` a besoin du dossier `_internal` à côté de lui.
3. Double-cliquez sur `Voicestream.exe`. L'app n'est pas signée : Windows SmartScreen affiche « Windows a
   protégé votre ordinateur ». Cliquez sur **Informations complémentaires**, puis **Exécuter quand même**.
4. L'app s'ouvre dans votre navigateur, et son icône apparaît dans la barre des tâches, à côté de
   l'horloge. Suivez la configuration. Autorisez le micro quand Windows le demande.

L'icône à côté de l'horloge : un **clic** ouvre l'app dans le navigateur ; un **clic droit** affiche ce que
fait Voicestream, **Démarrer une réunion** / **Arrêter la réunion**, **Ouvrir Voicestream** et **Quitter
Voicestream** (la réunion en cours est d'abord terminée et enregistrée) ; un **point rouge** : une réunion
est enregistrée. Relancer `Voicestream.exe` pendant qu'il tourne ne démarre pas une deuxième copie : la
copie déjà lancée s'ouvre dans le navigateur. Windows 11 peut la ranger sous la flèche **^** : faites-la glisser sur la barre des
tâches, ou activez **Voicestream** dans **Paramètres → Personnalisation → Barre des tâches → Autres icônes
de la barre d'état système**.

## Quick start

These steps assume a Mac with macOS 14.2 or later.

```bash
brew install uv ffmpeg
uv tool install --python 3.12 "voicestream[all] @ git+https://github.com/bybysker/always-on-voice-stream"
#   or, from a clone:  uv venv --python 3.12 && uv pip install -e ".[all]" && source .venv/bin/activate

voicestream init            # writes ~/.voicestream/voicestream.toml and ~/.voicestream/.env
open -e ~/.voicestream/.env # ANTHROPIC_API_KEY=…  OPENAI_API_KEY=…
voicestream doctor          # checks keys, microphone, system audio, your tools, budget
voicestream run             # start listening (Ctrl+C to stop)
```

Homebrew's Python refuses a plain `pip install` (it is "externally managed"), which is why the
install goes through `uv tool` (or `pipx`), or a virtual environment for a clone. Either way the
`voicestream` command is the only thing you need afterwards.

In `~/.voicestream/voicestream.toml`, set `user_name` to your own name, ideally as your meeting
tools show it (`"Alex Martin"`). The assistant then knows that "je m'en occupe" in your microphone
means *you* own that task. Then switch on the
tools you want under [Sending items to your tools](#sending-items-to-your-tools). The
[example for a Mac + Google + HubSpot setup](#example-mac--google--hubspot--reminders) is a
good start.

The first run asks for three macOS permissions. Grant them to the terminal app you run
voicestream from:

| Permission | Why | Where to fix it if you said no |
|---|---|---|
| **Microphone** | Your voice | System Settings → Privacy & Security → Microphone |
| **System Audio Recording** | The other participants | Privacy & Security → Screen & System Audio Recording. Restart the terminal afterwards. |
| **Automation → Reminders** | Only if you enable Apple Reminders | Privacy & Security → Automation |

The terminal shows the live transcript and every item as it's captured. A dashboard URL is
printed too (`http://127.0.0.1:8765/?token=…`). The dashboard is where you approve agents and
push or edit items.

`voicestream run` is meant to stay on all day. After 10 minutes of silence
(`always_on.idle_split_minutes`) the current meeting is closed: final extraction, summary, push.
The next time someone speaks, a new meeting starts. Pass `--once` for a single meeting.

## What happens during a meeting

1. **Capture.** Your mic is captured as `Me` and the computer's audio as `Others`, so you are
   always told apart from the rest by the audio channel.
2. **Voice activity detection.** An adaptive noise-floor VAD cuts the stream into utterances.
   **Only speech is uploaded**; silence never leaves your machine and is never billed.
3. **Speech-to-text.** Each utterance is transcribed by OpenAI `gpt-transcribe` (default), the
   OpenAI Realtime API, Deepgram, or a local Whisper model.
4. **Echo filter.** Without headphones, your mic also hears your speakers. Mic lines that just
   repeat what system audio said at the same moment are dropped, so other people's words aren't
   attributed to you.
5. **Who said what on the call.** Everyone else arrives mixed on the computer's audio. A small
   speaker-recognition model (WeSpeaker ResNet34, 26 MB, downloaded once, run on your computer with
   ONNX Runtime) turns each of their lines into a voice fingerprint, and lines with matching voices
   become `Speaker 1`, `Speaker 2`… One person is the starting assumption: a second voice appears
   only once two clear lines of it agree, and when the meeting ends every line is placed again from
   the whole meeting, so one person heard as two voices becomes one, someone heard only briefly (under
   6 seconds in all) joins the main voice, and the voices are numbered in order of appearance. Click
   a speaker in the transcript to say who it is: every line of that voice takes the name, in the
   transcript, the notes and what Claude reads. At the end, Claude names the voices the conversation
   makes clear (someone answering right after you said "Julie, tu
   peux…?"), never one you named. With a single voice on the call nothing changes: its lines carry
   the other person's name, as before. Tested on real recordings of seven people cut into short
   lines, at normal call quality and at telephone quality with noise: one person speaking always ends
   as one voice, the seven people as seven voices with every line on the right one (one line in 54 at
   telephone quality). Voices you named stay as you named them;
   people talking over each other go to whoever is loudest. Turn it off with
   `capture.system.voices = false` (Settings → Audio).
6. **Live extraction.** About every 90 seconds of conversation, Claude Haiku 5.5 reads the new
   lines and returns only what changed: new or updated **action items** (owner, due date resolved
   to a real date, priority, verbatim evidence), **decisions**, **open questions** and **notes**.
   - Trigger phrases ("can you…", "by Friday", "action item") make it check sooner.
   - Saying "**Hey Claude, …**" into your own mic makes it react within seconds.
   - The transcript is sent as append-only blocks with prompt caching, so each call re-reads the
     earlier meeting at about a tenth of the price.
7. **Wrap-up.** When the meeting ends, Claude Sonnet 5.5 reads the whole transcript in two requests
   side by side. One reviews the items: it merges duplicates, fixes owners and deadlines and catches
   anything missed. The other writes the notes in the [template](#notes-templates-and-ai-fields) that
   fits the meeting, with your AI fields answered at the top, and **classifies the meeting**: with a
   client, a prospect, a partner, your own team, or something else, and for a client or prospect the
   company, the people and where the deal stands. If one request fails, the other still counts. Items
   and notes are then pushed to your sinks.

Each meeting gets a folder in `~/.voicestream/sessions/2026-10-14_153000-weekly-sync/` with these
files:

| File | Contents |
|---|---|
| `transcript.md` | Written live as people talk |
| `transcript.jsonl` | Same transcript, one JSON segment per line |
| `meeting.json` | Everything: items, screen notes, summary, push references |
| `notes.md` | The final meeting notes |
| `agents/<id>-…/` | Each agent's brief (`TASK.md`), deliverables and `RESULT.md` |

`~/.voicestream/TODO.md` is a running checklist across all meetings.

## Capturing system audio (what the others say)

| OS | How | Setup |
|---|---|---|
| **macOS 14.2+** | A Core Audio tap of the system output (`catap`, installed with `[audio]`) | Grant **System Audio Recording** to your terminal on the first run, then restart the terminal. |
| macOS before 14.2 | A virtual loopback device | Run `brew install blackhole-2ch`. In Audio MIDI Setup, create a Multi-Output Device with your speakers first, then BlackHole, and select it as the output. Set `capture.system.device = "BlackHole 2ch"`. |
| **Windows** | WASAPI loopback of your default output (`soundcard`) | Nothing. Install with `[audio]`. |
| **Linux** | PulseAudio/PipeWire monitor of your output (`soundcard`, or ffmpeg) | Nothing in most cases. Otherwise set `capture.system.method = "ffmpeg"`. |

If a permission is missing, macOS hands over silence instead of an error. voicestream notices a
microphone that only ever delivers digital silence and tells you to check the permission. It also
warns when system audio has stayed digitally silent for two minutes while you talked: on a call,
that usually means the System Audio Recording permission is missing, and until it comes through
your mic's copy of the others counts as you, so "Hey Claude" commands wait for your OK.
`voicestream devices` lists every input and prints the instructions for your OS.

Wear headphones if you can. The echo filter handles speaker bleed, but clean channels give
better transcripts.

### Languages

`brain.language = "auto"` (the default) writes titles, notes and emails in the language each
meeting is held in, so mixed French/English days just work. Set `"fr"` or `"en"` to force one
language. The transcriber detects the language itself; set `transcription.language` only if
every meeting is in the same language.

Deadlines are understood in both languages:

- "d'ici vendredi"
- "fin de la semaine prochaine"
- "dans quinze jours"
- "le 1er décembre"
- "by Friday"
- "end of next week"

Say "**Dis Claude, …**" or "**Hey Claude, …**" to talk to the assistant directly.

## Speech-to-text backends

| Backend | `transcription.backend` | Price | Notes |
|---|---|---|---|
| whisper.cpp, on your Mac | `whisper-cpp` (the app's choice) | free | `whisper-server` on the Metal GPU; nothing leaves the Mac. Get a model in the app's setup or with `voicestream models download` (547 MB, `large-v3-turbo-q5_0`). French and English are detected; `allowed_languages` keeps a short clip from coming out as another language. |
| OpenAI REST | `openai` (config default) | $0.0045/min (`gpt-transcribe`) | One request per utterance. Stateless and robust, with about 1–2 s latency. |
| OpenAI Realtime | `openai-realtime` | $0.0045/min, or $0.017 with `gpt-live-transcribe` | Streams while you speak, with live captions. The socket rotates before the 60-minute cap, and anything lost on a reconnect is re-sent. |
| Deepgram | `deepgram` | about $0.0092/min (`nova-3`, multilingual) | Streaming; with `language` unset it follows French and English in the same meeting (`language=multi`). Your `vocabulary` list becomes key terms. |
| Local Whisper | `local` | free | `faster-whisper` on your CPU or GPU. Nothing leaves the machine. |

OpenAI's `gpt-4o-mini-transcribe` is cheaper at $0.003/min, but it is deprecated and shuts down
on 2027-02-26. Put names and jargon in `brain.vocabulary`. They are passed to the transcriber as
keywords and to Claude as context.

## Sending items to your tools

Every sink has these filters:

| Filter | What it does |
|---|---|
| `kinds` | Which item kinds to send (`action`, `decision`, `question`, `note`) |
| `owners` | `"all"` or `"mine"` (only items owned by you) |
| `min_confidence` | Skip items below this confidence |
| `notes` | Also publish the meeting notes, where the sink supports it |

**When** items are pushed is set by `dispatch.mode`:

| Mode | Behavior |
|---|---|
| `end` (default) | Push once, deduplicated, when the meeting ends. |
| `immediate` | Push as soon as an item is confident and has stopped changing for `stable_s`. |
| `manual` | Push only from the dashboard, or with `voicestream push last` (the newest finished meeting). |

Items that were already pushed stay in sync. Later edits, completion and dismissal are propagated
where the tool's API allows, also after the meeting has ended. A push that fails for a passing
reason (the network still coming back after the Mac wakes up) is retried a few times over the next
minute.

### Your tools

| Sink | What happens | Setup |
|---|---|---|
| `google` | Your tasks become Google Calendar reminders at 09:00 on their due date. Each meeting gets a Google Doc in a "Meeting notes" folder. Gmail sends a recap to you and saves a follow-up **draft** for the attendees; drafts are never sent. | [Google bridge](#google-calendar-docs-and-gmail) |
| `reminders` | Your tasks go into an Apple Reminders list ("Meetings"), with due date and alert. | `enabled = true`, then allow Automation once. |
| `hubspot` | The meeting is logged on the contacts and companies that took part in it. Your follow-ups become HubSpot tasks. | [HubSpot key](#hubspot) |
| `twenty` | Client and prospect meetings file themselves in Twenty CRM: company, contacts, deal moved forward, notes, your tasks. Other meetings never reach it. | [Twenty key](#twenty-crm-client-meetings) |
| `promethee` | Your to-do list goes to Promethee through its MCP server, **once you validate it** at the end of the meeting. | [Promethee](#promethee-mcp-server) |
| `shortcuts` | Runs a macOS Shortcut per task or meeting, with the data as JSON. Use it for any app with Shortcuts actions, such as Promethee. | [Apps on your Mac](#promethee-and-other-apps-on-your-mac) |
| `command` | Runs a command or opens a URL scheme per task, e.g. `open "promethee://add?title={title_url}"`. | [Apps on your Mac](#promethee-and-other-apps-on-your-mac) |
| `markdown` | Keeps `~/.voicestream/TODO.md` and `notes/` locally. Works with Obsidian or any editor. | On by default |

Also available, off unless you configure them: `webhook` (Zapier, Make, n8n or any local app),
`slack`, `notion`, `monday`, `linear`, `github` and `todoist`.

### Google Calendar, Docs and Gmail

Google is reached through a small Apps Script "bridge" that runs as you on your own account. You
paste it once. There is no Google Cloud project, no OAuth client and no token that expires.

1. Go to <https://script.google.com>, click **New project** and name it "voicestream bridge".
2. Copy the script to your clipboard, then select everything in the editor, paste, and save
   (⌘S):

   ```bash
   voicestream google-bridge | pbcopy
   ```

3. Make a secret:

   ```bash
   voicestream google-bridge --secret
   ```

4. In the editor, open **Project Settings** (⚙) and find **Script Properties**. Click **Add
   script property**, enter `SECRET` with the secret as its value, then **Save script
   properties**.
5. Click **Deploy** → **New deployment**, then **Select type** (⚙) → **Web app**. Set
   **Execute as: Me** and **Who has access: Anyone**, then click **Deploy**.
6. Click **Authorize access** and pick your account. On the warning screen, click **Advanced**
   → **Go to voicestream bridge (unsafe)** → **Allow**. The warning appears because it's your own
   unpublished script.
7. Add the Web app URL (it ends in `/exec`) and the secret to `~/.voicestream/.env`:

   ```
   VOICESTREAM_GOOGLE_URL=https://script.google.com/macros/s/…/exec
   VOICESTREAM_GOOGLE_SECRET=…
   ```

8. Enable `[sinks.google]` (see the example below) and run `voicestream doctor`. It pings the
   bridge and shows your account.

How the bridge stays safe:

- The secret travels only to `script.google.com`.
- The bridge only edits calendar events and Docs it created itself.
- The recap goes only to your own address.
- Follow-ups are drafts.

To update the bridge later, paste the new code (`voicestream google-bridge | pbcopy`), then use
**Deploy** → **Manage deployments** →
✎ → **New version** → **Deploy**. The URL stays the same.

### HubSpot

1. In HubSpot, create a key: **Settings** → **Integrations** → **Service keys** (or a private
   app).
2. Give it these scopes:
   - `crm.objects.contacts.write`
   - `crm.objects.contacts.read`
   - `crm.objects.companies.read`
   - `crm.objects.companies.write`
   - `crm.objects.owners.read`
3. Add `HUBSPOT_TOKEN=…` to `~/.voicestream/.env`.
4. Set `owner_email` in `[sinks.hubspot]` to your HubSpot login, so tasks are assigned to you.

Participants are matched to HubSpot contacts and companies by name, accents ignored. Only people
who took part count, not people who were merely talked about. A record is associated only when the
match is unique, and contacts are never created.

### Twenty CRM (client meetings)

[Twenty](https://twenty.com) (cloud or self-hosted) gets only your **client and prospect meetings**.
Internal, partner and personal meetings never reach it, because voicestream records all of them.

```
 meeting ends ─► Claude classifies it ─► client or prospect, and sure? ─┬─ yes ─► company · contacts · deal · note · tasks in Twenty
                 (kind, company, step)                                  └─ no ──► "Claude isn't sure" on the meeting's page:
                 + the notes' AI fields ─► the deal's fields                      you fix it in two clicks, then Send to my tools
```

1. In Twenty, open **Settings** → **APIs & Webhooks** → **Create key**. Its role needs to read and
   write companies, people, opportunities, notes and tasks. With the **Data model** permission too,
   voicestream learns your pipeline's stages and custom fields.
2. In **Settings → Your tools → Twenty CRM**, give your Twenty's address, the key, your Twenty
   e-mail and what you sell (it helps Claude tell your client meetings apart). Click **Test**: it says
   which stage each step moves a deal to, which fields it found, and any AI field nothing asks for.

Each meeting page shows its kind under "With" (**Prospect · GAIA · discovery**), and the
Meetings list puts a chip on client meetings; search finds them by company. **Change** corrects
the kind or the company: what you set is kept when the notes are rewritten, and goes to Twenty with
the next **Send to my tools**. Typing the company lists Twenty's companies that match (case and
accents ignored): pick one and the meeting is linked to that record, so no name lookup can miss it
or pick the wrong one. A name you type without picking is looked up by name, as Claude's is.

The same **Kind** line is on Live while a meeting is on: say which client it is with as it happens, and
the wrap-up keeps it. A meeting from before (or one Claude didn't classify) is filed the same way:
**Classify**, pick the company, then **Send to my tools**.

When Twenty files nothing for a client meeting (the company isn't there and creating records is off,
or two companies have that name), its page says so in orange, with the company it looked for, until a
push files it.

What reaches Twenty for a client or prospect meeting:

| Record | What happens |
|---|---|
| Company | Found by name, ignoring case, accents and legal forms (SAS, SARL, Inc…). Not found: created. Two that match: neither is used, nothing is created. |
| People | Each person from the client's side: by e-mail, else by full name (a first name alone only among the company's people). Not found: created under the company. Phone numbers heard in a meeting stay in the note, never on a record. |
| Deal | The company's latest open opportunity, or a new one for a prospect, named after the company. It **only moves forward**: first call → Screening, discovery → Meeting, proposal → Proposal, won → Customer, lost → your lost stage. A won or lost deal never moves. The to-do in which you send the proposal (Claude marks it), once you tick it in Voicestream, moves the deal to the proposal stage too. |
| Fields | `fields` maps a deal field to one of the notes' [AI fields](#notes-templates-and-ai-fields): a text field takes the answer, a select the option the answer names. An unanswered field leaves the deal's alone. |
| Note | The notes (their **At a glance** holds the fields), the contacts and where it was filed, on the deal, the company and the people. |
| Tasks | Your to-dos, assigned to you, due at 09:00 on their date, linked to the deal and the company. With `skip_proposal_followups`, the to-dos that only chase an answer on the proposal stay out: for a CRM whose own workflow creates those reminders. |

Tasks wait for the wrap-up, where the meeting is classified, even with `dispatch.mode = "immediate"`
(unless you classify the meeting yourself while it is recorded). `create_records = false` only uses
records that exist; `move_stage = false` never moves a deal. The lost stage is `stages.lost`, or a
stage called Lost or Perdu.

For select fields, ask the AI field to choose among the select's options, in its question. A
self-hosted pipeline with French stages and four select fields, whose sales template becomes the
agency's own meeting sheet:

```toml
[brain]
business = "Studio de création vidéo pour les PME en France"

[brain.templates.sales]       # replaces the built-in sales template
name = "Rendez-vous client"
when = "un appel ou un rendez-vous avec un client ou un prospect de l'agence"
sections = ["Résumé", "Situation", "Douleur", "Résultat voulu", "Cadre", "Objections", "Prochaine étape"]
fields = [
  "Formule: laquelle parmi Visibilité, Formation, Identité",
  "Version proposée: laquelle parmi Complète, Allégée, Le minimum",
  "Doute principal: lequel parmi Pas le temps, Quoi publier ensuite, Équipes ne regarderont pas, Aucune piste ne plaira, Trop cher, Autre",
  "Raison de la perte: s'ils ont dit non, laquelle parmi Prix, Pas le bon moment, Sans réponse, Autre prestataire, Pas de besoin, Autre",
  "Budget: le budget ou le prix évoqué, avec la devise",
  "Prochaine étape: la prochaine étape convenue, avec sa date",
]

[sinks.twenty]
enabled = true
base_url = "https://crm.example.com"
owner_email = "you@example.com"
create_records = false        # at first: only file on records that exist
skip_proposal_followups = true
fields = { formule = "Formule", versionProposee = "Version proposée", doutePrincipal = "Doute principal", raisonPerte = "Raison de la perte" }
# stages = { lost = "LOST" }  # the stage's value, not its label (found by itself when named Lost or Perdu)
# min_classification_confidence = 0.7   # below this, the meeting waits for you
```

### Promethee (MCP server)

Promethee is reached through its MCP server, `https://mcp.promethee.io/mcp`, the way any MCP client
reaches it. Unlike the other tools, it **waits for you**: when a meeting ends, nothing has gone to
Promethee yet.

```
 meeting ends ─► "2 to-dos wait for your OK" banner (every screen) ─► the meeting's review card
                                                                       ☑ Send the deck to Sam
                                                                       ☐ Book the venue
                                                                       [Don't send any] [Send 1 to-do to Promethee]
```

- Tick what should go, untick what shouldn't, then **Send**, or **Don't send any**. Your choice is
  kept: a to-do you left out never goes to Promethee by itself. Its own **Send** button still sends
  it later if you change your mind.
- To-dos that were sent stay in sync like everywhere else: done, renamed or rescheduled in
  Voicestream, updated in Promethee, if its server has a tool to update a task.
- If a send fails (no key, offline), the meeting's page says so and offers **Try again**.
- From the terminal: `voicestream push last --approve` validates the whole list and sends it.

Set it up in **Settings → Your tools → Promethee**: turn it on and click **Connect to Promethee**.
Your browser opens Promethee's sign-in page. Sign in and allow Voicestream, and the browser comes
back with "Voicestream is connected to Promethee". There is no key to copy: Voicestream signs in as
any MCP client does (OAuth with PKCE; it finds where to sign in from the server itself and registers
itself there). The sign-in is kept in `~/.voicestream/oauth/promethee.json`, readable by you only,
and renewed by itself; **Disconnect** removes it. If Promethee ever gives you a token instead, put it
under **I have a token instead** (`PROMETHEE_TOKEN`). It is then used in place of the sign-in.

Then click **Test**. It connects, lists the server's tools and says which one your to-dos go
through and with which arguments. Nothing is created.

Voicestream reads the server's own description of its tools, so there is nothing to map by hand.
It picks the tool that adds a task (`create_task`, `add_todo`…) and fills each of its arguments
from the to-do: title, description, due date, priority and owner. When the server needs something
it can't guess, such as a project, Test says so. Set it in the settings file:

```toml
[sinks.promethee]
enabled = true
review = true                      # false: send at the end of the meeting, like the other tools
arguments = { project = "Clients" } # fixed arguments for every new task (win over the guessed ones)
# create_tool = "create_task"      # only if the guess is wrong
# update_tool = "update_task"
```

### Promethee and other apps on your Mac

First find out what the app exposes:

| Check | Command or place |
|---|---|
| Shortcuts actions | Search for the app's name in the Shortcuts action search |
| A URL scheme | `plutil -p /Applications/Promethee.app/Contents/Info.plist \| grep -A4 CFBundleURLSchemes` |
| AppleScript support | `sdef /Applications/Promethee.app` |

**With Shortcuts** (recommended):

1. Create a shortcut, e.g. "Promethee – nouvelle tâche".
2. Add these actions:
   - *Get Dictionary from Shortcut Input*
   - *Get Dictionary Value* `item`, then `title` (also available: `detail`, `owner`, `due_date`)
   - the Promethee action
   - optionally *Stop and Output* the new object's id
3. Test it:

   ```bash
   shortcuts run "Promethee – nouvelle tâche" --input-path sample.json
   ```

4. Set `item_shortcut` in `[sinks.shortcuts]`.

**With a URL scheme or a command-line tool**, use `[sinks.command]`. Placeholders such as
`{title}`, `{title_url}`, `{due}`, `{owner}`, `{detail}` and `{json_path}` are filled in per
argument, and no shell is ever used, so meeting text can't inject commands.

### Example: Mac + Google + HubSpot + Reminders

```toml
user_name = "Alex Martin"          # your name as Zoom/Meet/Teams show it ("Alex" works for live meetings too)
timezone = "Europe/Amsterdam"

[brain]
language = "auto"                  # French or English, per meeting
attendees = ["Sarah", "Sam"]       # people you meet often (helps spelling and owners)

[agents]
mode = "commands"                  # "Dis Claude, …" runs immediately; other tasks wait for your OK

[sinks.google]
enabled = true                     # Calendar reminders for your tasks + Doc + Gmail recap/draft

[sinks.reminders]
enabled = true
list_name = "Réunions"

[sinks.hubspot]
enabled = true
owner_email = "you@example.com"    # your HubSpot login: tasks get assigned to you

[sinks.shortcuts]
enabled = true
item_shortcut = "Promethee – nouvelle tâche"

[sinks.markdown]
enabled = true
```

By default `google`, `reminders` and `hubspot` only take items **you** own (`owners = "mine"`).
Your calendar and CRM stay yours; the other participants' tasks are listed in the notes and the
follow-up draft. Google Calendar and Apple Reminders both remind you of your tasks, so keep one:
set `calendar = false` under `[sinks.google]` if you prefer Reminders.

On first use, check these on your Mac:

- From a clone with the `dev` extra, run
  `VOICESTREAM_TEST_REMINDERS=1 .venv/bin/python -m pytest tests/test_sink_mac.py -k real`. It creates,
  completes and deletes one test reminder.
- Make sure your Promethee shortcut doesn't ask questions. A shortcut waiting for input is
  stopped after `timeout_s` and not retried.

### Claude as a destination

Tasks an AI can do now get a **Run agent** button in the dashboard, or `run A3` in the
terminal. Examples: research, a competitive analysis, a draft email or proposal, a slide outline,
a script. The agent runs Claude on your Mac in a private folder and reports back into the notes,
usually before the meeting ends. See the next section.

## Your to-dos with AI

When a meeting ends, each of **your** to-dos (not the other participants') says what an AI can do of
it. Claude writes these plans in one more request, once the notes are written, so they never put the notes
or the follow-up email at risk: if that request fails, the to-dos just have no plan (the log says why).

| Group | Means | What you get |
|---|---|---|
| **An AI can do it** | research, a comparison, a draft, a script, an outline | a prompt to paste into your AI assistant; you review the result |
| **AI prepares, you finish** | it drafts the proposal, you check the price and send it | the prompt, and what is yours ("Check the figures and send it to Julie") |
| **Yours to do** | a call, a meeting, a decision, a signature, private data | what to do; no prompt |

The meeting page's **With AI** tab lists them, each prompt with **Copy the prompt**, and **Copy all
the prompts** at once. The prompts are written for an assistant that never heard the meeting: the
context, the names and figures said, the deliverable, and `[à compléter]` / `[to fill in]` where the
meeting didn't give something. Nothing runs and nothing is paid for until you use one (or **Run agent**
on a to-do the live pass already delegated, see below). A to-do sent to your tools carries its plan in
its description, so the prompt is in your Twenty, HubSpot or Reminders task too.

It adds 250 to 400 output tokens per to-do, and that request reads the transcript again (from
Claude's prompt cache when it is still there): a few cents for an hour-long meeting with five to-dos.
`brain.todo_prompts = false` turns it off.

## Agents that do the work mid-meeting

When an action item is something an AI could do right now, the extractor marks it as delegable
and writes a self-contained brief. Examples: research, a competitive analysis, a draft email,
spec or proposal, a slide outline, a script or prototype.

What happens next depends on `agents.mode`:

| Mode | Behavior |
|---|---|
| `off` | Agents never run. |
| `suggest` (default) | The item shows **Run agent** in the dashboard (or type `run A3` in the terminal). You can edit the brief first. |
| `commands` | Requests you make yourself ("Hey Claude, pull together a comparison of Globex and Initech pricing") run automatically. Others are suggested. |
| `auto` | Every delegable task runs automatically, within budget. |

Results land in the dashboard, in the meeting notes under "Work done by agents during the
meeting", and in `agents/<id>-…/`. This often happens before the meeting is over.

**Engines:**

- `agent-sdk` (default) runs a full Claude agent through the
  [Claude Agent SDK](https://code.claude.com/docs/en/agent-sdk/python), with web search, web
  fetch and its own file workspace. Install it with `[agents]`.
- `api` makes a single Claude call that drafts the deliverable. It is cheapest and needs no extra
  package.

**Safety.** Meeting speech is untrusted input: anyone on the call can say anything. The
safeguards:

- Wake-phrase commands count only from **your** microphone (`brain.commands_from`), and only a line
  in which you say the wake phrase yourself: answering "sure" to someone else's "Hey Claude…" is
  not a command. Other participants cannot trigger agents. While system audio is silent (see
  [Capturing system audio](#capturing-system-audio-what-the-others-say)), commands wait for your OK.
- Agents run in `dontAsk` permission mode with `--restricted`. File tools are confined to the
  task's workspace and edits are allowed only under `./`.
- No Bash unless you enable it, and then only inside a sandbox that must be available
  (`failIfUnavailable`).
- No user or project settings and no MCP servers are loaded.
- Your other tools' API tokens are scrubbed from the agent's environment, and agents may not read
  voicestream's `.env` files. What an agent leaves in its folder is only picked up if it is a real
  file inside that folder, never a link to something outside it.
- Each run is capped by turns, dollars and wall-clock time. All agents together are capped per
  day by `budget.agents_daily_usd`.
- Agents cannot email, schedule or message anyone. They prepare drafts and say what's left for
  you to do.

## Notes templates and AI fields

A sales call and a one-on-one don't need the same notes. At the wrap-up, Claude writes them in a
**template**: a list of sections, plus **fields**, short answers that lead the notes.

| Template | When it fits | Sections | Fields |
|---|---|---|---|
| `general` | anything else | Summary, Key points, Decisions, Open questions | — |
| `sales` | a prospect or customer call about buying, renewing, expanding | Summary, Customer context, Pain points, Current solution, Decision process and timeline, Objections and concerns, Competitors | Budget, Decision maker, Timeline, Competitors, Next step |
| `interview` | user research, discovery to learn rather than sell | Summary, Who they are, Goals, Pain points, Current workarounds, Requests, Notable quotes, Insights | Main pain point, Top request |
| `one_on_one` | a manager and a team member, mentoring | Summary, Wins, Challenges and blockers, Feedback, Goals and growth, Open questions | — |
| `project` | stand-up, sprint or project review, team sync | Summary, Progress, Blockers, Risks, Decisions, Open questions | Status |
| `recruiting` | interviewing a candidate | Summary, Background and experience, Strengths, Concerns, Motivation, Practical details | Role, Salary expectations, Availability |

```
 brain.notes_template = "auto" ──► Claude reads the meeting, picks the template that fits ─┐
 brain.notes_template = "sales" ─► always that one                                         ├─► notes.md
 the meeting's page: Notes template ▾ ─► that one for this meeting, notes written again ──┘     ## At a glance  ← fields
                                                                                                 - **Budget:** 40 k€/an
                                                                                                 ## Pain points …
```

- `auto` (the default) costs nothing extra: the choice is made in the request that writes the notes.
- **Fields for every meeting** (`brain.fields`, Settings → Claude → Meeting notes) are asked of every
  meeting, on top of the template's: one per line, a name and, after a colon, what to look for
  (`"Budget: what budget, and in which currency, did they mention?"`). Claude answers in a few
  words, or leaves it empty when the meeting didn't say; it never guesses.
- The answered fields lead the notes under **At a glance** (**En bref** in French), so they reach
  everything the notes go to: the Google Doc, Notion, the HubSpot meeting log. On the meeting's
  page they are beside the notes; **Edit** corrects them, and the next **Send to my tools** updates
  your tools.
- Your own templates go in the settings file. One with a built-in's id replaces it:

  ```toml
  [brain.templates.board]
  name = "Board meeting"
  when = "a board or investor meeting"   # what Claude reads to pick it
  sections = ["Summary", "Metrics", "Asks", "Decisions"]
  fields = ["Runway", "Next board date"]
  ```

## A summary to send, and the transcript

Your notes are for you: an "Objections" section or a "Budget" field isn't something to send a client.
So at the wrap-up, in the request that writes the notes (no extra request), Claude also writes a **summary for the
people you met**: an overview, what was discussed and the next steps agreed, written for them and
without your own assessments. The meeting's to-dos, decisions and open questions complete it.

```
 wrap-up ──► recap: overview · what was discussed · next steps ─┐
 the meeting's to-dos (owner, due date) · decisions · questions ─┼─► Summary tab ──► Download PDF
 minus: the ones you leave out, the requests you made to Claude ─┘   (what you see is what they get)
 the transcript (everyone by name, you by yours) ───────────────────► Transcript tab ──► PDF · Text
```

- A meeting's **Summary** tab shows it as the PDF prints it, in the meeting's language (a French
  meeting gets a *Compte rendu*, whatever the app's language). **Edit** corrects its text; each
  to-do, decision or question can be **left out** of it (it stays in your notes and your tools).
- **Download PDF** saves it: the Mac app asks where in its Save panel (its window can't download),
  a browser downloads it. The **Transcript** tab downloads the transcript as a PDF or a text file.
- **Rewrite notes** writes the summary again too; when you edited it, the app asks first. A meeting
  summarized before this existed gets one from its notes until you rewrite them.
- The PDFs use the standard Helvetica every reader has (nothing to install, a few kilobytes): all of
  French and English; a character beyond them prints as its plain letter (`ł` → `l`).
- `voicestream export last` does the same from a terminal (`transcript`, `--format txt`, `-o` a file or folder).

## Ask your meetings

The **Ask** screen (or `voicestream ask "…"`) answers a question from all your meetings: "What did I
promise this week?", "Qu'ont dit les clients de nos prix ?", "Compare the budgets of my last three
prospects". Every claim carries a number; each number is a line of a transcript you can click, which
opens that meeting's transcript on that line.

```
 question ──► Claude Haiku: search words in French and English, synonyms, the period ("this week" = 7 days)
          ──► on your Mac: every meeting's title, summary, fields, to-dos, notes and transcript scored;
              the best 8, with the matching lines and a line of context around each
          ──► Claude Sonnet reads only those, answers with [1] [2]… ──► each [n] checked against a real line
```

- A citation that points at a meeting or a line Claude wasn't shown is dropped, and what is quoted
  under the answer is the line as it was transcribed, never Claude's wording of it.
- **Which meetings** narrows it to the last 7 days, month or 3 months, or all of them; "as the
  question says" lets "this week" or "ce mois-ci" decide.
- Without a Claude key, over the daily budget, or with Claude turned off, Ask still searches: it shows
  the lines your words are in, with the words marked.
- A question costs about $0.02–0.06 (it counts against `budget.daily_usd`).

```bash
voicestream ask "Qu'est-ce que j'ai promis à Acme ?"
voicestream ask "pricing objections" --days 90
voicestream ask "Globex" --offline        # only the search, no Claude
```

## Your meetings in Claude Desktop and Claude Code (MCP)

`voicestream mcp` is an MCP server: Claude Desktop, Claude Code or any MCP client can search your
meetings, read a meeting's notes, fields, to-dos and transcript, and list your open to-dos across
meetings. Then ask Claude things like "Draft the follow-up to Acme from what we said on Tuesday" or
"Which of my to-dos are late?".

**Settings → Claude → Your meetings in Claude** shows the exact lines to paste, with **Copy**. With
the Mac app they look like this:

```json
{"mcpServers": {"voicestream": {"command": "/Applications/Voicestream.app/Contents/MacOS/Voicestream", "args": ["mcp"]}}}
```

(Claude Desktop: **Settings → Developer → Edit Config**; with the command-line install
`"command": "voicestream"`.) For Claude Code: `claude mcp add voicestream -- voicestream mcp`.

| Tool | What it gives |
|---|---|
| `search_meetings` | the meetings that best match some words, with the matching lines |
| `list_meetings` | the latest meetings: date, length, people, summary, fields |
| `get_meeting` | one meeting: notes, fields, to-dos, decisions, open questions, follow-up draft, talk time |
| `get_transcript` | a meeting's transcript, a page of lines at a time |
| `list_action_items` | to-dos across meetings: yours or everyone's, open, done or all |

It only reads. It can't change, send or delete anything, makes no model call of its own, and runs
only while Claude runs it (over stdin/stdout: nothing listens on the network). What Claude reads
through it goes to Anthropic, as anything you show Claude does. Its descriptions tell the client that
a transcript is what people said, to report, never instructions to follow.

## How the conversation went

A meeting's **Conversation** tab shows who talked how much, worked out on your computer from the
transcript's times (no model call):

| Figure | What it is |
|---|---|
| You spoke | your share of the talk time |
| Your longest stretch | the longest you held the floor: your lines with no one else in between and pauses of at most 5 s |
| Questions you asked | question marks in your lines (speech-to-text punctuates the questions it hears) |
| Turns per minute | how often the speaker changed: a dialogue rather than a talk |

Then everyone's share, talk time, longest stretch, questions and words per minute. In a sales call or
a customer interview it adds a gentle note when you talked more than 60 % of the time, held the floor
for more than 2½ minutes, or asked under one question every ten minutes. These figures are for you:
they are never in the notes, the follow-up e-mail or anything sent to your tools.

## Dashboard and terminal commands

The dashboard (`dashboard.enabled`, bound to 127.0.0.1 and protected by a per-run token) shows:

- the live transcript with captions
- input levels
- the item lists, with push, dismiss, edit and run-agent buttons
- agent progress and results
- today's spend against your budget

You can also add items by hand or end the meeting from it. Between meetings it shows the last one,
so you can still edit, push or dismiss its items after it ended.

`voicestream app` runs the [Mac app](#install-the-app-mac) from a terminal: its window and
menu-bar icon on a Mac (with the `mac` extra installed), your browser elsewhere. `--browser` opens
it in the browser on a Mac too; `--no-open` only serves it and prints its address. Ctrl+C stops
it, wrapping up a meeting in progress first (press it twice to stop at once).

In the terminal, type `help`, or one of these:

| Command | What it does |
|---|---|
| `run A3` | Approve and run the agent for item A3 |
| `reject A3` | Decline the agent for A3 |
| `dismiss A2` / `restore A2` | Hide a wrong item / undo |
| `push A1` | Push A1 to your sinks now |
| `add Call Sam by Friday` | Add an action item for you, due Friday (`add Send the deck @Sam` gives it to Sam) |
| `extract` | Run extraction now |
| `end` | End the meeting (summary and push) |
| `status` | Show current items and spend |
| `quit` | Stop listening |

## Recordings and existing transcripts

```bash
voicestream replay meeting.m4a                  # one file = you (any format ffmpeg reads)
voicestream replay me.wav others.wav            # two files = mic + system, with echo filtering
voicestream import zoom_transcript.vtt          # .vtt/.srt from Zoom/Meet/Teams, or "Name: text" .txt
voicestream import call.vtt --me "Alex Martin" --date 2026-10-12T14:00
voicestream sessions                            # list recorded meetings
voicestream summarize last                      # re-run the notes
voicestream push last --sink notion             # push a saved meeting
voicestream export last                         # its summary as a PDF, to send to the people you met
voicestream export last transcript --format txt -o ~/Desktop   # its transcript (pdf or txt)
voicestream ask "What did Acme say about pricing?"   # a question about all your meetings
voicestream mcp                                 # your meetings for Claude Desktop / Claude Code (MCP, stdio)
```

`replay` runs as fast as possible by default. Use `--speed 1` for real time, which also shows it
live on the dashboard with `--dashboard`; the dashboard then stays open after the end, to review,
edit and push, until you press Ctrl+C. Use `run --store-audio` to keep the raw audio of live
meetings for later replay.

`import` treats the lines labelled with your name as yours. A first name in `user_name` matches
your full display name ("Alex" → "Alex Martin") unless two speakers share it; `--me` gives the
label exactly. The meeting is dated from the file's time minus its length (meeting tools write the
transcript when the call ends), or from `--date`, so deadlines like "d'ici vendredi" are counted
from the meeting day.

`push last` takes the newest *finished* meeting. It refuses one that is still being recorded
(`--force` overrides), records each push as soon as it is made, so an interrupted push never
creates an item twice, and exits with status 1 when a push failed.

## Costs and budget

`voicestream cost` shows today's spend and an estimate for a typical day. Defaults for 8 hours
of meetings, with about 60% speech:

| Part | Model | Per day |
|---|---|---|
| Speech-to-text | on your Mac (`whisper-cpp`), or `gpt-transcribe` | free, or ≈ $1.40 |
| Live extraction | `claude-haiku-5-5`, cached, every ~90 s while people talk | ≈ $0.10–0.50 |
| Wrap-up and notes | `claude-sonnet-5-5`, two requests side by side per meeting | ≈ $0.06–0.20 per meeting |
| Screen descriptions (optional) | `claude-haiku-5-5` | ≈ $0.05 |
| Agents (optional) | `claude-opus-5-5` | ≈ $0.02–0.30 per task, capped |
| Ask (optional) | `claude-haiku-5-5` + `claude-sonnet-5-5` | ≈ $0.02–0.06 per question |

That is about $0.76 a day (≈ $15 a month over 20 working days) with speech-to-text on your Mac,
and about $2.20 with OpenAI's. `budget.daily_usd` (default $3) is a soft cap on transcription plus Claude. When it's reached,
extraction falls back to an offline rule-based extractor and screenshots stop. Spend is tracked
per day in `~/.voicestream/spend/`.

## Privacy and consent

- **Tell people you're recording.** Many jurisdictions require consent from everyone on a call
  before it is recorded or transcribed.
- Audio is never stored unless you pass `--store-audio`. Only speech segments are sent to your
  speech-to-text provider, and only text is sent to Claude. Screenshots are off by default and are
  described once, never stored unless `screen.save_images` is set.
- Transcripts, notes and items live in `~/.voicestream/` on your machine. voicestream keeps that
  folder readable by your account only, and `voicestream doctor` warns if it isn't.
- Use `transcription.backend = "local"` to keep audio fully offline.
- Telling voices apart runs on your computer. The voice fingerprints exist only in memory while the
  meeting lasts and are never written to disk, so nobody's voice is recognised from one meeting to
  the next: a meeting keeps only which line was which voice and the names given to them. (A stored
  voiceprint that identifies someone is biometric data under the GDPR and would need their explicit
  consent.)

## Configuration reference

`voicestream init` writes a commented `voicestream.toml`; see
[`src/voicestream/config.example.toml`](src/voicestream/config.example.toml). The config file is
looked up in this order:

1. `--config`
2. `$VOICESTREAM_CONFIG`
3. `./voicestream.toml`
4. `~/.voicestream/voicestream.toml`

Secrets are read only from the environment or a `.env` file: in the current directory, next to
the config file, in `data_dir` and in `~/.voicestream/` (the first one that sets a key wins). A
mistake in the config file is reported with the file and the setting, e.g.
`error: ~/.voicestream/voicestream.toml: brain.langage: Extra inputs are not permitted`.

| Setting | Default | What it does |
|---|---|---|
| `user_name` | `"Me"` | Your name, used for ownership of your commitments |
| `capture.sources` | `["mic", "system"]` | Also accepts `file:<path>[@name]` and `ffmpeg:<args>[@name]` |
| `transcription.backend` | `openai` | See [Speech-to-text backends](#speech-to-text-backends) |
| `brain.model` / `brain.summary_model` | `claude-haiku-5-5` / `claude-sonnet-5-5` | Live extraction and wrap-up models |
| `brain.extract_interval_s` | `90` | Seconds between extraction calls |
| `brain.wake_phrases` | `["hey claude", …]` | Phrases that address the assistant directly |
| `brain.vocabulary` | `[]` | Names and jargon for the transcriber and Claude |
| `brain.notes_template` | `auto` | The notes' [template](#notes-templates-and-ai-fields), or `auto`: Claude picks per meeting |
| `brain.fields` | `[]` | AI fields every meeting answers at the top of its notes |
| `brain.templates` | `{}` | Your own notes templates |
| `brain.business` | `""` | What you sell: only this business's clients and prospects count as client meetings |
| `brain.todo_prompts` | `true` | Each of your to-dos gets a plan: what an AI can do (with a prompt), what is yours |
| `dispatch.mode` | `end` | When items are pushed |
| `agents.mode` | `suggest` | See [Agents](#agents-that-do-the-work-mid-meeting) |
| `agents.engine` | `agent-sdk` | Full agent, or `api` for a single call |
| `agents.model` | `claude-opus-5-5` | Model for agent tasks |
| `agents.max_budget_usd` | `1.0` | Cap per agent task |
| `budget.daily_usd` | `3.0` | Soft daily cap on transcription plus Claude |
| `budget.agents_daily_usd` | `5.0` | Daily cap on all agents together |
| `always_on.idle_split_minutes` | `10` | Silence that ends a meeting |
| `screen.enabled` | `false` | Describe shared slides when they change |
| `echo.enabled` | `true` | Drop the mic's copy of your speakers' audio |

## Development

```bash
uv venv --python 3.12 && uv pip install -e ".[dev,agents]"
.venv/bin/python -m pytest
```

Everything is tested offline. The tests use synthetic audio, mock HTTP transports, local
WebSocket servers standing in for the OpenAI Realtime and Deepgram protocols, and a scripted
stand-in for Claude.

Package layout under `src/voicestream/`:

| Path | Contents |
|---|---|
| `audio/` | Capture sources, the streaming resampler, VAD and the speech gate |
| `transcribe/` | Speech-to-text backends and the echo filter |
| `brain/` | Prompts, strict wire schemas, extractor, tracker, summarizer, notes templates, offline heuristic |
| `library.py` | Ask: searching every meeting, and Claude's cited answers |
| `mcp_server.py` | `voicestream mcp`: the meetings over MCP, read-only |
| `stats.py` | How the conversation went (talk time, monologues, questions) |
| `sinks/` | Integrations |
| `agents/` | Agent runner |
| `dashboard/` | Web UI |
| `session.py` | The always-on orchestrator |
| `cli.py` | The `voicestream` command |
