# Arkitekturbeslut — BrewAssistant som fristående processbackend

**Beslut:** 2026-12-03 · **Status:** accepterad målarkitektur, inte implementerad migration · **Branch:** `dev`.

Det nya projektet
[HA-Brewery-Ecosystem-Card](https://github.com/Jocke1970/HA-Brewery-Ecosystem-Card)
ska på sikt kunna **ersätta BrewAssistants befintliga Lovelace-gränssnitt**.
Det ska samtidigt vara **fullt fristående** och användbart även om BrewAssistant inte
är installerad.

BrewAssistant fortsätter vara en **självständig Python-backend** som koordinerar
hela bryggprocessen och anslutna backends. BrewAssistant får inte känna till,
kräva, importera eller installera kortet. Kortet får däremot upptäcka BrewAssistant
som en **valfri** källa till processinformation och operatörsåtgärder.

**Detta dokument är en framtida plan.** Befintliga dashboard-kort, entiteter
och tjänster är tills vidare oförändrade.

## Ansvarsfördelning

**BrewAssistant äger:**

- Brygg-/jäsprocessens tillstånd, receptkälla, runtime-steg och övergångar.
- Samordning mellan Brewfather, RAPT Cloud Link, Grainfather och andra HA-backends.
- Normaliserade värden, källägarskap, färskhet, fel och diagnostik.
- Rekommendationer och alla backendvillkor för Read-only, Supervised Apply,
  operatörskvittens samt separat ABORT/NÖDSTOPP.
- Åtgärder med ny validering vid anropet, fysisk readback när sådan krävs,
  audit/Flight Recorder samt resultat- och varningsstatus.

**Brewery Ecosystem Card äger:**

- Equipment View (utrustningsöversikt), Brewery View (fysiska kopplingar/ekosystem).
- Presentation av BA-process och tillåtna åtgärder om BA råkar vara tillgänglig.
- Dialoger och visuell kvittens från operatör, aldrig de faktiska säkerhetsbesluten.
- Fristående HA-entitetsadaptrar för Grainfather, RAPT/RCL, manuell/extern utrustning.
- Läsbart UI när BA saknas, är `unavailable` eller källor är inaktuella.

## Låsta styrkontrakt

```text
Kort (endast begäran + presentation)
  -> BrewAssistant HA-tjänst (valfri processmotor, alltid omprövad säkerhet)
  -> RAPT Cloud Link (enda BA-styrvägen vid RCL Brewing)
  -> BrewZilla (RAPT/RCL äger aktiv profil)
```

- Kortet får **aldrig** lägga till en parallell direktstyrväg till BrewZilla
  som kringgår BA/RCL-kontraktet.
- Vid förlorad RCL-kontakt upphör BA med nya kommandon. Bortfallet får **inte**
  tolkas som STOP, heater OFF, pump OFF, utilization 0 eller step-advance.
- Styrbarhet beror på aktuell källa, ägarskap, identitet, färskhet,
  readbacks, valt läge och explicit operatörsbeslut.
- ABORT är en separat, uttrycklig åtgärd. HA:s servicestatus är inte automatiskt
  bevis på att fysisk utrustning är avstängd.
- När BA styr GF30 används Grainfather-integrationens tillåtna och verifierade tjänster
  enligt BA:s egna villkor. Ingen ny genväg i kortet.
- Om BA inte är installerad kan kortet visa andra integrationers egna kontroller,
  men endast via deras etablerade gränssnitt och säkerhetsmodell;
  aldrig som om BA:s Supervised Apply vore aktivt.

## Gränssnittskontrakt som ska specificeras innan UI-migration

Kortet behöver kunna läsa en **normaliserad, versionerad HA-yta** för:

1. Körning/session: läge, faktisk processkälla, ägare, identitet, steg och fas.
2. Aktuellt/önskat/rekommenderat: målvärden med tydlig skillnad mellan
   observation, recept, rekommendation och senast verifierad applicering.
3. Datakvalitet: observationstid, färskhet, source loss, `unknown`, `unavailable`,
   fallback, och eventuella konflikter mellan datakällor.
4. Tillåtna nästa åtgärder: action ID, parametrar, kvittenskrav, varför spärrad,
   samt aktuellt förväntat steg/session för race-safe anrop.
5. Resultat: pending/applied/rejected/timeout/readback, varningar och auditreferens.

Det är **krav på framtida kontrakt**, inte en deklaration av att alla sådana
entiteter eller tjänster redan finns. Utgå först från befintlig BA-kod och
`custom_components/brewassistant/services.yaml`; hitta gap utan att hitta på
entitetsnamn eller flytta affärslogik till JavaScript.

## Migration – ingen big bang

1. **Kartläggning:** inventera samtliga nuvarande `dashboard/cards/`-kort,
   entiteter, tjänster, villkor och motsvarande backendägare.
2. **Equipment View:** bygg ett read-only-kort som fungerar helt utan BA.
3. **Brewery View:** kopplingar mellan fysisk utrustning som konfigurerade länkar,
   inte påstådd verifierad vätske-/pumpdrift.
4. **BA-adapter:** optional process-/statuspresentation när BA finns, med
   konservativ hantering av saknade och gamla observationer.
5. **Operatörsflöden:** flytta Supervised Apply/CONFIRM/REJECT,
   ABORT, bryggsteg och diagnostik **en funktion i taget**. All styrning
   förblir backendvaliderad.
6. **Parallell testperiod:** behåll befintliga Lovelace/YAML-kort som
   referens och fallback tills full funktions- och säkerhetsparitet visats.
7. **Utfasning:** rensa äldre UI först efter HA-/hårdvarutest,
   godkänd beta, versionsdokumentation och separat operatörsgodkännande.

Befintlig `dashboard/README.md` gäller under migrationen, inklusive
språkspegling, säkerhet och separata operatörskort. Ingen release eller
kontrollväg ändras av detta beslut.

## Omedelbar nästa milstolpe

En granskbar **UI→HA-kontraktsinventering**: tabell med varje nuvarande
BrewAssistant-kort, vilka `sensor.*` / `binary_sensor.*` / tjänster
det använder, vilka operatörsåtgärder det tillåter och vilka
säkerhetskrav backend redan upprätthåller. Därefter design av
Brewery Ecosystem Card-adaptern.

Se även
[Brewery Ecosystem Card ADR-001](https://github.com/Jocke1970/HA-Brewery-Ecosystem-Card/blob/dev/docs/ADR-001-frontend-backend-separation.md).
