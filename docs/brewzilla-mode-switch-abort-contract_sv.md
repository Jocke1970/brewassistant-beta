# BrewZilla — driftval, växling under bryggning och överordnad ABORT

**Beslut:** 2026-12-03 · **Status:** Accepterade UX-/arkitekturkrav, **inte färdigimplementerad lägesväxling**.
**Branch:** `dev` · **Påverkan:** enbart dokumentation; inga styrkommandon, serviceändringar eller beta-releases.
**Relaterat:** [BA → Brewery Ecosystem UI-inventering](ui-migration-inventory-v1_sv.md) · [frontend/backend-arkitektur](architecture-frontend-separation_sv.md).

## Operatörskontrakt — LÅST målbild

1. BrewZilla ska **aktivt kunna väljas mellan ÖVERVAKA och BA-STYRNING/ASSIST**.
2. **Läget får ändras under en pågående bryggning**, inte bara vid bryggstart.
3. **ABORT är globalt överordnad båda lägena och alla normala process-/källägare.** ABORT ska vara tydligt åtkomlig i alla relevanta operatörsvyer, även vid read-only, paus, väntande kvittens, fel, resync och aktiv ABORT-spärr.
4. **Normala BA-styrkommandon går endast via ägarintegrationen.** Vid RCL Brewing:
   `Brewery Card (operatörsintention) → BrewAssistant (säkerhet/orkestrering) → RAPT Cloud Link → BrewZilla`.
   RAPT/RCL äger fortsatt aktiv profil/steg/timer/target och normal heater-reglering.
5. Ingen automatisk ny kontrollbehörighet efter omstart, source loss, reconnect eller ABORT.
6. Lägesbyte får **inte** automatiskt stoppa profil, skicka heater/pump OFF/0 eller avancera steg. Endast en separat, uttrycklig ABORT-begäran får initiera nödstoppssekvensen.

**Definition:** `BA-STYRNING/ASSIST` betyder **endast den styrscope som BA:s verifierade runtime-källa tillåter**. För RCL Brewing betyder det assistans för heat-utilization och pump ON/OFF/utilization. Det innebär INTE att BA tar ägarskap över RAPT-profil, target, timer, heater-switch eller stegprogression. Vid Manual Brewing kan scope vara annorlunda, men kräver eget källkontrakt. Att byta mellan ÖVERVAKA och BA-STYRNING får aldrig i sig byta processkälla eller runtime-ägare.

## Förväntad operatörsupplevelse

```text
BREWZILLA (samma kort i Equipment View och Brewery View)
  Källägare: RAPT/RCL                  Datakvalitet: Färsk / Okänd / Förlorad
  Val av BA-roll: [ ÖVERVAKA ] [ BA-STYRNING ]
  Förklaring: RAPT-profilen fortsätter oavsett BA-läge.
  Vid önskad BA-STYRNING: visa backend-preflight / spärrorsak och begär kvittens.
  -------------------------------------------------------------------------
  ABORT / EMERGENCY STOP — alltid tydligt åtkomlig, aldrig gömd i expander
  -------------------------------------------------------------------------
  Status efter ABORT: begärd / HA-readback / fysisk status EJ verifierad
```

Kortet är **klient, inte safety engine**. Ingen JavaScript-flagga eller dold knapp får vara enda villkoret för fysisk styrning.

## Tillstånd och övergångar

| Från | Operatörsval/händelse | Resultat/krav |
| --- | --- | --- |
| Start, HA-omstart, saknad verifiering | Standard | **ÖVERVAKA**. Fail closed: BA skickar inga normala utgångskommandon. |
| ÖVERVAKA | Välj **BA-STYRNING** mitt i bryggningen | **Begär preflight/operatörskvittens**; BA kontrollerar identitet, aktiv källa/session/steg, datafärskhet, readbacks, fysisk säkerhet, rättigheter och ABORT. Inga writes förrän backend beviljat denna specifika aktivering. |
| ÖVERVAKA | BA-STYRNING nekas | Förbli **ÖVERVAKA**; visa konkret spärrorsak. Inga writes. |
| BA-STYRNING | Välj **ÖVERVAKA** när som helst | BA stoppar **egna framtida normala writes omedelbart**, avvisar/ogiltigförklarar väntande planer och aktiva kontroll-leases. **Ingen implicit fysisk STOP/OFF/0**. RAPT äger sin profil och kan fortsätta köra den. |
| BA-STYRNING | Källa försvinner, session ändras, RCL saknas, HA startar om | Fail-passive → **ÖVERVAKA / STYRNING SPÄRRAD** utan blind återaktivering eller STOP/OFF/0. Behåll recept/sessiondiagnostik när det går. |
| Alla normala lägen | **ABORT** begärs | Omedelbar högsta prioritet: backend spärrar framtida positiva writes, ogiltigförklarar gamla planer, försöker profil-STOP och output OFF/0 genom befintlig nödsekvens, loggar resultat. **Inget antaget fysiskt resultat**. |
| ABORT aktiv | Nya normalåtgärder/lägesbyte till styrning | **Blockerat** även vid fördröjda och samtidiga styrtick. |
| ABORT aktiv | Operatören väljer REARM efter fysisk kontroll | Särskild avsiktlig åtgärd, kräver **ÖVERVAKA**. REARM får aldrig själv starta bryggning eller återge BA normal kontrollbehörighet. |

### Viktig skillnad: lägesbyte vs ABORT

**ÖVERVAKA är inte ett nödstopp**: BA läser och beräknar, men skickar inga vanliga styrkommandon. Pågående RAPT-profil fortsätter under sitt eget ägarskap, och senast satta hårdvaruläge kan kvarstå till dess ägarregleringen ändrar det. UI ska tala om detta.

**ABORT är ett aktivt nödstopp**: BA begär OFF/0 och profil-STOP trots read-only och vanlig source-authority. Det är en helt separat begäran; ingen source loss eller vanlig toggle får utlösa den.

## ABORT-UX och felhantering

- ABORT ska ligga utanför visningsfilter, expander, kontextmenyer och lägesväljaren. Den ska nås från båda vyerna där BrewZilla visas och från aktiva BA-processpanelen.
- En **enkel tydlig operatörshandling**, utan krav på att först byta till styrning, invänta preflight eller öppna flera dialoger. Skydda mot oavsiktligt tryck genom genomtänkt UI-placering, men blockera inte nödstopp bakom en styraktiveringskvittens.
- Press ska initiera BA:s **befintliga** `button.brewassistant_abort_brewday` (via `button.press`); duplicera inte nödstoppslogik i kortet.
- Visa separat `ABORT begärd`, `kommandon skickade eller misslyckades`, `HA-readback observerad` och `fysisk utrustning måste kontrolleras`. **HA/cloud service-ACK är inte certifierad fysisk OFF.**
- Om HA/BA/RCL är otillgängliga är **fjärr-ABORT inte garanterad**. Låt det inte se ut som att ett avbrutet serviceanrop stoppat bryggningen: visa tydlig otillgänglighet och uppmana till manuell fysisk åtgärd. Ingen inbyggd HTML-knapp kan ersätta en hårdvarunödstopp.
- När kortet används **utan BrewAssistant** kan det inte lova BA-ABORT. Visa tydligt om en säker, verifierad device-native STOP-kapacitet finns; använd aldrig en otestad direktväg för att kringgå BA. Inga falska framgångsstatusar.
- Vid ABORT ska ändrat läge, stale telemetri, felaktig session eller en redan aktiv ABORT-latch inte dölja operatörskontrollen. Visuell ABORT-status är prioriterad framför annan aktivitet.

## Verifierat i nuvarande `dev` (källkodsgranskning 2026-12-03)

- `custom_components/brewassistant/brewzilla/brewzilla_observe_only.py` tillhandahåller
  `switch.brewassistant_brewzilla_observe_only` som **ON = BA read-only / OFF = BA control**.
  ON ogiltigförklarar väntande actions/control lease utan att stänga RAPT.
- **Gap:** `async_rearm()` avvisar idag försök att lämna read-only om
  `brewday_start_preflight._store(hass).get("starting")` inte är `True`.
  Den befintliga START-preflighten är inte en generell, separat `TA ÖVER ASSISTANSGRÄNSEN UNDER AKTIV SESSION`-transaktion. En fri operatörsvald återaktivering mitt i bryggningen behöver en **ny backendguardad attach/resume-åtgärd**, som inte kallar det en ny START och inte skriver innan verifiering.
- `custom_components/brewassistant/button.py` har `button.brewassistant_abort_brewday`
  och `button.brewassistant_rearm_brewday_control`, och REARM kräver read-only.
- `custom_components/brewassistant/brewzilla/brewzilla_emergency_abort.py` begär
  heater/pump OFF och båda utilization 0 samt försöker RAPT profile END, under
  ett in-memory-lockout och best-effort persistent latch. Den **behåller main power**
  för telemetri och markerar fysisk OFF som ej certifierad.
- `dashboard/cards/brewday_control_status.yaml` har redan en separat ABORT-sektion
  utanför vanliga read-only-villkor, och observer-only/START-väg.
- **Risk att inte kopiera:** `dashboard/cards/brewzilla.yaml` och
  `brewzilla_observe_only.yaml` innehåller äldre direkta heater/pump toggles.
  De ska inte återanvändas som BA-STYRNING i det nya kortet.
- Fynden gäller kod, **inte** ett genomfört vått hårdvarutest eller verifierad
  ABORT-effekt under transportfel.

## Backendkontrakt som behöver specificeras/byggas (INGET NYTT ÄR IMPLEMENTERAT)

**Read-only status (föreslagna konceptuella fält):**
`selected_role`, `effective_role`, `pending_transition`, `reason`,
`owner`, `session_identity`, `source_freshness`, `can_request_control`,
`abort_latched`, `abort_result`, `physical_off_verified` (förblir false
utan verklig fysisk verifiering).

**Operatörsactions (logiska kontrakt, namn ej låsta):**
- `request_observe`: omedelbar fail-passive BA-disarm, inga fysisk OFF/0.
- `request_assist`: välj BA-styrning under pågående giltig session via
  backendpreflight med explicit bekräftelse och race-safe identitet; inga gamla
  planer återspelas.
- `abort`: befintlig BA-ägda nödstoppssekvens.
- `rearm_after_abort`: separat fysisk kontroll, återgång till observe.

Allt måste kunna användas från vilket HA-UI som helst; BrewAssistant får inte
kräva eller ens importera Brewery Ecosystem Card.

## Minimala tester inför beta

1. BA utan kort: normal drift och växling måste fungera via HA-actions.
2. Kort utan BA: observation fungerar, inga falska BA-/ABORT-kontroller.
3. Aktiv RCL-profil: ÖVERVAKA → BA-STYRNING genom färsk preflight, **utan ny RAPT START**, profil/target/steg oförändrade.
4. Aktiv RCL-profil: BA-STYRNING → ÖVERVAKA stoppar BA writes och pending lease, **utan profil-STOP, heater OFF eller pump OFF/0**.
5. Snabb toggling / dubbla knapptyck: ingen läckande delayed write, ingen stale-plan replay.
6. Reconnect/source loss/ändrat step och HA-restart: får aldrig återta styrningen tyst.
7. ABORT i båda lägena, vid pending confirmation, oavsett ägarprocess och vid concurrent tick: nödsekvens prioriteras, positiva writes spärras.
8. ABORT med RCL nere eller trasig readback: visa failures/unknown; inget påstående om fysiskt stopp; latching/rearm testas separat.
9. REARM kräver read-only, lokal inspektion, ger **ingen START eller återaktiverade writes**.
10. Backend unit/integration + HA smoke + övervakat vattenprov på exakt beta-SHA före depreciering av gamla UI:t.

**Första implementationsinsats:** specificera och testa den backendägda
`request_assist`-övergången för en redan aktiv RCL-session. UI-knappen byggs
först när denna är verifierad. `request_observe` och `ABORT` kan återanvända
befintliga backendflöden men behöver UI-kontrakt/utfallsstatus och tester.
