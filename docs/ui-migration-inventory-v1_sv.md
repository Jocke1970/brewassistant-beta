# BrewAssistant → Brewery Ecosystem Card: UI-kartläggning v1

**Datum:** 2026-12-03 · **Status:** första statiska inventering, ej funktionsverifierad.
**Källa:** `brewassistant-beta` branch `dev`, träd-SHA `b968b733fe139d192fd5d9542580732720c362b2`.
**Påverkan:** enbart dokumentation; ingen UI- eller hårdvarulogik ändrad.
**Målarkitektur:** [se arkitekturbeslutet](architecture-frontend-separation_sv.md).
**Mottagare:** [HA-Brewery-Ecosystem-Card](https://github.com/Jocke1970/HA-Brewery-Ecosystem-Card).

## Sammanfattning

- **39 kanoniska kort** i `dashboard/cards/`, med **39 svenska speglingar** (`*_sv.yaml`), totalt **78 YAML-filer**.
- Separat `dashboard/js/brewassistant-temperature-gauge.js` (`0.1.1-draft`) samt `dashboard/brewassistant_sanity*.yaml` och exempel.
- **34 namngivna HA-tjänster** deklareras i `custom_components/brewassistant/services.yaml` på detta `dev`-snapshot. Dessutom hittades **två kylningstjänster som registreras i `__init__.py` men saknar metadata i `services.yaml`**.
- `custom_components/brewassistant/button.py` definierar BA-ägda operatörsknappar som `confirm_supervised_apply`, `cancel_supervised_apply`, `gf30_prepare_target`, `abort_brewday`, `rearm_brewday_control`, Mash-In/Sparge och learning.
- Blandade frontendmönster: read-only observation, HA-entitetsredigering, `button.press` till BA-knappar, direkta `brewassistant.*`-tjänster och äldre `switch.brewzilla_*`-toggles.
- **Detta är källkodsinventering, inte bevis på att varje action fungerar på fysisk hårdvara.** Referenser kan vara dynamiska i `custom:button-card` JavaScript och entity-ID kan vara omdöpta i användarens HA.

## Klassificering

- **R** = presentation/read-only (kan ha more-info).
- **C** = konfiguration/HA helper eller val av källa/mode; ändrar state, men inte nödvändigtvis hårdvara.
- **A** = operatörsåtgärd mot BrewAssistant-knapp eller `brewassistant.*`-tjänst.
- **D** = direkt eller potentiellt direkt utrustningsstyrning via HA device entity. **Säkerhetsgränsen måste granskas före migration.**
- Kombinationskort anges med flera bokstäver. Bedömningen är statisk, inte ett säkerhetsgodkännande.

## Komplett katalog, en rad per kanoniskt kort

Alla filer har motsvarande `*_sv.yaml`-spegel. Sökväg: `dashboard/cards/<namn>.yaml`.

| Kort | Typ | Primära HA-referenser / UI-handlingar | Mål i nytt UI |
| --- | --- | --- | --- |
| `brewassistant_brewday` | R | `sensor.brewassistant_brewday_runtime_{source,state,stage,step,summary}`, progress, next step | Brewery: processhuvud |
| `brewassistant_brewday_bf_reload` | A | `brewassistant.force_brewfather_refresh` | Brewery: källa/refresh |
| `brewassistant_brewday_event_log` | R+A | event count, latest event/step; `brewassistant.brewday_audit_{start,snapshot,stop,clear}` | Brewery: logg/diagnostik |
| `brewassistant_brewday_runtime_flow` | R+A | runtime/timing; Mash-In-knappar via `button.press` | Brewery: fasflöde + stegkvittens |
| `brewassistant_brewsteps` | R | runtime steg/progress/target; BrewTracker-visning | Brewery: stegkarta |
| `brewassistant_hub` | R+C+A+D? | modulsynlighet, cooling, kegerator, `brewassistant.manual_brewday_prepare`, enhetsrelaterade switches | Gemensamt skal; granska alla toggles |
| `brewassistant_manual_brewday` | R+C+A+D? | `brewassistant.manual_brewday_*`, apply target, supervised buttons, manuella heat/pump/target helpers | Brewery: manuell operatörskonsol |
| `brewassistant_source_health` | R+C? | version, externa källor, power, climate, runtime/source status | Diagnostik och datakvalitet |
| `brewassistant_visibility_badges` | C | `switch.brewassistant_show_brewzilla_{learning,safety_rcl}` | Kortets egna vyinställningar |
| `brewday_control_status` | R+A+C | `brewday_start_verified`, `brewday_reconnect_ack`, `boil_cooling_choice`, ABORT/rearm-knappar, observe-only | Brewery: kontrollstatus + säkerhetskritiska dialoger |
| `brewday_details` | R | runtime, event count, control state, stage hints | Brewery: expanderbar processdiagnostik |
| `brewday_operator_actions` | A | manual prepare, `confirm_supervised_apply`, `cancel_supervised_apply`, abort/rearm via `button.press` | Brewery: operatörsmodaler |
| `brewday_physical_timing` | R | physical elapsed/remaining/progress/ramp rate | Brewery: fysisk tidsvy |
| `brewfather_feed` | R | `sensor.brewassistant_brewfather_batch_phase`, BrewTracker, fermenter climate | Brewery: recept-/batchkontext |
| `brewfather_recipe` | R | `sensor.brewfather_brew_tracker_raw`, status/steg, runtime | Brewery: receptdetaljer |
| `brewtracker_runtime` | R+A | BrewTracker phase/state/snapshot-age; `force_brewfather_refresh` | Brewery: extern processkälla |
| `brewzilla` | R+A+D | direkta `switch.brewzilla_{heater,pump}`-toggles; `apply_brewzilla_target`, `abort_brewzilla`, temperaturer | Equipment: BZ-detalj; isolera D |
| `brewzilla_batch_context` | C | grain amount/temp, water volumes, learning context | Brewery: batchparametrar |
| `brewzilla_ble_indicator` | R | external temp available, BLE temp, mash/wort och källa | Equipment: sensordetalj |
| `brewzilla_ble_status` | R | BLE/source/connection/mash/wort | Equipment: anslutning |
| `brewzilla_dual_temperature_gauge` | R | mash/wort/temp delta och target/säkerhet | Equipment: mätar-komponent |
| `brewzilla_learning` | R+C+A | learning recommendation/confidence, source/context, apply/deny via `button.press` | Brewery: rådgivning |
| `brewzilla_local_control` | R+D? | exponerar BrewZilla heater/pump, target och utilization som entiteter | Equipment: explicit separat direct-control-policy |
| `brewzilla_mash_in_confirm` | A | legacy Mash-In-knappar via `button.press` | Brewery: legacy-kompatibilitet, ej duplicera |
| `brewzilla_mash_in_controls` | R+A | started/complete/override/start circulation-knappar | Brewery: Mash-In-flöde |
| `brewzilla_observe_only` | R+C+A+D | observe-only, `abort_brewzilla`, **heater/pump direct toggles** | Säkerhetssektion; inte vanlig Equipment-kontroll |
| `brewzilla_safety_rcl` | R+C | safety state/reason/mode, safe-mode toggle | Brewery: kontrollägarskap & lås |
| `brewzilla_temperature_gauge_js` | R | JS-mätarkortets mash/wort/stage | Equipment: återanvändbar mätare |
| `carbonation` | R+C+A | pressure/volumes/method; `carbonation_{start,update,pause,reset}` | Brewery: servering/karbonering |
| `counterflow_chiller` | R+C+A | cooling sensor/status/ETA, method/target; `cooling_{confirm_override,clear_override}` | Brewery: kylsteg; Equipment: CFC |
| `fermentation` | R+C+D? | climate, heat mat, supervisor, SG/temp, smart recommendations | Brewery: jäsning; Equipment: fermenter |
| `fermentation_cockpit_v2` | R+C | provider, Pill temp/SG, BF stream, GF30 telemetry and target/readback | Brewery: jäsningscockpit |
| `fermentation_provider` | R+C | provider select/status/current temp/SG/recommended | Brewery: källval |
| `gf30_supervised_target` | R+C+A | apply mode, GF30 online/target/delta; `gf30_prepare_target`, confirm/cancel buttons | Brewery: GF30 Supervised Apply |
| `hlt_power_dashboard` | R | estimated/measured HLT, energy recipient, scenario, headroom | Equipment/diagnostik: HLT |
| `kegerator` | R+C+D? | kegerator climate, fan mode/power, fan auto/guard | Equipment: kegerator; Brewery: serving |
| `kegerator_temperature_presets` | C | `select.brewassistant_kegerator_temperature_preset` via `select.select_option` | Equipment: temperaturförval |
| `rapt_profile_runtime` | R | RCL-driven stage/step/target, snapshot age, control reason | Brewery: RAPT-källa, INTE ny profilägare |
| `rapt_sparge_controls` | R+A | `button.brewassistant_confirm_sparge_lift` via `button.press` | Brewery: Sparge-kvittens |

**Anmärkningar:** `D?` och `C?` betyder att koden visar interaktiva HA-entiteter, men vi måste kontrollera exakt rendermodell, befintliga frontend-gates och vad ägarintegrationen tillåter innan vi klassificerar faktisk fysisk effekt. Ingen `D`-yta får oreflekterat kopieras till det nya kortet.

## Verifierade riskytor i källkoden

1. **BrewZilla direct toggles:** `brewzilla.yaml` har `tap_action: toggle` på `switch.brewzilla_heater` och `switch.brewzilla_pump` (med confirmation-text). `brewzilla_observe_only.yaml` har uttryckligen `HEATER · DIRECT` och `PUMP · DIRECT` som toggles. De är inte samma sak som en BA-validerad Supervised Apply-begäran.
2. **Operatörs-CI är inte frontend-enforcement:** `brewassistant_manual_brewday.yaml` och `brewday_control_status.yaml` använder dynamisk `tap_action` och confirmation. Backend måste alltid ompröva källa, session, rättigheter och färskhet vid serviceanropet; nytt UI får inte betrakta ett dolt/disabled button-state som enda spärr.
3. **GF30:** `gf30_supervised_target.yaml` använder BA-knapparna prepare → confirm/cancel, tillsammans med `sensor.brewassistant_gf30_target_apply_state`; detta ska bevaras som ett sammanhängande backendstyrt flöde, med readback/timeout.
4. **RCL-kontaktförlust:** BA får inte tolka `unavailable` som STOP eller automatiskt sända heater OFF/pump OFF/utilization 0/step advance. Gäller även vid frontendreload och adapterfel.
5. **Statusärlighet:** `brewtracker_runtime`, `rapt_profile_runtime`, `fermentation_cockpit_v2` och `brewassistant_source_health` beror på källa/färskhet. Ingen genererad nedräkning eller senast kända temperatur får presenteras som live om källan inte är aktuell.
6. **Enhetshårdvara:** GC2-pumpdrift är inte verifierbar med dagens upplägg; koppling GF30 ↔ GC2 får visas som konfigurerad relation, inte bekräftat cirkulerande glykol.

## Bekräftade backendytor (utdrag)

**Brewday runtime:** `sensor.brewassistant_brewday_runtime_source`, `_state`, `_stage`, `_step`, `_summary`, `_next_step`; `sensor.brewassistant_brewday_operator_control_state`.

**Säkerhet/åtgärder:** `sensor.brewassistant_brewzilla_control_reason`, `sensor.brewassistant_brewzilla_orchestration_mode`, `sensor.brewassistant_brewzilla_pending_action`; `button.brewassistant_confirm_supervised_apply`, `button.brewassistant_cancel_supervised_apply`, `button.brewassistant_abort_brewday`, `button.brewassistant_rearm_brewday_control`.

**Källor:** `sensor.brewassistant_brewday_snapshot_age_minutes`, `sensor.brewassistant_brewfather_batch_phase`, `sensor.brewassistant_fermentation_provider_status`, Pill/Brewfather/GF30 runtime-sensorer.

**Kylning/jäsning:** `sensor.brewassistant_cooling_state`, `sensor.brewassistant_cooling_process_temperature`, `sensor.brewassistant_gf30_target_apply_state`, `sensor.brewassistant_fermentation_current_temperature`, `sensor.brewassistant_fermentation_current_sg`.

**Relevanta HA-service-id:n verifierade i `services.yaml`:**
`brewassistant.manual_brewday_prepare`, `manual_brewday_start`, `manual_brewday_pause`,
`manual_brewday_next`, `manual_brewday_start_mash`, `manual_brewday_start_boil`,
`manual_brewday_start_whirlpool`, `manual_brewday_start_cooling`,
`manual_brewday_finish`, `manual_brewday_reset`,
`apply_brewzilla_target`, `abort_brewzilla`, `brewday_start_verified`,
`brewday_reconnect_ack`, `boil_cooling_choice`, `force_brewfather_refresh`,
`brewday_audit_start`, `brewday_audit_stop`,
`brewday_audit_snapshot`, `brewday_audit_clear`,
`cooling_confirm_override` och `cooling_clear_override` används från UI
(plus övriga tjänster). **De två kylningstjänsterna är dynamiskt registrerade i `custom_components/brewassistant/__init__.py`, men saknas i `services.yaml`** och bör få korrekt servicebeskrivning som separat backendstädning. **Tjänstdeklaration eller registreringskod bevisar inte tillgänglighet i körande HA.**

## Första adapterkontraktet (förslag, ej implementerade entiteter)

| Del | Leverantör | Kortets uppgift |
| --- | --- | --- |
| Utrustningsregister | Enheternas respektive HA-integrationer + manuell konfiguration | Visa identitet, capabilities och faktisk tillgänglighet |
| Topologi | Kortets användarkonfiguration | Visa konfigurerad fysisk koppling; separat status för mätt/infererad drift |
| Aktiv session | BrewAssistant *om installerad* | Visa processkälla, session och faktisk ägare |
| Aktuellt steg | BrewAssistant *om installerad* | Visa runtime stage/step och observationstid utan egen processlogik |
| Nästa tillåtna åtgärd | BrewAssistant *om installerad* | Presentera backendens beslut och spärrorsak |
| Kvittens och utförande | BrewAssistant-knappar/tjänster | Skicka begäran; BA måste omvalidera varje anrop |
| Resultat och readback | BrewAssistant och ägarintegration | Visa pending/applied/rejected/timeout och explicit fysisk osäkerhet |
| Källa och diagnostik | BA eller direktintegration | Hantera stale/unknown/unavailable säkert |

## Återstående verifieringspunkter

- [ ] Kartlägg **samtliga refererade entiteter**, deras `state` och attributes till faktiskt Python-producerande klass/sensor (inte enbart strängmatchning i YAML).
- [ ] Granska dynamiska `custom:button-card`-JS-delar för `tap_action`/visibility så inga dolda skrivningar eller obevakade tjänster missas.
- [ ] Testa exakt vilka Home Assistant-entiteter som är omdöpta/överstyrda i en faktisk installation.
- [ ] Märk upp vilka operationer som är read-only, BA-gated, ägarintegration-gated eller direkta operatörsverktyg utan BA.
- [ ] Specificera ett versionerat frontendkontrakt för process, action eligibility och result/readback, helst via redan existerande HA-entiteter där möjligt.
- [ ] Testa `BA absent`, `RCL lost`, `GF30 offline`, `read-only`, `pending confirm`, `abort/rearm` samt omstarter och felaktiga/stale session-identiteter.
- [ ] Fältverifiera mot gamla YAML-UI och kodens exakta beta-merge-SHA innan något rensas.

### Beslut för BrewZilla (2026-12-03)

[Se det reviderade trelägeskontraktet Monitor / Automatic / Manual med global ABORT](brewzilla-mode-switch-abort-contract_sv.md). **Viktig verifierad funktionslucka:** nuvarande read-only-rearm kräver verifierad START; mid-brew Automatic-aktivering och separat Manual-behörighet behöver nya backendguardade transaktioner.

## Första prioriteringen

**P0:** separera `Monitor` / `Automatic` / `Manual` från processkällans ägarskap och håll äldre direkta BrewZilla-kontroller utanför BA-styrning tills de fått ett granskat kontrollkontrakt.

**P1:** ta fram en exakt BA→UI-kontraktskarta för `brewday_control_status`, `brewday_operator_actions`, `brewassistant_manual_brewday` och `gf30_supervised_target`.

**P2:** börja med ett helt fristående, read-only Equipment View. Därefter Brewery View/topologi och valfri BA-processoverlay.

**Ingen migration, kodändring eller release följer automatiskt av denna inventering.**
