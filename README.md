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

På en computer følger pluginets indstillinger maskinen og ikke Claude-kontoen. Hooket tjekker derfor ved hver hændelse, hvilken konto Claude Code er logget ind med, og sender kun som `privat`, mens det er den private konto (feltet `privat_email`). Er en anden konto logget ind, eller kan kontoen ikke aflæses, sendes intet. Er feltet `token_arbejde` udfyldt, sendes der i stedet kun metadata med arbejds-tokenet.

Disse sendes aldrig: stier (`cwd`, `transcript_path`), `tool_input` og `tool_response`.

Pluginet sætter også sessionens titel ud fra Mission Control, hvis sessionen ikke selv har en.

Hooket kræver kun `python3` (3.9+, standardbiblioteket). Det skriver aldrig noget ud (ud over titlen og en påmindelse, hvis `privat_email` mangler) og afslutter altid med 0, så en fejl hos Mission Control aldrig forstyrrer en session.

## Installation

Repoet er privat, så git på maskinen skal kunne hente det. Det kan ske over SSH, eller med `gh auth login` efterfulgt af `gh auth setup-git`.

Kør i en terminal:

```bash
claude plugin marketplace add martinmaaloe/mission-control
```

```bash
claude plugin install mission-control@mission-control
```

Du bliver spurgt om disse værdier:

| Felt | Værdi |
| --- | --- |
| endpoint | `https://<projekt>.supabase.co/functions/v1/mission-control-ingest` |
| token | kontoens token fra din password manager (gemmes i nøgleringen) |
| konto | `privat` eller `arbejde` |
| privat_email | e-mailen på din private Claude-konto (kræves, når konto er `privat`) |
| token_arbejde | valgfrit: arbejds-tokenet, hvis arbejdskontoen bruges på samme computer |

Værdierne kan ændres senere under `/plugin` → Installed → mission-control → Configure options.

### To konti på samme computer

Med konto `privat` og `privat_email` udfyldt sendes der kun, mens den private konto er logget ind. Kontoen aflæses to steder: det, appen der startede Claude Code oplyser, og Claude Codes eget login i `~/.claude.json`. Begge skal pege på den private konto. Er de uenige, sendes intet.

Har de to konti samme e-mail, så skriv den private kontos organisations-id (`organizationUuid` i `~/.claude.json`) i feltet i stedet for e-mailen.

En computer, der kun bruges til arbejde, sættes op med konto `arbejde` og arbejds-tokenet i feltet `token`.

Inde i Claude Code hedder det samme `/plugin marketplace add martinmaaloe/mission-control` og `/plugin install mission-control@mission-control`.

## Cloud-sessioner

Plugins, der er installeret på en Mac, følger ikke med i cloud-sessioner. Der bliver hooket i stedet lagt ind af cloud-miljøets opsætningsscript. Hvert miljø skal have to ting:

1. **Tokenet som netværkshemmelighed** for værten `<projekt>.functions.supabase.co` (type: Bearer). Sessionens proxy sætter det på hver forespørgsel, så tokenet aldrig ligger i containeren.
2. **Et opsætningsscript**, der henter `scripts/mc-hook` og `scripts/install-cloud` og kører:

   ```bash
   python3 /opt/mission-control/install-cloud --konto privat --endpoint https://<projekt>.functions.supabase.co/mission-control-ingest
   ```

`install-cloud` skriver hooks'ene ind i containerens `~/.claude/settings.json` og bevarer alt andet i filen. Det kan køres igen uden at lave dubletter, og det afslutter altid med 0, så det aldrig kan forhindre en session i at starte.

Brug adressen på `functions.supabase.co` og ikke `supabase.co/functions/v1`. Så gælder netværkshemmeligheden kun Mission Control og ikke andre kald til Supabase-projektet.

En cloud-session med flere repoer starter i mappen over dem. Hooket bruger så det repo, der blev klonet først, altså sessionens første repo.

Miljøet gemmer resultatet af opsætningsscriptet og genbruger det i op til cirka en uge. En ny version af hooket når derfor først ud, når scriptet ændres (fx en kommentarlinje med versionsnummeret), eller når det gemte resultat udløber.

### Kendte begrænsninger

- SessionEnd når ikke altid frem fra en cloud-container, fordi netværket kan være lukket, før hooket kører. Sessionen står så som "tur færdig".
- Mission Control kan ikke læse den titel, sessionen har i Claude-appen. Titlen dannes ud fra den første prompt.

## Sådan sendes der

De fleste hooks svarer med det samme og overlader afsendelsen til en løsreven proces. Stop, StopFailure og SessionEnd sender selv (højst 2 s), fordi Claude Code kan lukke lige efter dem. Mangler sessionen en titel, venter SessionStart/UserPromptSubmit højst 3 s på Mission Controls forslag.

## Test

```bash
python3 tests/test_mc_hook.py
```

```bash
python3 tests/test_install_cloud.py
```

```bash
claude plugin validate .
```
