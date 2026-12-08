# Mission Control-plugin

Sender hændelser fra dine Claude Code-sessioner til Mission Control i Toolbox, så du kan se alle sessioner på tværs af privat- og arbejdskontoen: hvilke der kører, hvilke agenter der arbejder, og hvad der venter på dig.

## Hvad sendes

Hver hændelse sendes til ingest-funktionen med kontoens token:

- SessionStart, UserPromptSubmit, Notification, PermissionRequest
- SubagentStart, SubagentStop
- Stop, StopFailure, SessionEnd
- PostToolUse og PostToolUseFailure, men kun mens sessionen venter på en godkendelse

Altid med: session-id, tidspunkt, konto, repo og branch (fra git), model, agent og værktøjsnavn.

Kun for kontoen `privat` sendes også korte tekster: din prompt, hvad der skal godkendes, og agentens sidste svar. De afkortes til 300–500 tegn.

Kontoen `arbejde` sender kun metadata, aldrig prompts, kommandoer eller svar.

Disse sendes aldrig: stier (`cwd`, `transcript_path`), `tool_input` og `tool_response`.

Pluginet sætter også sessionens titel ud fra Mission Control, hvis sessionen ikke selv har en.

Hooket kræver kun `python3` (3.9+, standardbiblioteket). Det skriver aldrig noget ud og afslutter altid med 0, så en fejl hos Mission Control aldrig forstyrrer en session.

## Installation

Repoet er privat, så git på maskinen skal kunne hente det. Det kan ske over SSH, eller med `gh auth login` efterfulgt af `gh auth setup-git`.

Kør i en terminal:

```bash
claude plugin marketplace add martinmaaloe/mission-control
```

```bash
claude plugin install mission-control@mission-control
```

Du bliver spurgt om tre værdier:

| Felt | Værdi |
| --- | --- |
| endpoint | `https://<projekt>.supabase.co/functions/v1/mission-control-ingest` |
| token | kontoens token fra din password manager (gemmes i nøgleringen) |
| konto | `privat` eller `arbejde` |

Inde i Claude Code hedder det samme `/plugin marketplace add martinmaaloe/mission-control` og `/plugin install mission-control@mission-control`.

## Cloud-sessioner

Pluginet kan også læse konfigurationen fra miljøvariablerne `MC_ENDPOINT`, `MC_TOKEN` og `MC_KONTO`. Det er beregnet til cloud-miljøer, hvor de ikke kan indtastes interaktivt.

### Kendt begrænsning

I cloud-containere starter `claude -p` sin egen netværksproxy og lukker den, før SessionEnd-hooket kører. Derfor når SessionEnd ikke frem fra den slags kørsler. Stop når frem, så sessionen står som "tur færdig". På en Mac er der ingen sådan proxy, og alle hændelser kommer frem.

## Sådan sendes der

De fleste hooks svarer med det samme og overlader afsendelsen til en løsreven proces. Stop, StopFailure og SessionEnd sender selv (højst 2 s), fordi Claude Code kan lukke lige efter dem. Mangler sessionen en titel, venter SessionStart/UserPromptSubmit højst 3 s på Mission Controls forslag.

## Test

```bash
python3 tests/test_mc_hook.py
```

```bash
claude plugin validate .
```
