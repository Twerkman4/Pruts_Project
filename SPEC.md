# SPEC: CSRD-rapportagetool

**Status:** concept v0.7 · **Eigenaar:** Thimo · **Laatst bijgewerkt:** 9 december 2026
**Taal van dit document:** Nederlands (werkdocument). **Taal van de tool:** Engels (zie sectie 2 en 8).

> Dit document is de enige bron van waarheid voor de tool. Wat hier niet staat, bouwen we niet.
> Elke wijziging in de eisen wordt eerst hier vastgelegd (zie "Wijzigingslog" onderaan) en daarna pas gebouwd.

Legenda: **[AANNAME]** = ik ga hiervan uit, graag bevestigen of corrigeren · **[OPEN]** = nog te beslissen.

---

## 1. Doel

Een eenvoudige webtool waarmee een groep en haar entiteiten samen het CSRD-duurzaamheidsverslag voorbereiden: van scope en materialiteit tot data-invoer, berekening, review en export.

**Succes betekent:** iemand zonder CSRD-kennis kan zijn deel invullen zonder handleiding, en de groep kan het resultaat aantoonbaar controleren.

## 2. Principes (gelden voor elke beslissing)

1. **Gemak boven volledigheid.** Vraag zo min mogelijk. Liever een redelijke schatting met label dan een vraag die niemand kan beantwoorden.
2. **De tool is volledig in het Engels, in eenvoudig Engels.** Alle schermen, vragen, toelichtingen, foutmeldingen, e-mails, exports en AI-uitleg zijn Engels. Schrijfniveau: CEFR B1, korte zinnen, geen jargon zonder uitleg. Gebruikers zijn vaak geen moedertaalsprekers, dus: geen spreektaal, geen idioom.
3. **Elke vraag heeft een toelichting** met vaste kopjes: *What are we asking?* · *Why do we ask this?* · *Where can you find it?* · *Example.*
4. **Rekenwerk is altijd code, nooit AI.** AI mag uitleggen, voorstellen en signaleren. Cijfers komen uit vaste, geteste formules.
5. **Alles is herleidbaar.** Bij elk getal zie je bron, methode, factor, wie het invoerde en wanneer.
6. **Geen onnodige leveranciersuitvraag.** Entiteiten hoeven geen leveranciersdata op te sporen die ze niet hebben. Valt er terug te vallen op spend-based, dan doen we dat.
7. **Versie-onafhankelijk.** Datapunten en teksten hangen aan een standaardversie, zodat wijzigingen in de ESRS geen herbouw vragen.

## 3. Bronnen en terminologie

| Onderwerp | Bron | Versie / status |
|---|---|---|
| Rapportagestandaard | Vereenvoudigde ESRS: Gedelegeerde Verordening (EU) 2026/1563 van 3 juli 2026 | Gepubliceerd in het Official Journal op 21 september 2026. Geldt voor boekjaren vanaf 1 januari 2027; voor boekjaar 2026 mag de oude of de nieuwe versie |
| Emissieberekening | GHG Protocol: Corporate Standard (revised edition 2004), Scope 2 Guidance (2015), Scope 3 Standard | Besloten 9 december 2026: Scope 2 Guidance 2015 tot de herziening definitief is (in oktober 2026 nog in consultatie). Scope 3: **[OPEN]** bij de scope 3-stap |
| Factoren scope 1 en 2 | CO2emissiefactoren.nl, lijst 2026 (Nederland); AIB European Residual Mixes 2025, versie 1.0 van 26 mei 2026 (restmix Europa) | Besloten 9 december 2026, zie sectie 6.4. Andere landen: **[OPEN]** (TODO) |
| Spend-based factoren | Cornerstone_EEIO_v1-2026_Spend-based_GHG_Emission_Factors.xlsx | Geanalyseerd: kg CO2e/USD, jaren 2017-2026 (dollarjaar = datajaar), producenten- en afnemersprijs, landspecifiek (o.a. NLD, DEU), GWP IPCC AR6, eigen wisselkoerstabel, NAICS-koppeling, 405 sectoren |

**Regel voor taalgebruik:** de tool gebruikt de **officiële Engelse termen** uit de ESRS en het GHG Protocol (de Engelse tekst van de standaarden is de brontekst) en legt ze in plain English uit. De woordenlijst (bijlage A) is leidend. Een term heeft in de hele tool altijd dezelfde schrijfwijze (bijvoorbeeld altijd "double materiality", nooit "dual materiality assessment" op een andere plek).

**Regel voor inhoud:** ESRS-teksten en datapunten worden uit de officiële bron geladen, niet uit het geheugen van een AI-model.

## 4. Gebruikers en rechten

| Rol | Niveau | Mag |
|---|---|---|
| **Groepsadmin** | Groep | Structuur, gebruikers, materialiteit, definitieve goedkeuring, groepsrapportage, instellingen |
| **Groepsreviewer** | Groep | Alles in alle entiteiten lezen, opmerkingen plaatsen, niet wijzigen |
| **Entiteitsmanager** | Entiteit | Taken verdelen binnen de eigen entiteit, invoer goedkeuren, indienen bij de groep |
| **Entiteitsinvuller** | Entiteit | Alleen toegewezen vragen van de eigen entiteit invullen |
| **Auditor (extern)** | Groep | Alleen lezen + audit trail, tijdelijke toegang |

**Besloten (9 december 2026):**
- De groepsadmin maakt gebruikers aan met een tijdelijk wachtwoord; bij de eerste login kiest de gebruiker een eigen wachtwoord.
- Tweestapsverificatie (authenticator-app) is verplicht vanaf het begin, met herstelcodes.
- De externe auditor mag de hele groep inzien (alleen lezen) en heeft een einddatum.
- Eén verslagperiode voor de hele groep.

**Harde regels:**
- Een entiteitsgebruiker ziet nooit data van een andere entiteit.
- Na indiening door de entiteitsmanager is de data vergrendeld; alleen de groepsadmin kan heropenen, met reden in de log.
- Elke wijziging wordt gelogd (wie, wat, wanneer, oude en nieuwe waarde).

## 5. Procesvolgorde in de tool

1. **Opzet:** groep, entiteiten, verslagperiode, standaardversie, consolidatiemethode.
2. **Dubbele materialiteit:** door de groep. De DMA, het IRO-register (impacts, risks, opportunities met scores, onderbouwing en besluit), policies, actions en targets vult de groep in, niet de entiteiten. De DMA-workshops zijn al doorlopen (onder leiding van de sustainability reporting specialist, met het MT); de uitkomst wordt in de tool vastgelegd als startpunt van het IRO-register.
3. **Datauitvraag:** alleen datapunten bij onderwerpen die materieel zijn. Entiteiten leveren alleen data die op een factuur, in een logboek of in een bestaand systeem staat. Wat de groep centraal heeft (grootboek, HR, omzet) haalt de groep zelf op. Doel: de werkbelasting voor entiteiten zo laag mogelijk houden.
4. **Emissieberekening:** scope 1, 2 en 3.
5. **Review en goedkeuring:** per entiteit, daarna op groepsniveau.
6. **Rapportage-export.**

Onderwerpen volgens de ESRS-structuur: ESRS 2 (algemeen), E1 klimaat, E2 vervuiling, E3 water, E4 biodiversiteit, E5 circulaire economie, S1 eigen personeel, S2 werknemers in de waardeketen, S3 getroffen gemeenschappen, S4 consumenten, G1 bedrijfsgedrag. **[OPEN]** controleren of de vereenvoudigde versie dit aanpast.

### 5.1 Consolidatie

- **Besloten (9 december 2026):** financial control. Elke entiteit valt voor 100% onder financial control. Entiteiten krijgen hierover geen vragen.
- Het datamodel bewaart de consolidatiemethode per groep en een eigendomsaandeel per entiteit (standaard 100%), zodat latere klanten een andere situatie kunnen vastleggen.
- Entiteitenstructuur: plat (groep en entiteiten), met een veld voor een moederentiteit zodat een hiërarchie later mogelijk is.

### 5.2 Dubbele materialiteit (DMA)

*Akkoord opdrachtgever, 9 december 2026.*

- De DMA wordt door de groep ingevuld, per verslagperiode. Entiteiten zien en doen niets in de DMA.
- Basis is de lijst met topics en sub-topics uit ESRS 1 Appendix A (de versie die bij de verslagperiode hoort). De lijst wordt uit de officiële tekst geladen, niet uit het geheugen van een AI-model. Voor Gedelegeerde Verordening (EU) 2026/1563: 10 topics en 37 sub-topics; S1 en S2 worden apart beoordeeld.
- De groep kan entity-specific topics toevoegen (ESRS 1 par. 11), met een naam en een korte omschrijving.
- Per sub-topic legt de groep vast: impact materiality-score (1 tot 5), financial materiality-score (1 tot 5), onderbouwing (verplicht), bronnen (bijvoorbeeld workshopverslag, als bijlage) en optioneel de onderliggende impacts, risks en opportunities (IRO's). De scores worden per sub-topic gegeven; IRO's zijn onderbouwing en hebben geen eigen score.
- Elke score heeft een vaste omschrijving in de tool, gebaseerd op de criteria van ESRS 1 (impact: scale, scope, irremediable character en likelihood; financieel: omvang en kans van het financiële effect). Die omschrijving wordt bij de goedkeuring mee bewaard.
- Per IRO: korte omschrijving, type (impact, risk of opportunity), bij impacts actual of potential en positive of negative, plek in de keten (own operations, upstream, downstream) en tijdshorizon (short, medium, long term).
- De groep legt per periode één drempel per dimensie vast; standaard 3. Een sub-topic is materieel als ten minste één score de drempel haalt of overschrijdt. De tool berekent dit; de gebruiker kan het niet met de hand overschrijven.
- Een topic is materieel als ten minste één sub-topic materieel is.
- Alleen de groepsadmin vult de DMA in (de sustainability reporting specialist krijgt die rol). De groepsreviewer en de auditor kunnen de DMA lezen, niet wijzigen.
- Goedkeuring: de groepsadmin keurt de DMA goed, met datum en optioneel het besluit van het MT als bijlage. Daarna is de DMA voor die periode vergrendeld. Heropenen kan alleen door de groepsadmin, met reden.
- Elke wijziging (score, onderbouwing, drempel, IRO, goedkeuring, heropening) staat in de audit trail.
- De tool toont de uitkomst als lijst van materiële topics en sub-topics, en als matrix (impact tegen financieel).

### 5.3 Datauitvraag gekoppeld aan de DMA

*Akkoord opdrachtgever, 9 december 2026.*

- De groepsadmin start de uitvraag per verslagperiode, pas nadat de DMA is goedgekeurd. Bij het starten wordt de lijst materiële sub-topics vastgelegd.
- Elke vraag staat in een vragencatalogus (als data, niet in de code) met: sleutel, niveau (entiteit of locatie), eenheid, of bewijs verplicht is, gekoppelde sub-topics of 'altijd nodig', en de ESRS-disclosure. De koppeling aan sub-topics is een keuze van de tool, geen ESRS-tekst.
- Een entiteit krijgt een vraag als die altijd nodig is, of als ten minste één gekoppeld sub-topic materieel is.
- Een antwoord is een waarde (exact decimaal) met vaste eenheid, of 'not applicable' met reden. Een schatting krijgt het label *estimated* en een verplichte reden.
- Waar bewijs verplicht is, kan een antwoord niet worden ingediend zonder bijlage (behalve bij 'not applicable').
- Entiteitsinvullers vullen in; de entiteitsmanager dient in als alles beantwoord is. Daarna geldt de vergrendeling uit sectie 4.
- Na heropenen en opnieuw goedkeuren van de DMA kan de groepsadmin de uitvraag bijwerken. Nieuwe vragen komen erbij; vragen die niet meer nodig zijn blijven met antwoorden bewaard en worden gemarkeerd.
- De groep ziet per entiteit de voortgang. De uitvraag heeft een deadline die in de tool zichtbaar is. Herinneringen per e-mail vallen buiten deze stap.
- Eerste vragenset (10 vragen): profiel (locaties met type en land; NACE-code per locatie) en energie en emissiebronnen (elektriciteit, garanties van oorsprong, aardgas, overige brandstof en warmte of stoom en eigen opwek per locatie; brandstof wagenpark en bijgevuld koudemiddel per entiteit).
- Het tijdelijke tekstveld 'Notes' uit step 02 vervalt.

## 6. Emissieberekening: regels

### 6.1 Volgorde van betrouwbaarheid (automatische terugval)

| Niveau | Methode | Gebruik |
|---|---|---|
| 1 | Leveranciersspecifiek: hoeveelheid van de factuur (kWh, m³, liter) × leveranciersspecifieke factor | Energie, brandstof, gas. De hoeveelheid staat op de factuur, dus **verplicht invoeren** |
| 2 | Marktgebaseerd (scope 2): garanties van oorsprong of contractspecifieke factor | Als leveranciersfactor ontbreekt |
| 3 | Locatiegebaseerd (scope 2): netgemiddelde factor | **Altijd naast** marktgebaseerd tonen (dual reporting) |
| 4 | Spend-based: uitgave × EEIO-factor (Cornerstone) | Scope 3 waar geen fysieke data is, vooral categorie 1 (gekochte goederen en diensten) |

- De tool kiest automatisch het hoogst haalbare niveau per regel.
- Bij elke regel staat welk niveau is gebruikt, met een **datakwaliteitslabel**: *gemeten* · *berekend uit hoeveelheid* · *geschatte hoeveelheid* · *geschat (spend-based)*. *Geschatte hoeveelheid* geldt als de entiteit een hoeveelheid als *estimated* heeft ingevuld (besloten 9 december 2026).
- **Geen dubbeltelling:** een inkoopregel krijgt precies één methode. Heeft een regel al een fysieke hoeveelheid (niveau 1), dan telt de uitgave niet ook nog spend-based mee.

### 6.2 Scope 3

- Alle 15 categorieën van het GHG Protocol staan in de tool, met per categorie status: *relevant / niet relevant (met reden) / nog niet berekend*.
- **Fase 1:** categorie 1 (gekochte goederen en diensten) via spend-based; overige categorieën **[OPEN]**.
- Nieuw verwachtingsbeheer: de tool maakt zichtbaar welk deel van de scope 3 is berekend en met welke kwaliteit.

### 6.3 Spend-based met Cornerstone

- **Invoer:** één upload (CSV of Excel) met grootboek- of inkoopdata: minimaal datum, bedrag, valuta, grootboekrekening of omschrijving, leverancier.
- **Taal van de invoerdata:** de tool is Engels, maar grootboekomschrijvingen en leveranciersnamen in de upload kunnen Nederlands of een andere taal zijn. De mapping moet daar goed mee omgaan (bijvoorbeeld "brandstof", "huur", "reiskosten"). De gebruiker ziet het voorstel in het Engels, met de originele omschrijving ernaast.
- **Mapping:** de tool stelt per grootboekrekening een EEIO-categorie voor. De gebruiker bevestigt of past aan. De mapping wordt bewaard en volgend jaar hergebruikt.
- **Berekening:** uitgave (in de valuta van de factor) × factor = kg CO₂e.
- **Te beslissen na lezen van het bestand [OPEN]:**
  - Valuta en prijsjaar van de factoren, en hoe we omrekenen (wisselkoers, prijsindexatie).
  - Regio-afhankelijkheid (de factoren zijn mogelijk VS-gebaseerd; dit moet zichtbaar in de uitleg).
  - Producentenprijs versus afnemersprijs, en welke posten (btw, marges) buiten de uitgave blijven.
  - Welke gassen en GWP-set (bijvoorbeeld AR5/AR6) gebruikt worden.

### 6.4 Scope 1 en 2 (step 05)

*Akkoord opdrachtgever, 9 december 2026.*

- **Bronnen:** CO2emissiefactoren.nl lijst 2026 voor brandstoffen, Nederlandse stroom, warmte en koudemiddelen; AIB European Residual Mixes 2025 voor de restmix van andere Europese landen. De bestanden staan ongewijzigd in `reference/factors/`, met een koppelbestand dat zegt welke regel en kolom de tool gebruikt. Die koppeling is een keuze van de tool.
- **Factorjaar:** de tool gebruikt de nieuwste gepubliceerde versie op het moment van rekenen en legt de versie per resultaat vast. Opnieuw rekenen met een nieuwere versie mag; oude runs blijven bewaard.
- **Scope 1:** brandstof × verbrandingsfactor (TTW; de ketenemissies horen bij scope 3). Diesel en benzine: pompbrandstof B7 en E10. Koudemiddel: bijgevulde kg × GWP100 (IPCC AR6). Geen factor (bijvoorbeeld stookolie, overige brandstof, overig koudemiddel): geen resultaat, melding "factor missing".
- **Scope 2 location-based:** ingekochte kWh × netfactor van het land (productie-emissies). Warmte × warmtefactor.
- **Scope 2 market-based:** kWh met garanties van oorsprong × 0; de rest × factor van de leverancier (vraag E9), anders × restmix van het land. Nederland heeft geen restmix bij AIB; daar geldt "grijze stroom" van CO2emissiefactoren.nl. Garanties boven de ingekochte kWh: geen resultaat, melding.
- **Laden van elektrische auto's (E7):** scope 2, met de factoren van het land van de entiteit.
- **Energie:** de tool rekent het energieverbruik uit in MWh per energiedrager, met vaste omrekeningen uit dezelfde bron (MJ per eenheid). Hernieuwbaar: stroom met garanties van oorsprong en eigen opwek.
- **Rekenrun:** de groepsadmin start een run. Een run bewaart de gebruikte factorversies en alle regels; runs en regels zijn niet te wijzigen of te verwijderen. Uitkomsten worden opgeslagen met 12 decimalen (half naar boven afgerond) en pas bij het tonen afgerond.
- **Vragencatalogus v2:** nieuwe vraag E9 (emissiefactor van de stroomleverancier, per locatie, met bewijs). Een lopende uitvraag gaat bij bijwerken over naar v2; antwoorden blijven staan.
- **Andere landen (China, Turkije, VS en Europese netfactoren):** **[OPEN]** (TODO). Tot er een goedgekeurde bron is, toont de tool "factor missing".

### 6.5 Wat de tool uitdrukkelijk niet doet

- Geen schatting van data die de gebruiker niet heeft ingevoerd, zonder label.
- Geen AI-berekening van cijfers.
- Geen automatische oordelen over materialiteit; de tool geeft hulp, de gebruiker besluit.

## 7. Rol van AI in de tool

| Mag | Mag niet |
|---|---|
| Vragen in plain English uitleggen (altijd Engels, ook als de invoer Nederlands is) | Cijfers berekenen of afronden |
| Voorstel doen voor mapping grootboek → EEIO | Mapping zonder bevestiging toepassen |
| Signaleren van opvallende waarden ("40% hoger dan vorig jaar, klopt dat?") | Waarden zelf aanpassen |
| Concepttekst voor het verslag voorstellen op basis van ingevoerde data | Tekst opnemen zonder menselijke goedkeuring |

Alle AI-voorstellen zijn herkenbaar als voorstel en worden gelogd.

## 8. Niet-functionele eisen

- **Techniek:** Python/Django met PostgreSQL (akkoord opdrachtgever, 9 december 2026).
- **Klanten:** het datamodel heeft een tenant-laag, zodat de tool later aan andere bedrijven kan worden aangeboden zonder herbouw.
- **Bewijs:** bij elk datapunt kunnen bestanden worden opgeslagen (met hash); na indiening niet meer te verwijderen.
- **Factorversies:** elke berekening bewaart de gebruikte factor en de versie van de factorbibliotheek; een vrijgegeven versie is niet te wijzigen.
- **Hosting:** uitsluitend in de EU (bevestigd door opdrachtgever, 9 december 2026). **[OPEN]** aanbieder; pas nodig vóór de eerste testomgeving. Dit geldt ook voor back-ups en voor eventuele AI-diensten die data verwerken.
- **Privacy:** personeelsgegevens (ESRS S1) zijn alleen zichtbaar voor wie ze nodig heeft; waar mogelijk geaggregeerd invoeren.
- **Taal:** uitsluitend Engels (beslissing opdrachtgever, 9 december 2026). Teksten staan niet hard in de code maar in aparte taalbestanden, zodat een andere taal later zonder herbouw kan worden toegevoegd.
- **Formaten:** datums als 31 Dec 2026 of ISO (2026-12-31), geen dubbelzinnige notatie; getallen met punt als decimaalteken en duidelijke eenheid bij elk invoerveld (kWh, litres, EUR).
- **Apparaten:** de tool is ontworpen voor gebruik op een **laptop** (moderne desktopbrowsers, bijvoorbeeld Chrome, Edge, Firefox, Safari). Mobiel gebruik is geen eis en wordt niet getest of geoptimaliseerd (bevestigd door opdrachtgever). Basisregels voor toegankelijkheid blijven gelden: goed leesbaar contrast, bediening met toetsenbord, duidelijke foutmeldingen.
- **Prestaties:** ten minste **50 gelijktijdige gebruikers** zonder merkbare vertraging (bevestigd door opdrachtgever). Wordt getest met een belastingtest voordat fase 1 als klaar geldt. Grote uploads (grootboekexport) mogen op de achtergrond verwerkt worden, met een duidelijke voortgangsmelding.

## 9. Buiten scope (fase 1)

*Akkoord opdrachtgever, 9 december 2026.*

- Digitale tagging (XBRL/ESEF)
- Koppelingen met boekhoudpakketten (alleen bestandsupload)
- Alle onderwerpen behalve E1 klimaat en een basis ESRS 2
- Scope 3 anders dan categorie 1
- Optimalisatie voor mobiel (en tablet)
- Andere tool-talen dan Engels (de techniek ondersteunt het later, maar we leveren het niet in fase 1)

## 10. Fases en "klaar"-criteria

> **Fasering herzien (9 december 2026, akkoord opdrachtgever):** de DMA en een minimale data-uitvraag komen vóór de volledige E1-berekening. Volgorde: fundament (step 02) → DMA vastleggen en minimale uitvraag → verslaglegging (ESRS 2, policies, actions, targets) → overige materiële onderwerpen → export en marktuitrol. Zie het plan "CSRD-tool: plan en roadmap". De criteria hieronder blijven gelden voor het E1-deel.

### Fase 1: prototype E1 Klimaat
**Klaar als:**
- [ ] De tool blijft snel bij 50 gelijktijdige gebruikers (belastingtest geslaagd).
- [ ] Alle data en back-ups staan in de EU.
- [ ] Een groep met 2 entiteiten en alle vier de rollen kan worden aangemaakt.
- [ ] Een entiteitsinvuller ziet uitsluitend eigen entiteit en eigen taken.
- [ ] Elke invoervraag toont de vier toelichtingsonderdelen, in plain English (B1).
- [ ] Alle schermen, meldingen en exports zijn Engels; geen Nederlandse tekst in de gebruikersinterface.
- [ ] Energiefactuurgegevens (hoeveelheid + eventueel leveranciersfactor) worden verwerkt volgens niveau 1 tot 3.
- [ ] Een grootboekupload wordt gekoppeld aan EEIO-categorieën en spend-based berekend.
- [ ] Geen enkele inkoopregel telt dubbel.
- [ ] Elk resultaat toont bron, methode, factor en datakwaliteitslabel.
- [ ] De testset (zie 11) geeft exact de met de hand berekende uitkomsten.
- [ ] Een wijziging is terug te vinden in de audit trail.

### Fase 2: overige onderwerpen, materialiteit en reviewflow
### Fase 3: rapportage-export en eventueel digitale tagging

## 11. Testen

- Een **vaste testset**: 1 groep, 2 entiteiten, circa 30 inkoopregels en 6 energiefacturen, met door een mens berekende uitkomsten.
- Elke bouwstap draait deze set opnieuw. Afwijking = stap niet klaar.
- Gebruikerstest per rol met minstens één echte gebruiker per rol voordat een fase als afgerond geldt.

## 12. Open vragen (graag beantwoorden)

1. Voor welk **boekjaar** rapporteren jullie als eerste? (ESRS-versie: zie sectie 3; vanaf boekjaar 2027 geldt de vereenvoudigde versie.)
2. Hoeveel **entiteiten** en **gebruikers** verwacht je, en in welke landen?
3. Welke **valuta's** komen voor in de inkoopdata?
4. Welk **boekhoudpakket** en welk formaat heeft de export? (Bepaalt de uploadvelden.)
5. Is er een **externe assurance-partner**, en wil die eisen meegeven aan de audit trail?
6. ~~Taal van de tool~~ **Besloten: Engels.** Nog open: moet het uiteindelijke verslag (export) ook in het Engels zijn, of wil je daar een andere taal voor?
7. ~~Eigenaar~~ DMA en inhoud liggen bij de groep (sustainability reporting specialist en MT). Nog open: wie is **eigenaar** voor inhoudelijke goedkeuring van teksten en toelichtingen?
8. Valt de groep onder de **nieuwe drempel** (1.000 medewerkers en € 450 miljoen omzet) of rapporteert ze vrijwillig?

## Appendix A: glossary (draft, in English as shown in the tool)

| Term | Plain English explanation |
|---|---|
| CSRD | An EU rule that requires large companies to report on sustainability |
| ESRS | The standard that says *what* you must report |
| Double materiality | Looking at two sides: what your company does to people and the environment, and what sustainability topics do to your company |
| Scope 1 | Emissions from sources you own or control, such as gas in your own boilers and fuel in your own vehicles |
| Scope 2 | Emissions from the energy you buy, such as electricity and heat |
| Scope 3 | Emissions elsewhere in your value chain, such as from suppliers and business travel |
| Location-based | Calculated with the average emissions of the power grid in your country |
| Market-based | Calculated with what you actually bought, for example green electricity with guarantees of origin |
| Spend-based | Emissions estimated from the money you spent |
| Emission factor | A number that converts an amount or a cost into kilograms of CO2 equivalent (CO2e) |
| Data quality label | A tag that shows how reliable a number is: measured, calculated from quantity, estimated quantity, or estimated (spend-based) |
| Audit trail | A log that shows who changed what, and when |

## Wijzigingslog

| Datum | Versie | Wijziging | Door |
|---|---|---|---|
| 2026-12-09 | 0.1 | Eerste concept | Claude + [naam] |
| 2026-12-09 | 0.2 | Tool volledig Engels (UI, toelichtingen, glossary, AI-uitleg); taalbestanden i.p.v. hardcoded tekst; Engelse ESRS/GHG-termen als standaard; open vraag 6 aangepast | Claude + [naam] |
| 2026-12-09 | 0.3 | Bevestigd: 50 gelijktijdige gebruikers, EU-hosting, laptop (mobiel niet vereist), buiten-scope fase 1 akkoord; aannames/open punten in sectie 8 en 9 afgesloten; twee klaar-criteria toegevoegd | Claude + [naam] |
| 2026-12-09 | 0.4 | Besluiten 9 december: DMA vóór volledige E1-berekening; DMA, IRO's, policies, actions en targets door de groep; financial control 100% voor alle entiteiten; platte structuur met uitbreidingsveld; tijdelijk wachtwoord plus verplichte 2FA; één periode per groep; auditor ziet hele groep; Django/PostgreSQL; tenant-laag, bewijsbestanden, factorversies; ESRS 2026/1563 en Cornerstone-analyse in sectie 3 | Claude + Thimo |
| 2026-12-09 | 0.5 | Sectie 5.2 Dubbele materialiteit toegevoegd: ESRS 1 Appendix A, scores 1-5 per sub-topic voor impact en financieel, drempel standaard 3, IRO's als onderbouwing, alleen groepsadmin vult in, goedkeuring en vergrendeling | Claude + Thimo |
| 2026-12-09 | 0.6 | Sectie 5.3 Datauitvraag gekoppeld aan de DMA toegevoegd: start na goedgekeurde DMA, vragencatalogus met koppeling aan sub-topics, 10 vragen, bewijs, estimated en not applicable met reden | Claude + Thimo |
| 2026-12-09 | 0.7 | Sectie 6.5 Scope 1 en 2 toegevoegd: bronnen CO2emissiefactoren.nl 2026 en AIB-restmix 2025, GHG Protocol-versies in sectie 3, vierde datakwaliteitslabel *geschatte hoeveelheid*, vraag E9 leveranciersfactor (vragencatalogus v2), energie in MWh, andere landen TODO | Claude + Thimo |
