# BrewZilla — tre styrningslägen och överordnad ABORT

**Beslut:** 2026-12-03 · **Revision:** v2 (ersätter tidigare tvålägesförslag)
**Status:** Accepterad målarkitektur / krav, **inte implementerat som trelägesfunktion**.
**Branch:** `dev` · Dokumentation enbart. Ingen kodändring eller release.
**Relaterat:** [BA → UI-inventering](ui-migration-inventory-v1_sv.md) · [frontend/backend-separation](architecture-frontend-separation_sv.md) · [Brewery Card UX](https://github.com/Jocke1970/HA-Brewery-Ecosystem-Card/blob/dev/docs/BREWZILLA_CONTROL_UX.md).

## Beslut: Monitor – Automatic – Manual

BrewZilla har **tre uttryckliga kontrollägen**, som ska kunna väljas och växlas **under pågående bryggning**, oberoende av vilken källa som äger recept och steg.

| Kontrolläge | Betydelse | Kommandopolicy |
| --- | --- | --- |
| **Monitor** | Läs endast temperatur, target, steg, pump, värme, källstatus etc. | Inga vanliga BA- eller UI-styrkommandon. Aktiv RAPT-profil kan fortsätta självständigt. |
| **Automatic** | BrewAssistant utför *implementerade och auktoriserade* processteg och styråtgärder inom aktuell source-authority. | BA:s övervakade, validerade actions via befintlig integration. Inte generell övertagning av RAPT-profilen. |
| **Manual** | Samma övervakning som Monitor; operatören begär själv valda ändringar av måltemperatur, värme, pump och utilization via UI **där källägarskap och säkerhet tillåter det**. | Inga bakgrundsdrivna BA-korrigeringar; varje operatörskommando är en egen avsiktlig, backend-/provider-validerad transaktion. |

**ABORT är inte ett fjärde läge.** Det är en global, överordnad spärr- och nödstoppbegäran, tillgänglig oavsett de tre lägena och över alla normala runtime-källor.

### Tre separata begrepp (får aldrig blandas ihop)

1. **BrewZilla control mode** = `Monitor | Automatic | Manual` — hur fysiska åtgärder får begäras.
2. **Brewday execution/owner** = `Manual Brewing | Brewfather Brewing | RCL Brewing` — vem som äger recept, steg, target och timer.
3. **Operation confirmation/safety** = Read-only/Supervised Apply, sessionfärskhet, guard, ABORT och readback — vad som faktiskt tillåts vid varje åtgärd.

`Manual` för BrewZilla är **inte samma sak** som processläget `Manual Brewing`. Exempelvis kan RAPT fortsätta äga en aktiv profil medan operatören manuellt får ändra endast de enhetsfunktioner som den ägaren överlåter.

### RCL-kontraktet består

```text
Brewery Ecosystem Card (operatörsintention, inga safety-beslut)
    → BrewAssistant (om installerad och aktiv: ägarskap, preflight, guard, audit)
    → RAPT Cloud Link (enda BA-vägen till BZ)
    → BrewZilla
```

- **RCL Brewing:** RAPT/BrewZilla äger aktiv profil, timer, steg, target och normal heater-reglering. Automatic får endast utföra den explicit tillåtna BA-assistansen (t.ex. heat-utilization och pump ON/OFF/utilization). BA får **inte** skriva RAPT target/heater/step bara för att operatören valt Automatic.
- **Manual:** manuella kontroller är *capability-/source-gated*. För en aktiv RAPT-profil kan target/heater/step vara låsta med en begriplig spärrorsak; aldrig skapa en parallell direkt-BZ-väg som går runt RCL eller RAPT:s äganderätt. Kommandon i BA-associerat Manual-läge ska vara backendguardade och skickas via RCL, inte direkt från kortet till BrewZilla.
- **Utan BA:** kortets Equipment/Monitoring fungerar. Eventuella manuella RCL-enhetskontroller är separata, opt-in, med ägarintegrationens egna rättigheter och säkerhet; **ingen BA-styrning eller BA-ABORT påstås finnas**. Automatic visas som otillgängligt. Otestade provider-kontroller ska inte exponeras.

### Övergångar

| Från → till / händelse | Backendbeteende |
| --- | --- |
| Start eller HA-/BA-omstart | **Monitor** som säkert grundläge; tidigare Automatic/Manual får inte återarmas tyst. |
| Monitor → Automatic | Aktivt operatörsval + backend-preflight av källa, session, steg, färskhet, readbacks, capabilites, säkerhet och ABORT, med kvittens. Ändrar inte RAPT-profil, steg eller target. Ingen gammal plan får återspelas. |
| Monitor → Manual | Aktivt val + kontroll av tillgänglig manuell styrkanal; visa enbart manuella funktioner som faktiskt är tillåtna. Inga automatiska BA-writes. |
| Automatic → Monitor | **Spärra BA:s framtida normala writes och ogiltigförklara väntande arbeten**. Ingen automatisk fysisk OFF/0, profil-STOP eller stegförflyttning. |
| Automatic → Manual | Samma omedelbara disarm som ovan **före** manuell kontroll öppnas. Rensa pending automatiska planer/leases; ge aldrig bakgrundskorrigering som skriver över manuella ändringar. |
| Manual → Automatic | Stäng manuell kontrollbehörighet, ogiltigförklara gamla intentions, utför färsk aktiv-session-preflight + ny kvittens innan Automatic får skriva. |
| Manual → Monitor | Stoppa nya manuella kontrollrequests, men **inte** RAPT-profil eller hårdvarans pågående tillstånd. |
| RCL source-loss / ändrad session eller step / misslyckad preflight | Fail-passive: effektivt **Monitor / control blocked**. **Inget STOP, heater/pump OFF, utilization 0 eller step-advance** på grund av bortfallet. Kräv verifiering innan styrning återkommer. |
| Alla lägen → ABORT | Omedelbar spärr mot positiva BA-kommandon; initiera befintlig explicit nödstoppssekvens. Resultat och fysisk status måste särredovisas. |
| ABORT → rearm | Separat operatörsåtgärd, kräver fysiskt kontrollerad utrustning och **Monitor**. Ingen automatisk START/Automatic/Manual-återaktivering. |

**Viktigt:** Övergången till Monitor eller Manual måste blockera *redan planerade fördröjda* automatiska writes, inte bara framtida styrtick. Race-test krävs.

### ABORT står över allt

- Ska synas som en egen tydlig operatörsaction även om Monitor, Automatic, Manual, paus, avbruten källa, ny kvittens, fel eller aktiv spärr.
- **Befintlig BA-action:** `button.brewassistant_abort_brewday` via `button.press`. Inte direkt hårdvarukod i frontend, inte krav på att först välja Automatic.
- `brewzilla_emergency_abort.py` etablerar lockout och försöker heater/pump OFF, båda utilization 0 och RAPT profile END; huvudströmmen bevaras för telemetri. Misslyckade delkommandon loggas, och fysisk OFF *kan inte certifieras* av HA/cloud-ACK.
- **ABORT måste vinna över mode switch, väntande manual-command, utförande som redan pågår, restart/reconnect och även in-flight auto-tick**.
- Om tjänsten eller transporten är otillgänglig: UI måste tydligt säga att fjärr-ABORT inte kunnat säkerställas och att fysisk åtgärd kan behövas. Låt aldrig en knapp antyda garanterat fysiskt nödstopp.
- Rearm kräver Monitor och fysisk kontroll. En rearm får aldrig starta bryggningen eller återge Automatic/Manual utan separat val.

### Förslag på backendkontrakt (inte implementerade nya entiteter/tjänster)

`requested_control_mode` vs `effective_control_mode`, `transition_pending`,
`owner`, `current_session_identity`, `allowed_manual_actions[]`,
`allowed_automatic_scope[]`, `blocked_reason`, `source_freshness`,
`last_command_status`, `readback_status`, `abort_latched`,
`abort_outcome`.

Aktionskoncept: `request_monitor`, `request_automatic`, `request_manual`,
`request_manual_action`, `abort`, `rearm_after_abort`.
**Namnen är konceptuella, inget av dessa nya HA-ID:n utlovas.**
BA måste äga lägestillstånd/behörigheter, omvalidera varje skrivning och vara oberoende av kortet.

### Verifierat i nuvarande `dev`

- `switch.brewassistant_brewzilla_observe_only` = existerande BA read-only-spärr.
  Påslag ON stoppar vanliga BA-writes och återkallar pending planer/leases utan profil-STOP.
- Den befintliga `async_rearm()` i `brewzilla_observe_only.py` avvisar aktivering utan
  `brewday_start_preflight._store(hass).get("starting") is True`: **mid-brew återaktivering kräver en ny, backendguardad attach/resume-övergång**.
- `button.brewassistant_abort_brewday`, `button.brewassistant_rearm_brewday_control`, beständig ABORT-latch och final guard finns.
- `brewzilla_emergency_abort.py` gör fysisk OFF till *obekräftat* även efter lyckade HA-anrop.
- Äldre YAML-kort `brewzilla.yaml` och `brewzilla_observe_only.yaml` innehåller direkta heater/pump-toggles. **De får inte kopieras som Manual-läge utan en granskad provider-/backend-säkerhetspolicy.**
- Ett enhetligt trelägeskontrakt finns **inte** ännu; `select.brewassistant_apply_mode` och `Manual Brewing` ersätter inte det.

## Implementationsordning / betagates

1. **Backend P0:** modellera `control_mode` separat från runtime-källa. Lägg till atomisk disarm, sessionbundet aktiveringsförfarande för Automatic och explicit manuell kommandoyta med permissions, utan gamla kommandon som kan återspelas.
2. **Enhetstest:** varje parvis lägesbyte, snabb toggling, pending actions, restart, source loss, RCL profil in progress och felaktig session/readback.
3. **ABORT P0:** ABORT från alla tre lägen, samtidiga manuell/automatisk writes, felande RCL, beständig latch, rearm till Monitor.
4. **Frontend:** först efter backendkontraktet — trelägesväljare med begärd/effektiv status, spärrorsaker, capability-driven Manual-kontroller och alltid tydlig ABORT.
5. **HA-smoke och övervakat vattenprov på exakt SHA**, först därefter beta-release och senare utfasning av gammalt UI.

**Inga existerande säkerhetsspärrar får mildras enbart för att göra lägesvalet enklare.**
