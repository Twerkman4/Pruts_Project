# SPEC: CSRD-rapportagetool

**Status:** concept v0.57 · **Eigenaar:** Thimo · **Laatst bijgewerkt:** 14 december 2026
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
| Spend-based factoren | Cornerstone_EEIO_v1-2026_Spend-based_GHG_Emission_Factors.xlsx | Geanalyseerd: kg CO2e/USD, jaren 2017-2026 (dollarjaar = datajaar), producenten- en afnemersprijs, landspecifiek (o.a. NLD, DEU), GWP IPCC AR6, eigen wisselkoerstabel, NAICS-koppeling, 405 sectoren. Gebruikt: blad 2026PUR en koersen 2026 (zie 6.3) |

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
- Na indiening door de entiteitsmanager is de data van dat thema vergrendeld (per thema sinds step 32, zie 5.3); alleen de groepsadmin kan heropenen, met reden in de log.
- Elke wijziging wordt gelogd (wie, wat, wanneer, oude en nieuwe waarde).

## 5. Procesvolgorde in de tool

1. **Opzet:** groep, entiteiten, verslagperiode, standaardversie, consolidatiemethode.
2. **Dubbele materialiteit:** door de groep. De DMA, het IRO-register (impacts, risks, opportunities met scores, onderbouwing en besluit), policies, actions en targets vult de groep in, niet de entiteiten. De DMA-workshops zijn al doorlopen (onder leiding van de sustainability reporting specialist, met het MT); de uitkomst wordt in de tool vastgelegd als startpunt van het IRO-register.
3. **Datauitvraag:** alleen datapunten bij onderwerpen die materieel zijn. Entiteiten leveren alleen data die op een factuur, in een logboek of in een bestaand systeem staat. Wat de groep centraal heeft (grootboek, HR, omzet) haalt de groep zelf op. Doel: de werkbelasting voor entiteiten zo laag mogelijk houden.
4. **Emissieberekening:** scope 1, 2 en 3.
5. **Review en goedkeuring:** per entiteit, daarna op groepsniveau (zie 5.4).
6. **Rapportage-export.**

Onderwerpen volgens de ESRS-structuur: ESRS 2 (algemeen), E1 klimaat, E2 vervuiling, E3 water, E4 biodiversiteit, E5 circulaire economie, S1 eigen personeel, S2 werknemers in de waardeketen, S3 getroffen gemeenschappen, S4 consumenten, G1 bedrijfsgedrag. **[OPEN]** controleren of de vereenvoudigde versie dit aanpast.

### 5.1 Consolidatie

- **Besloten (9 december 2026):** financial control. Elke entiteit valt voor 100% onder financial control. Entiteiten krijgen hierover geen vragen.
- Het datamodel bewaart de consolidatiemethode per groep en een eigendomsaandeel per entiteit (standaard 100%), zodat latere klanten een andere situatie kunnen vastleggen.
- **Eigendomsaandeel (besloten 10 december 2026, na de architectuuraudit):** dochters onder financial control tellen voor 100% mee, zoals ESRS E1. Het eigendomsaandeel telt niet mee in de berekening; het is informatie in de export. Emissies buiten de geconsolideerde groep (operationele controle) krijgen in de export UD5 *other*.
- **Consolidatieboom (besloten 10 december 2026):** groep → sub-consolidaties → entiteiten, zoals in een consolidatietool (bijvoorbeeld OneStream). Een sub-consolidatie is een groepering zonder eigen data (bijvoorbeeld per werkveld: leasing, maakindustrie, handel); een sub-consolidatie kan onder een andere sub-consolidatie hangen. Elke entiteit hangt direct onder de groep of onder precies één sub-consolidatie. De groepsadmin beheert de boom; elke wijziging staat in de audit trail.
- De groep telt circa 25 entiteiten in drie werkvelden (opgave opdrachtgever, 10 december 2026).
- Resultaten worden per entiteit, per sub-consolidatie (som van alles eronder) en voor de groep getoond. De som is deterministische code.
- **Weergave zoals OneStream (akkoord opdrachtgever 13 december 2026, step 45):** elk knooppunt dat optelt (de groep en elke sub-consolidatie) heet in de tool *<naam> (cons)*; een entiteit houdt haar eigen naam. Een holding met eigen data is een sub-consolidatie *Holding A* met daaronder de entiteit *Holding A*; die entiteit staat bovenaan onder haar ouder. Het structuurscherm toont de boom met boomlijnen, in- en uitklappen, vetgedrukte knooppunten die optellen en de kolommen type, land, valuta en actief. Dezelfde namen staan overal waar de boom voorkomt (voortgangsmatrix, Excel-subtotalen, vergelijken, resultaten). De tekst *(cons)* staat vast in het taalbestand. Alleen weergave; de data en de rekenregels veranderen niet.
- **Account- en dimensiebomen (akkoord opdrachtgever 13 december 2026, step 47):** alle dimensies zijn bomen zoals in OneStream. De accountdimensie (de datapunten) hangt per topic onder de disclosure requirements; een ouderaccount is de som van zijn kinderen waar de ESRS dat zo opbouwt: E1-7_01 = E1-7_02 + E1-7_03 + E1-7_04, E1-7_02 = E1-7_05 tot en met E1-7_09, *energy production* = E1-7_10 + E1-7_11, S1-5_01 = S1-5_03 + S1-5_04, en twee eigen totalen *Total GHG emissions* (location-based en market-based) = E1-8_01 + E1-8_03 of E1-8_04 + E1-8_05. Heeft een ouder zelf opgeslagen feiten (bijvoorbeeld E1-7_01 met ook de niet gesplitste stroom), dan toont de tool die en de kinderen eronder. Elke UD krijgt een boom met totalen: UD1 *Total gender* en *Total energy carrier*; UD2 *Total contract*, *Total worker type*, *Total hazardousness*, *Total recipient* en *Total hazard class*; UD3 *Total time horizon*; UD4 *Total scope 3* (categorie 1 tot en met 15); UD5 *Total consolidation scope*; UD6 *Total key materials*; UD7 *Total treatment* met *Diverted from disposal* (preparation for reuse, recycling, other recovery), *Directed to disposal* (incineration, landfill, other disposal) en *Destination unknown*. Pollutants (UD2) en leverancierscategorieën (UD8) hebben geen totaal, omdat optellen daar niet klopt. Alleen optelbare feiten (5.7) tellen op; een percentage, rate of gemiddelde staat alleen waar er één waarde is. Een groepspagina *Accounts and dimensions* toont per topic en per knooppunt van de entiteitsboom (5.1) de accounts met per account de UD-bomen, met in- en uitklappen. Alleen groepsrollen. Alleen weergave; de feitenlaag en de rekenregels veranderen niet.
- **Consolidatielogica per account (akkoord opdrachtgever 13 december 2026, step 48, gekozen: plan plus Flow-dimensie):** de logica van OneStream, aangepast aan deze tool.
  - *Accountcatalogus:* elk datapunt heeft vaste eigenschappen, als versie in de tool (niet op het scherm te wijzigen): *account type* (*flow*: een bedrag of hoeveelheid over de periode; *stock*: een stand op de einddatum, zoals het aantal medewerkers; *ratio*: een percentage, rate of gemiddelde; *text*), *is consolidated* (tekst, datums en jaartallen: nee), *is intercompany* (altijd nee: intercompany blijft buiten de invoer, 6.3) en *FX rate* (*average* voor geld; de Cornerstone-koers per jaar, 6.3). De type komt uit het datatype van de officiële lijst; stock en ratio zonder percentage-datatype staan als vaste uitzondering in de catalogus.
  - *Dimensieregels:* per account staat welke UD's en welke tak van elke UD zijn toegestaan (standaard per topic, met uitzonderingen per account), bijvoorbeeld S1: UD1 *Total gender*, UD2 *Total contract* (S1-13: *Total worker type*); E1: UD1 *Total energy carrier*, UD4 alleen het eigen scope-lid; E5: UD2 *Total hazardousness*, UD6 en UD7; G1: UD2 *Total recipient*, UD8. UD3 en UD5 mogen overal. Per account en UD is er één tak. Een test controleert dat elk feit zich aan de regels houdt.
  - *Top-lid per UD:* elke UD krijgt per account een top-lid (*Top UD1* tot en met *Top UD8*) dat de toegestane tak optelt, zonder uitzonderingen.
  - *Consolidatiekolommen:* de pagina *Accounts and dimensions* toont per account *Local* (eigen eenheid of valuta; leeg als de entiteiten verschillende valuta hebben), *Translated* (euro tegen de Cornerstone-koers, alleen voor geld), *Share* (100%, 5.1), *Elimination* (altijd 0, geen intercompany) en *Consolidated* (Share + Elimination). Een account met *is consolidated* nee toont alleen Local.
  - *Ratio's:* een ratio telt niet op. Op een knooppunt rekent de tool de ratio opnieuw uit met de bestaande rekenregels over de entiteiten eronder (teller en noemer eerst optellen, dan delen). De invoer van een ratio (bijvoorbeeld *All invoices paid* en *Paid within standard terms*) staat per soort onder de ratio en telt niet samen op.
  - *Flow-dimensie:* een stock-account kan een verloop tonen: *Opening balance* + *Other movements* − *Leavers* = *Closing balance*. Eerst alleen voor de vaste medewerkers (S1-5_03): opening = S1_3, leavers = S1_4, closing = de som van S1_1 met contract permanent, other movements = closing − opening + leavers (berekend). Ontbreekt opening of leavers bij een entiteit onder het knooppunt, dan toont de tool geen verloop. Voor tijdelijke medewerkers en non-employees geen verloop: de tool vraagt daar geen begin- en vertrekaantallen, en de opdrachtgever kiest ervoor die niet extra uit te vragen (besluit 13 december 2026, step 49).
  - Geen omrekenverschil (CTA): Cornerstone heeft één koers per jaar, dus average en closing zijn gelijk. Alleen weergave; de feitenlaag, de exports en de rekenregels veranderen niet.
  - *Consolidatiekolommen in Excel (akkoord opdrachtgever 13 december 2026, step 49):* de Excel-export van de groep (5.7) krijgt een tabblad *Accounts and dimensions*: per knooppunt van de entiteitsboom (de groep (cons), elke sub-consolidatie (cons) en elke entiteit, in de volgorde van de boom) en per topic dezelfde accountboom als de pagina, met de kolommen *Local*, *Local unit*, *Translated (EUR)*, *Share*, *Elimination* en *Consolidated*. Dezelfde code als de pagina, dus dezelfde waarden en regels (een ratio toont alleen Local en Consolidated, een niet-geconsolideerd account alleen Local). Getallen blijven getallen; een lege cel is geen waarde, geen 0. De filters op thema en sub-consolidatie gelden ook voor dit tabblad. De export van één entiteit krijgt het tabblad niet. De feitenlaag en de rekenregels veranderen niet.

### 5.2 Dubbele materialiteit (DMA)

*Akkoord opdrachtgever, 9 december 2026.*

- De DMA wordt door de groep ingevuld, per verslagperiode. Entiteiten zien en doen niets in de DMA.
- Basis is de lijst met topics en sub-topics uit ESRS 1 Appendix A (de versie die bij de verslagperiode hoort). De lijst wordt uit de officiële tekst geladen, niet uit het geheugen van een AI-model. Voor Gedelegeerde Verordening (EU) 2026/1563: 10 topics en 37 sub-topics; S1 en S2 worden apart beoordeeld.
- De groep kan entity-specific topics toevoegen (ESRS 1 par. 11), met een naam en een korte omschrijving.
- Per sub-topic legt de groep vast: impact materiality-score (1 tot 5), financial materiality-score (1 tot 5), onderbouwing (verplicht), bronnen (bijvoorbeeld workshopverslag, als bijlage) en optioneel de onderliggende impacts, risks en opportunities (IRO's). De scores worden per sub-topic gegeven; IRO's zijn onderbouwing en hebben geen eigen score.
- Elke score heeft een vaste omschrijving in de tool, gebaseerd op de criteria van ESRS 1 (impact: scale, scope, irremediable character en likelihood; financieel: omvang en kans van het financiële effect). Die omschrijving wordt bij de goedkeuring mee bewaard.
- Per IRO: korte omschrijving, type (impact, risk of opportunity), bij impacts actual of potential en positive of negative, plek in de keten (own operations, upstream, downstream) en tijdshorizon (short, medium, long term).
- **Geldt voor (besloten 10 december 2026):** bij een materieel sub-topic legt de groepsadmin vast voor welke entiteiten het geldt: standaard alle entiteiten, of alleen gekozen sub-consolidaties en/of entiteiten (bijvoorbeeld een hoog risico alleen in China). Een sub-consolidatie omvat alle entiteiten eronder, ook entiteiten die later worden toegevoegd. Bij een niet-materieel sub-topic is er geen keuze. De keuze wordt met de goedkeuring vergrendeld en staat in de audit trail.
- De scores blijven per sub-topic; scoring per IRO is niet nodig (besluit opdrachtgever, 10 december 2026). Een DMA per entiteit of per sub-consolidatie is een latere optie.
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
- Een entiteit krijgt een vraag als die altijd nodig is, of als ten minste één gekoppeld sub-topic materieel is **en voor die entiteit geldt** (zie 5.2). Bij het starten legt de uitvraag per sub-topic vast voor welke entiteiten het geldt.
- **Voortgang (besloten 10 december 2026):** de status blijft per entiteit (niet per cijfer). Een entiteit ziet bovenaan in een stappenbalk waar zij staat: energievragen, scope 3-bedragen, ingediend, reviewed. Sinds step 39 toont de stappenbalk de thema's in ESRS-volgorde (zie sectie 8).
- **Invulscherm per thema (besloten 10 december 2026, step 10):** een entiteit vult alle vragen van één thema in één raster in, zoals in een consolidatietool (bijvoorbeeld OneStream). Het thema volgt uit de ESRS-disclosure van de vraag (nu alleen Climate change, E1). Het profiel (locaties en NACE-code) staat bovenaan. Rijen zijn locatie × vraag × soort; kolommen zijn waarde, eenheid, label, reden en bewijs. Eén keer opslaan bewaart alle gewijzigde cellen, met dezelfde controles, rechten, vergrendeling en audit trail als het scherm per vraag. Als één cel fout is, wordt niets opgeslagen en ziet de invuller per rij wat er mis is. Per rij opent *Help* een paneel met de vier toelichtingskopjes en het bewijs van die rij; daar voegt de invuller een bestand toe zodra het antwoord is opgeslagen (step 33). Het scherm per vraag blijft bestaan. Scope 3-bedragen blijven op hun eigen scherm.
- **Calculate (voorlopige berekening):** op het themascherm kan iedereen die de entiteit mag zien op Calculate klikken. De tool rekent dan met dezelfde rekenregels en de nieuwste vrijgegeven factoren (6.4) scope 1 en 2 uit voor alleen deze entiteit en toont per rij en per scope het resultaat, met methode, factor met versie en datakwaliteit. Het resultaat heet *preview*, wordt niet opgeslagen en is geen rekenrun; de officiële rekenrun blijft bij de groepsadmin.
- Een antwoord is een waarde (exact decimaal) met vaste eenheid, of 'not applicable' met reden. Een schatting krijgt het label *estimated* en een verplichte reden.
- **Leeg is niet 0 (besloten 10 december 2026):** een leeg veld is *niet aangeleverd* en telt nooit als 0. Bij een vraag met soorten vult de entiteit elke soort in; voor een soort die zij niet gebruikt vult zij expliciet 0 in. Een expliciete 0 is een geldig antwoord, eventueel met een korte toelichting. Een vraag met een lege soort is niet beantwoord en blokkeert *Validated* en indienen. Een totaal zonder aangeleverde regels toont een streepje (–), geen 0.
- **Eén statusmodel (besloten 10 december 2026):** een entiteit doorloopt per periode *Draft → Validated → Submitted → Reviewed → Approved*. *Validated* betekent: alle vragen beantwoord en alle scope 3-bedragen aangeleverd, nog niet ingediend. Elk scherm toont deze status met dezelfde badge en kleur.
- Waar bewijs verplicht is, kan een antwoord niet worden ingediend zonder bijlage (behalve bij 'not applicable').
- Entiteitsinvullers vullen in; de entiteitsmanager dient in als alles beantwoord is. Daarna geldt de vergrendeling uit sectie 4.
- **Indienen per thema (plan akkoord opdrachtgever 12 december 2026, step 32):** het thema van een vraag is het topic van de ESRS-disclosure, zoals in het invulraster (E1, E3, S1, ...). De entiteitsmanager dient elk thema apart in, zodra alle vragen van dat thema en van het profiel compleet zijn (met bewijs). Een ingediend thema is vergrendeld; de andere thema's blijven open. Het profiel (locaties en NACE-code) wordt door alle thema's gebruikt en is vergrendeld zolang er één thema is ingediend. Alleen de groepsadmin heropent een thema, met reden in de audit trail; een knop "alles heropenen" is er niet. De entiteit is *Submitted* als alle thema's zijn ingediend; het invulscherm en de entiteitspagina tonen per thema de status. Bestaande indieningen zijn bij de overstap voor elk thema van de uitvraag ingediend gebleven.
- **Startpagina van de entiteit (plan akkoord opdrachtgever 12 december 2026, step 33):** per thema een blok met voortgang (aantal vragen klaar, aantal keer bewijs ontbreekt), status, knop *Continue* naar het raster en indienen of heropenen. Bovenaan één regel met de volgende stap en de deadline met het aantal dagen dat rest of te laat is. De losse vragen staan per thema ingeklapt.
- **Verantwoordelijke en vragenlijst (plan akkoord opdrachtgever 12 december 2026, step 35):** er is één gebruiker per entiteit; er worden geen vragen aan andere gebruikers toegewezen. Die gebruiker kan per vraag de naam van een interne verantwoordelijke invullen (vrije tekst, geen account, in de audit trail). Met *Download questions (Excel)* krijgt hij per thema een tabblad met alle rijen van het raster in dezelfde volgorde: vraag, locatie, soort, eenheid, verantwoordelijke, toelichting en de kolommen waarde, tekst, label en reden. Zo deelt hij de lijst intern en plakt hij de antwoorden daarna terug in het raster. De export volgt de rechten en staat in de audit trail.
- Na heropenen en opnieuw goedkeuren van de DMA kan de groepsadmin de uitvraag bijwerken. Nieuwe vragen komen erbij; vragen die niet meer nodig zijn blijven met antwoorden bewaard en worden gemarkeerd.
- De groep ziet per entiteit de voortgang. De uitvraag heeft een deadline die in de tool zichtbaar is. Herinneringen per e-mail vallen buiten deze stap.
- **Voortgangsmatrix (plan akkoord opdrachtgever 12 december 2026, step 36):** op de pagina van de datauitvraag ziet de groep één tabel: entiteiten als rijen, thema's en de scope 3-bedragen als kolommen. Per cel: *Submitted*, *Complete* of het aantal open vragen, met een link naar het raster van die entiteit en dat thema; een streepje als het thema niet voor de entiteit geldt. Daarnaast de status van de entiteit en het aantal keer dat bewijs ontbreekt. Eén filter: sub-consolidatie (inclusief alles eronder). Bovenaan het aantal dagen tot de deadline. Zo eenvoudig mogelijk (wens opdrachtgever).
- Eerste vragenset (10 vragen): profiel (locaties met type en land; NACE-code per locatie) en energie en emissiebronnen (elektriciteit, garanties van oorsprong, aardgas, overige brandstof en warmte of stoom en eigen opwek per locatie; brandstof wagenpark en bijgevuld koudemiddel per entiteit).
- Het tijdelijke tekstveld 'Notes' uit step 02 vervalt.
- **Vraagsleutels (besloten 10 december 2026, step 21):** een vraag van een topic heet `<topic>_<nummer>`, in lijn met de simplified ESRS, zodat een sleutel nooit op een topic lijkt. De energievragen E1 tot en met E9 heten vanaf vragencatalogus v3 E1_1 tot en met E1_9; vragen van E2 tot en met E5 worden E2_1, E3_1 enzovoort. Profielvragen P1 en P2 houden hun sleutel. v3 vraagt hetzelfde als v2; elke lopende uitvraag gaat over naar v3 en antwoorden blijven staan. Oude rekenruns en goedkeuringen houden de oude sleutels.

### 5.4 Review en goedkeuring

*Akkoord opdrachtgever, 9 december 2026 (step 07).*

- **In review:** een entiteit is in review zodra alle thema's (5.3) en de scope 3-bedragen zijn ingediend. Opmerkingen kunnen al bij een ingediend thema.
- **Opmerkingen:** de groepsreviewer en de groepsadmin plaatsen opmerkingen bij een antwoord, een scope 3-bedrag, een resultaatregel of de entiteit als geheel. De entiteitsmanager en de entiteitsinvuller van die entiteit reageren, ook als de data vergrendeld is. Alleen groepsreviewer en groepsadmin sluiten of heropenen een opmerking. De auditor leest alles en schrijft niets. Een andere entiteit ziet de opmerkingen nooit. Opmerkingen, reacties en statuswijzigingen zijn niet te wijzigen of te verwijderen. Geen opmerkingen bij de DMA: die vult en keurt de groepsadmin zelf.
- **Reviewed:** alleen de groepsadmin markeert een entiteit als *reviewed*, en alleen als alle thema's en scope 3 zijn ingediend en er geen open opmerkingen zijn. Heropent de groepsadmin een thema of scope 3, dan gaat de entiteit automatisch terug naar *in review*.
- **Heropenen:** blijft alleen bij de groepsadmin, met reden ("dicht is dicht"). De reviewer kan niet heropenen.
- **Goedkeuring van de periode:** de groepsadmin keurt goed (er is één groepsadmin). Voorwaarden: alle actieve entiteiten *reviewed*, geen open opmerkingen, en een rekenrun die na de laatste indiening van E1 of scope 3 is gestart. De goedkeuring legt die run en de totalen per scope en per entiteit vast.
- **Vergrendeling:** zolang de periode is goedgekeurd, kan niemand een entiteit heropenen, *reviewed* terugzetten of de status van een scope 3-categorie wijzigen. De groepsadmin kan de goedkeuring intrekken, met reden; de ingetrokken goedkeuring blijft als historie bewaard. Een nieuwe rekenrun na goedkeuring mag, maar is niet de goedgekeurde run; de schermen tonen welke run is goedgekeurd.
- **Datakwaliteit (plan akkoord opdrachtgever 12 december 2026, step 37):** de groep ziet onder Review per entiteit en per thema het aantal antwoorden en het aandeel *measured*, *estimated* en *not applicable*, en per entiteit het aandeel van scope 3 (in t CO₂e, uit de laatste rekenrun) dat spend-based is. Alleen tellingen in code, exacte decimalen, half naar boven afgerond op 0,1 %. Geen oordeel of drempel. Entiteiten zien deze pagina niet.
- **Niet in deze fase:** e-mailmeldingen, AI-signalering van opvallende waarden, export.

### 5.5 E1-verslaglegging door de groep

*Akkoord opdrachtgever, 10 december 2026 (step 08, inclusief de antwoorden op de vijf open vragen).*

- **Onderdelen** (nummering van Gedelegeerde Verordening (EU) 2026/1563): E1-1 transitieplan, E1-2 klimaatrisico's en scenarioanalyse, E1-3 weerbaarheid, E1-4 policies (ESRS 2 GDR-P), E1-5 actions (ESRS 2 GDR-A en E1 par. 22), E1-6 targets (ESRS 2 GDR-T en E1 par. 24). E1-7 tot en met E1-11 vallen buiten deze stap.
- **Bron:** de paragraafteksten komen letterlijk uit de officiële verordening (PDF in de projectbestanden); de datapunt-ID's, datatypes en phase-ins uit de EFRAG-lijst van datapunten (versie 28 augustus 2026, niet-officieel). Beide staan in `reference/esrs-e1-gdr-2026-1563.json` met hun sha256. De tool verzint geen datapunten of regelgevende tekst.
- **Wie:** alleen de groepsadmin vult in, keurt goed en heropent (met reden). De groepsreviewer en de auditor lezen. Entiteiten zien niets van dit deel en krijgen geen extra vragen. Geen opmerkingen van de reviewer bij E1-teksten.
- **Voorwaarde:** de DMA van de periode is goedgekeurd en E1 is materieel. Wordt de DMA heropend, dan blijft het E1-deel bewaard maar kan het niet worden gewijzigd of goedgekeurd.
- **Startvragen:** wel of geen transitieplan (par. 12 of 13), CapEx in kolen, olie of gas (alleen bij een plan) en wel of geen scenarioanalyse (par. 17). De antwoorden bepalen welke datapunten gelden.
- **Antwoorden:** tekst, bedrag in EUR (exact decimaal), jaar of ja/nee per datapunt; of *not applicable* met verplichte reden. E1-1 par. 12 b per brandstof (kolen, olie, gas); E1-3 par. 19 c per tijdshorizon. Elke materiële klimaatrisico-IRO uit de DMA krijgt *physical* of *transition* (par. 15).
- **Policies, actions, targets:** lijsten met de velden uit GDR-P, GDR-A en GDR-T, gekoppeld aan E1-sub-topics en -IRO's uit de goedgekeurde DMA en aan elkaar. Geen policies, actions of targets: verplichte toelichting (ESRS 2 par. 39 en 52). Mitigation actions hebben een decarbonisation lever; bereikte en verwachte reducties zijn een schatting van de groep. Een GHG-target dekt scope 1, 2 en/of 3; bij scope 2 kiest de groep de methode; een gecombineerd target heeft een aandeel per scope dat optelt tot 100; een absoluut GHG-target is in t CO2e; een intensiteitstarget heeft een noemer die de groep zelf invult.
- **Rekenwerk (deterministisch):** de huidige uitstoot van een absoluut GHG-target komt uit de goedgekeurde rekenrun van de periode (sectie 5.4). Reductie = (basis − huidig) / basis × 100 en voortgang = (basis − huidig) / (basis − doel) × 100, half naar boven afgerond op 0,1. Er is nog geen basisjaar; de groepsadmin kan de goedgekeurde cijfers van de periode met één knop als basisjaar gebruiken. De tool neemt dan de waarde over; niemand typt het getal.
- **Phase-in:** wordt per datapunt getoond als informatie. De groepsadmin kiest welke phase-in-kolom geldt (wave-one groot, wave-one overig of *other undertakings*); dan toont de tool alleen die kolom. Eerste verslagjaar is boekjaar 2027. De groep valt onder wave two, dus *other undertakings* (ESRS 1 par. 127; besluit opdrachtgever 10 december 2026).
- **Goedkeuring:** alleen als alle geldende datapunten zijn ingevuld of *not applicable* met reden, alle klimaatrisico's geclassificeerd zijn, er policies, actions en targets zijn of een toelichting, elke policy gekoppeld is en elk target een doelwaarde en (bij GHG) de drie verklaringen uit par. 24 c heeft. De goedkeuring legt de volledige inhoud en de hash van het referentiebestand vast. Daarna is alles vergrendeld tot heropenen met reden. Elke wijziging staat in de audit trail.
- **Niet in deze stap:** AI-concepttekst, export, E1-7 tot en met E1-11.

### 5.6 ESRS-datapunten en phase-in

*Akkoord opdrachtgever, 10 december 2026 (step 12).*

- **Datapuntencatalogus:** de tool kent alle datapunten van ESRS 2, E1 tot en met E5, S1 tot en met S4 en G1 (359 datapunten). ID, naam, datatype en phase-in komen uit de EFRAG-datapuntenlijst (28 augustus 2026, niet officieel); de tekst van de paragraaf komt letterlijk uit Gedelegeerde Verordening (EU) 2026/1563. Het bestand staat in `reference/` en wordt gebouwd met een script; als een datapunt geen paragraaftekst heeft, stopt de bouw.
- **Overzicht:** per topic en disclosure requirement ziet de groep elk datapunt, waar de tool het vraagt of berekent ("Group disclosures", "Calculated" of "Not yet in the tool") en de phase-in per kolom. De pagina staat in het menu onder ESRS 2 (BP-2), omdat BP-2 over het gebruik van phase-ins gaat.
- **Phase-in van de groep (besluit opdrachtgever 11 december 2026, step 29):** de groepsadmin kiest per verslagperiode op de BP-2-pagina welke phase-in-kolom voor de groep geldt (*wave-one, large*, *wave-one, other* of *other undertakings*; ESRS 1 par. 125 tot en met 127). De keuze staat in de audit trail en vervangt de keuze per topic. De tool toont daarna alleen de phase-in van die kolom. Zonder keuze kan niets worden uitgezet. Een eerder uitgezet datapunt zonder phase-in in de gekozen kolom blijft staan, krijgt een waarschuwing en blokkeert de goedkeuring van het topic tot het weer wordt gerapporteerd; de tool verwijdert niets zelf. Of het boekjaar nog binnen de phase-in valt (bijvoorbeeld *first two FY of reporting*), controleert de tool nog niet.
- **Phase-in uitzetten:** alleen de groepsadmin kan een datapunt met een phase-in in de kolom van de groep voor een verslagperiode uitzetten, met verplichte reden. Aanzetten kan ook. Elke wijziging staat in de audit trail; niets wordt verwijderd. Een uitgezet datapunt wordt niet gevraagd voor volledigheid en staat in het goedkeuringsrecord. Na goedkeuring van het topic of van de periode kan de keuze niet meer wijzigen.
- **Groepsantwoorden (step 13):** datapunten zonder eigen scherm vult de groepsadmin in op de pagina *Other E1 disclosures (E1-8 to E1-11)*: E1-8 percentage scope 1 onder EU ETS, E1-9, E1-10 en E1-11. Per datapunt een waarde in een vaste eenheid (exact decimaal; %, EUR, t CO₂e), een tekst of beide, of *not applicable* met reden; bedragen met een verplichte uitsplitsing naar tijdshorizon worden per korte, middellange en lange termijn gevraagd. Alles of niets opslaan, audit trail per wijziging. Deze antwoorden zijn nodig voor de goedkeuring van E1 (tenzij uitgezet via phase-in), staan in het goedkeuringsrecord en zijn daarna vergrendeld. De doelwaarden van E1-6 per scope en als intensiteit volgen uit het targetscherm (metriek, scopes, scope 2-methode en waarden).
- **E1-7 energiemix (besloten 10 december 2026):** ingekochte stroom met garanties van oorsprong telt als hernieuwbaar; de rest volgt de samenstelling (hernieuwbaar, nucleair, fossiel) van de AIB-restmix van het land. Nederland heeft geen AIB-restmix: TODO tot er een goedgekeurde bron is.
  - *Uitwerking (step 14):* aardgas telt als *natural gas*, LPG, diesel, benzine en stookolie als *crude oil and petroleum products*, beide fossiel; eigen opwek is hernieuwbaar en *renewable energy production*. Het fossiele deel van ingekochte stroom is ook *purchased … from fossil sources*. Zonder bron wordt niets gesplitst: stroom uit een land zonder AIB-restmix (NL), stroom op een locatie met een eigen leveranciersfactor (E9), ingekochte warmte of stoom, overige brandstof en regels zonder energiewaarde staan als open regel bij de energiemix (wel in het totaal). Steenkool (E1-7_05), overige fossiele bronnen (E1-7_08) en niet-hernieuwbare productie (E1-7_10) vraagt de tool niet: TODO. De samenstelling komt uit Tabel 2 van het AIB-bestand in `reference/`; elke rij moet optellen tot 100 %.
- **Groepsdisclosures per topic (besloten 10 december 2026, step 22):** policies (GDR-P), actions (GDR-A) en targets (GDR-T) werken voor elk materieel topic van E1 tot en met E5 op dezelfde schermen, per topic met eigen start, vergrendeling, goedkeuring en heropenen door de groepsadmin. De DR-code en paragraaf per topic komen uit de catalogus (bijvoorbeeld E3-1, E4-2, E5-1). Klimaatvelden (mitigation of adaptation, decarbonisation lever, GHG-reducties, GHG-target; E1 par. 22 en 24) gelden alleen voor E1. Een materieel topic van E2 tot en met E5 krijgt in zijn menublok een link naar zijn disclosures, boven de datapunten.
- **Gecombineerde soorten (step 22):** een vraag kan soorten geven als combinatie van assen (bijvoorbeeld hazardousness × verwerking, 2 × 7 cellen; gender × contract). Elke combinatie is een eigen cel en moet expliciet worden ingevuld; 0 mag.
- **Volgende stappen:** E1-gaten (doelwaarden per scope en intensiteit in E1-6, E1-7 en E1-8 per datapunt, E1-9 tot en met E1-11), daarna E2–E5, S1–S4 en G1. Kwantitatieve, optelbare datapunten vult de entiteit in (raster per topic), beschrijvingen, policies, actions en targets de groep. Alleen materiële topics verschijnen.

### 5.7 Getalnotatie, plakken vanuit Excel en data-export

*Akkoord opdrachtgever, 10 december 2026. Werkwijze naar voorbeeld van gangbare consolidatiepakketten; geen koppeling met een specifiek pakket.*

- **Getalnotatie per gebruiker:** elke gebruiker kiest in het accountmenu *1.234,56* (standaard) of *1,234.56*. De keuze geldt voor alle schermen, voor invoer, voor plakken en voor de export. Een getal dat niet in de gekozen notatie past, geeft een foutmelding; de tool gokt niet. Intern rekent de tool altijd met exacte decimalen zonder notatie. De keuze staat in de audit trail.
- **Plakken vanuit Excel (step 15):** in het invoerraster plakt een gebruiker een blok cellen uit Excel vanaf de cel waar de cursor staat, rij voor rij en kolom voor kolom. Er wordt niets opgeslagen tot de gebruiker op *Save* klikt; de server controleert alles en slaat alles of niets op, met de audit trail per wijziging. Navigeren gaat als in een spreadsheet: pijltjestoetsen, Tab, Enter (omlaag) en Shift+Enter (omhoog); Enter verstuurt het formulier nooit. *Save* en *Calculate* staan ook in de opdrachtbalk bovenaan, zodat ze altijd zichtbaar zijn.
- **Hulp in het raster (step 33):** het raster waarschuwt bij weggaan met niet-opgeslagen wijzigingen, heeft een filter *Show only open rows*, telt de open rijen per blok en springt na een mislukte *Save* naar de eerste rij met een fout. Met het filter aan slaan plakken en de pijltjestoetsen verborgen rijen over.
- **Dimensies (step 16):** elke waarde in de tool heeft 8 vaste dimensies: *Entity*, *Parent* (consolidatie-eenheid), *Period*, *Scenario* (*Actual*), *Datapoint*, *Site*, *Unit* en *Origin* (*measured*, *calculated*, *estimated*). Daarnaast zijn er 8 vrije dimensies (*UD1*–*UD8*), vastgelegd in de tool op basis van de uitsplitsingen in de datapuntenlijst; de groepsadmin wijzigt ze niet (besluit opdrachtgever, 10 december 2026). Indeling: UD1 *Gender / Energy carrier*, UD2 *Worker type / Pollutant / hazard class* (de stoffen zijn de lijst van de groep, step 30a; de SVHC-gevarenklassen *svhc01* tot en met *svhc09* uit het bestand van de opdrachtgever, step 30b) (combinaties die nooit samen voorkomen, delen een dimensie), UD3 *Time horizon*, UD4 *GHG category* (scope 1, scope 2 location/market-based, scope 3 categorie 1–15), UD5 *Consolidation scope* (consolidated group, other; verplicht bij E1-8), UD6 *Material* (key material, key product; de leden zijn de lijst die de groepsadmin maakt, besluit opdrachtgever 11 december 2026, step 24b), UD7 *Waste treatment* (de zeven verwerkingen uit E5-5, step 24), UD8 *Supplier category* (de leden zijn de lijst met leverancierscategorieën die de groepsadmin maakt, G1-6, step 28a; besluit opdrachtgever 11 december 2026). UD6 en UD8 zijn de enige vrije dimensies die de groep vult. UD2 heeft sinds step 24 de leden *hazardous* en *non-hazardous* (afval). Sinds step 27 ook *permanent* en *temporary* (contract, S1-5), sinds step 27b *employee*, *non_employee* en *other_worker* (soort werker, S1-13), sinds step 28b *political_party*, *elected_representative* en *intermediary* (soort ontvanger van een politieke bijdrage, G1-5). *GHG type* (optioneel in E1-8) valt af: de factoren geven alleen CO₂e. Elke dimensie heeft een vaste lijst waarden; een lege dimensie heet *None*.
- **Feitenlaag (step 16):** alle opgeslagen waarden van een periode zijn als feitenrijen op te vragen (invoer, scope 3-bedragen, rekenresultaten, energiemix, groepsantwoorden), met de vaste dimensies en UD1–UD8. De koppeling van elke vraag naar een EFRAG-datapunt staat op één plek in de code en wordt getest tegen de catalogus. De E1-7-totaal komt alleen uit de energieregels; de energiemix levert alleen de uitsplitsing, zodat niets dubbel telt.
- **Export (step 16/17):** knop *Download CSV* op de schermen met antwoorden, rekenresultaten, energiemix, groepsantwoorden en audit trail. Eén rij per waarde met steeds dezelfde kolommen: de 8 vaste dimensies, UD1–UD8, *Amount*, *Text*, *Reference*, *Method*, *Emission factor* (met versie), *Entered by*, *Entered at*. Rij 1 bevat de kolomnamen, rij 2 een korte omschrijving per kolom (wens opdrachtgever, 10 december 2026). Getallen in de notatie van de gebruiker; scheidingsteken puntkomma bij *1.234,56* en komma bij *1,234.56*. Elke export staat in de audit trail. De export volgt de rechten: een entiteit krijgt alleen eigen data.
- **Vaste unieke nummering:** elke rij draagt het officiële EFRAG-ID van het datapunt (bijvoorbeeld `ESRS26_E1-7_04`) en de vindplaats in de verordening (bijvoorbeeld `ESRS E1 §26(c)`), uit de catalogus in `reference/`. Invoerregels die bijdragen aan een berekend datapunt houden een eigen vast regelnummer en verwijzen naar dat datapunt.
- **Excel-export (plan akkoord opdrachtgever 12 december 2026, step 38):** naast de CSV een knop *Download Excel* op de groepsoverzichten (emissies, water, afval, materialen, vervuiling, personeel, bedrijfsgedrag, datauitvraag, datakwaliteit) en op de resultaten van een entiteit. Het bestand heeft: (1) een tabblad *Facts* met dezelfde rijen en kolommen als de CSV; (2) per thema een breed tabblad met groep, sub-consolidaties en entiteiten als rijen (in de volgorde van de boom) en per datapunt met dimensies en eenheid een kolom; de rijen van groep en sub-consolidatie tellen alleen optelbare waarden op (invoer, emissies, energie, energiemix, water, gewicht key materials), geen percentages, ratio's of gemiddelden; (3) bij de groep een tabblad datakwaliteit (5.4). Filters: thema en sub-consolidatie. De export volgt de rechten (een entiteit krijgt alleen eigen data, zonder groepsrijen) en staat in de audit trail. Bibliotheek: openpyxl (akkoord opdrachtgever).

### 5.8 E2 tot en met E5

*Plan akkoord opdrachtgever, 10 december 2026, met de voorstellen bij de open vragen. Volgorde: E3, E5, E2, E4. E4 mag de groep in de eerste twee boekjaren weglaten (ESRS 1 par. 127 a).*

**E2 Vervuiling, stoffen en microplastics (step 30a)**
- **Referentie:** de lijst met stoffen uit Annex II van Verordening (EU) 2024/1244 (IEPR) komt uit het Excel-bestand van de opdrachtgever (11 december 2026), ongewijzigd in `reference/` met een JSON-afleiding. Het bestand zegt zelf dat het nog niet is gecontroleerd tegen de officiële tekst (status *draft_unverified*); de tool toont dat overal waar de lijst gebruikt wordt. De tool gebruikt alleen naam, CAS-nummer en de media (lucht, water, bodem = kolom *Land*), niet de drempelwaarden. Externe koppelingen naar EUR-Lex en ECHA worden niet gebruikt (wens opdrachtgever).
- **Lijst (groep):** de groepsadmin kiest in de E2-sectie per medium de materiële stoffen uit Annex II, of voegt een eigen stof toe die de groep meet (AR 2). Alleen voor een medium waarvan het sub-topic (E2.1 lucht, E2.2 water, E2.3 bodem) materieel is. Elke wijziging in de audit trail; een stof waarvoor al een waarde is ingevuld kan niet worden verwijderd. E2 kan pas worden goedgekeurd als elk materieel medium minstens één stof heeft. Na goedkeuring vergrendeld.
- **Entiteit (raster *Fill in (E2)*):** per locatie de hoeveelheid van elke gekozen stof in kg, inclusief incidenten (E2_1, par. 15). Lozing naar een externe zuivering telt niet mee (AR 3, waardeketen); de toelichting zegt dat. Per entiteit primary microplastics gemaakt of gebruikt in producten en direct vrijgekomen, in kg (E2_2, par. 16), als E2.5 materieel is. Zolang de lijst leeg is, wacht de vraag met uitleg.
- **Berekening (code, exacte decimalen, niet opgeslagen):** som per stof en per microplastics-soort voor entiteit en groep (100% per dochter).
- **Export:** elke waarde als feit op E2-4_01, _02 of _03 (naar het medium van de stof) met UD2 = de stof; microplastics op E2-4_04 en E2-4_05.
- **SoC en SVHC (E2-5, step 30b):** de groepsadmin beantwoordt in de E2-sectie drie startvragen, alleen als sub-topic E2.4 materieel is: maakt, formuleert of importeert de groep stoffen (par. 18), gebruikt de groep SVHC in productie of diensten (par. 19), koopt of verkoopt de groep componenten of artikelen met SVHC boven 0,1% (par. 20). Bij *ja* op de eerste krijgen de entiteiten E2_3 (SoC ingekocht, gemaakt, op de markt gebracht, direct vrijgekomen, kg) en E2_4 (dezelfde vier voor SVHC per belangrijkste gevarenklasse, kg); bij *ja* op de tweede E2_5 (SVHC gebruikt en direct vrijgekomen per gevarenklasse, kg). Bij *ja* op de derde schrijft de groep de namen van de SVHC (E2-5_11, E2-5_12). Elke stof telt één keer, onder de belangrijkste gevarenklasse, zodat het totaal niet dubbel telt. De gevarenklassen (REACH art. 57) komen uit het Excel-bestand van de opdrachtgever (11 december 2026, *draft_unverified*); de tool toont dat.
- **Berekening en export (SoC/SVHC):** som per soort en per gevarenklasse, en het SVHC-totaal over de klassen (code, exacte decimalen). Feiten op E2-5_01 tot en met E2-5_10, met UD2 = de gevarenklasse bij SVHC. De phase-in van E2-5 werkt zoals in 5.6.

**E3 Water (step 23)**
- **Entiteit (raster *Fill in (E3)*):** per locatie water onttrokken (E3_1, met bewijs), geloosd (E3_2), gerecycled en hergebruikt (E3_3) en opgeslagen (E3_4), in m³ (E3 AR 5). Alleen als E3.1 materieel is en voor de entiteit geldt. Leeg is niet aangeleverd; 0 moet expliciet.
- **Berekening (code, exacte decimalen, niet opgeslagen):** waterverbruik = onttrekking − lozing per locatie (AR 4; altijd berekend, niet direct gemeten). Een locatie met lozing boven onttrekking, of zonder een van beide, krijgt geen verbruik en staat in een lijst. Verbruik in gebieden met waterstress = verbruik van de gemarkeerde locaties. Totalen per entiteit, sub-consolidatie en groep (100% per dochter).
- **Waterstress:** de groepsadmin markeert elke actieve locatie als wel of niet in een gebied met waterstress, met een onderbouwing (bijvoorbeeld WRI Aqueduct, de indicatoren uit AR 2). De tool haalt zelf geen kaartdata op. E3 kan pas worden goedgekeurd als elke locatie gemarkeerd is; de markeringen staan in het goedkeuringsrecord en in de audit trail.
- **Groep:** E3-1_01 als ja/nee, E3-2_01 als vinkje per action (alleen E3), policies, actions en targets zoals in 5.6.
- **Export:** E3-4_03 tot en met E3-4_06 uit de antwoorden, E3-4_01 en E3-4_02 berekend per locatie.
- **Indienen per thema:** sinds step 32 (zie 5.3) dient een entiteit de watervragen apart in.

**E5 Circulaire economie, afval (step 24)**
- **Entiteit (raster *Fill in (E5)*):** afval uit de eigen bedrijfsvoering (E5_1, met bewijs: het jaaroverzicht van de afvalverwerker) in ton, per entiteit, in 14 cellen: *hazardous* of *non-hazardous* × *preparation for reuse*, *recycling*, *other recovery*, *incineration*, *landfill*, *other disposal* of *destination unknown* (E5 par. 16). Bij *other recovery* is een korte omschrijving verplicht. Gewicht zoals het afval de locatie verliet. Alleen afval naar partijen buiten de groep. Radioactief afval (E5_2) in kg, per entiteit (par. 17). Alleen als E5.3 materieel is. Leeg is niet aangeleverd; 0 moet expliciet.
- **Berekening (code, exacte decimalen, niet opgeslagen):** totaal = som van de cellen (par. 16 b). Aandeel *diverted from disposal* (preparation for reuse, recycling, other recovery), *directed to disposal* (incineration, landfill, other disposal) en *destination unknown* als percentage van het totaal, met uitsplitsing naar hazardous / non-hazardous en naar verwerking (par. 16 c tot en met e). Elk percentage wordt apart half naar boven afgerond op 0,1, dus de som kan 99,9 of 100,1 zijn. Geen percentage bij een totaal van 0 of zonder aangeleverde cellen. Een entiteit die niet alle 14 cellen heeft ingevuld staat in een lijst. Totalen per entiteit, sub-consolidatie en groep (100% per dochter).
- **Groep:** E5-1 begint met een ja/nee-startvraag (past de groep circulaire principes of eco-design toe in de key products?); alleen bij ja volgt E5-1_01 als tekst (opdrachtgever, 11 december 2026). E5-5_05 (beschrijving van de afvalstromen) als tekst; policies, actions en targets zoals in 5.6.
- **Export:** elke afvalcel als feit op E5-5_06 met UD2 (hazardousness) en UD7 (waste treatment); E5_2 op E5-5_10; de percentages per entiteit berekend op E5-5_07 tot en met E5-5_09, ook per UD2 en per UD7.

**E5 Circulaire economie, key materials (step 24b)**
- **Lijst (groep):** de groepsadmin maakt in de E5-sectie de lijst met key materials: naam, korte omschrijving en de critical of strategic raw materials die erin zitten (E5 par. 13 a). Besluit opdrachtgever, 11 december 2026: de groepsadmin maakt deze lijst; dit is de enige vrije dimensie die de groep vult (UD6). Elke wijziging staat in de audit trail. Een key material waarvoor al een gewicht is ingevuld, kan niet worden verwijderd. Als E5.1 materieel is, kan E5 pas worden goedgekeurd met minstens één key material. Na goedkeuring is de lijst vergrendeld.
- **Entiteit (raster *Fill in (E5)*):** per key material het totaalgewicht en het deel secundair materiaal, in ton (E5_3, par. 13 c en d). Alleen als E5.1 materieel is. Zolang de lijst leeg is, staat de vraag open met de uitleg dat de groep eerst de lijst maakt.
- **Berekening (code, exacte decimalen, niet opgeslagen):** totaal van alle key materials (13 b), per key material het gewicht en het aandeel in het totaal (13 c), en het secundaire gewicht met het aandeel per key material en voor alles samen (13 d). Half naar boven afgerond op 0,1. Meer secundair dan totaal staat in een lijst.
- **Export:** de gewichten op E5-4_03 (totaal) en E5-4_04 (secundair) met UD6 = key material; E5-4_02 per entiteit berekend; elk key material als tekst op E5-4_01 bij de groep.

**E5 Circulaire economie, key products (step 24c)**
- **Lijst (groep):** de groepsadmin maakt in de E5-sectie de lijst met key products: naam, verwachte levensduur (E5-5_01) en repareerbaarheid (E5-5_02) als tekst, het gewicht van één product en het deel dat ontworpen is om te recyclen, en hetzelfde voor de verpakking (beide leeg als er geen verpakking is), in kg. Elke wijziging staat in de audit trail; na goedkeuring vergrendeld. Als E5.2 materieel is, kan E5 pas worden goedgekeurd met minstens één key product.
- **Berekening (code, exacte decimalen, niet opgeslagen):** designed recyclability rate = recyclebaar gewicht / gewicht × 100, half naar boven afgerond op 0,1, voor het product (E5-5_03) en de verpakking (E5-5_04). Een recyclebaar deel boven het gewicht wordt geweigerd.
- **Export:** per key product bij de groep, met UD6 = key product: de twee teksten en de twee percentages.

**E4 Biodiversiteit (step 31)**
- **Alleen de groep, geen raster voor entiteiten.** De groep mag het hele topic in de eerste twee boekjaren weglaten via de phase-in (5.6); de opdrachtgever koos ervoor E4 nu al te bouwen (11 december 2026).
- **Startvragen:** heeft de groep een transitieplan voor biodiversiteit (par. 11)? Bij *ja* de tekst E4-1_01. Gebruikt de groep biodiversity offsets (par. 15 en 17)? Bij *ja* E4-3_01 in vijf delen (doel, financiële effecten als bedrag in EUR, oppervlak, soort, kwaliteitscriteria en standaarden) en E4-4_01.
- **Teksten:** E4-2_01 en E4-2_02 (par. 13). Policies, actions en targets zoals in 5.6.
- **Locaties (par. 19):** de groepsadmin koppelt een actieve locatie uit de profielen van de entiteiten aan een materiële E4-IRO in de eigen operaties uit de goedgekeurde DMA (E4-5_01). Ligt de locatie in of bij een biodiversity-sensitive area, dan zijn naam en type van het gebied (E4-5_02) en de activiteit (E4-5_03) verplicht; anders blijven ze leeg. Eén koppeling per locatie en IRO. E4 kan pas worden goedgekeurd als er een locatie is wanneer er materiële E4-IRO's in de eigen operaties zijn (tenzij E4-5_01 via de phase-in is weggelaten).
- **Metrics (par. 20):** de groepsadmin legt eigen metrics vast volgens GDR-M: naam, eenheid, waarde (exact decimaal, in de notatie van de gebruiker) en methode. De tool rekent niets uit.
- **Audit, vergrendeling en export:** elke wijziging in de audit trail; de lijsten staan in het goedkeuringsrecord en zijn na goedkeuring vergrendeld. Feiten bij de groep: E4-5_01 met de locatie (*Site*), E4-5_02 en _03 als tekst, E4-5_04 met de eenheid van de groep.

### 5.9 S1 tot en met S4

*Plan akkoord opdrachtgever, 10 december 2026 ("Plan S1 tot en met S4", met 14 besluiten). Volgorde: S1 in twee delen, daarna S2, S3, S4. S2 tot en met S4 worden nu gebouwd; de groep kan ze per periode uitzetten via de phase-in (ESRS 1 par. 127 a).*

- **Alleen tellingen (sectie 8):** entiteiten vullen aantallen mensen, uren en gevallen per entiteit in, nooit gegevens van een persoon. De tool telt eerst op (per entiteit, sub-consolidatie en groep) en deelt daarna, zodat elk percentage gewogen is naar het aantal werknemers.
- **Land:** elke entiteit is standaard één land, uit de entiteitsgegevens (besluit opdrachtgever, 10 december 2026). Geen uitvraag per locatie en geen nieuwe dimensie voor land.
- **Headcount:** de tool vraagt headcount op de laatste dag van de periode. Waar de ESRS de keuze laat (S1-5 par. 20 c, S1-6), kiest de tool headcount, zodat één telling overal de noemer is. Alleen voor het verloop is een gemiddelde nodig (AR 11).
- **Bewijs:** nergens verplicht in S1; een bijlage mag. Geen extra afscherming van kleine aantallen: bij de entiteit vult finance S1 in.

**S1 deel 1: S1-1 tot en met S1-7 (step 27)**
- **Entiteit (raster *Fill in (S1)*):** S1_1 werknemers per gender (*male*, *female*, *other*, *not reported*) × contract (*permanent*, *temporary*), 8 cellen; S1_2 non-guaranteed hours employees (al geteld in S1_1); S1_3 permanente werknemers aan het begin van de periode; S1_4 permanente werknemers die vertrokken (eigen keuze, ontslag, pensioen of overlijden); S1_5 non-employees (zelfstandigen en uitzendkrachten, par. 7); S1_6 werknemers onder een cao (elk één keer geteld, AR 14); S1_7 werknemers op locaties met workers' representatives (AR 16). Alles in hele aantallen. S1_1 tot en met S1_5 horen bij elk S1-sub-topic (S1-5 geldt als S1 materieel is, S1 par. 1); S1_6 en S1_7 bij S1.2. S1_5 verschijnt alleen als de groep de startvraag over non-employees met ja beantwoordt (AR 12). Leeg is niet aangeleverd; 0 moet expliciet.
- **Berekening (code, exacte decimalen, niet opgeslagen):** werknemers totaal, per gender en per contract (par. 20 a en c); verloop = vertrokken ÷ ((begin + eind permanent) ÷ 2) × 100 (AR 11, besluit 4); cao-dekking = onder cao ÷ werknemers × 100 (AR 14); dekking workers' representatives = werknemers op locaties met vertegenwoordiging ÷ werknemers × 100 (AR 16); per land de werknemers en beide dekkingen, met de landen met 50 of meer werknemers, maximaal de tien grootste (par. 20 b). Percentages half naar boven afgerond op 0,1. Een verhouding gebruikt alleen entiteiten die teller en noemer hebben gegeven; een teller boven de noemer is een fout in de invoer en telt niet mee. Entiteiten met ontbrekende tellingen en met onmogelijke tellingen staan in een lijst.
- **EER (step 27f):** de lijst met EER-landen komt uit de Excel van de opdrachtgever (`reference/lists/`, 11 december 2026; EU-27, IJsland, Liechtenstein, Noorwegen; sleutel ISO alpha-2), zonder externe koppeling (besluit opdrachtgever). Par. 24 b: ja als een entiteit in een EER-land werknemers onder een cao heeft (S1-7_02), en de cao-dekking per EER-land met significante werkgelegenheid, dat zijn de EER-landen uit par. 20 b (S1-7_03). Par. 24 c: de cao-dekking buiten de EER per regio (S1-7_04). De groepsadmin geeft in de S1-sectie elk land buiten de EER waar de groep een entiteit heeft een regio (vrije tekst, bijvoorbeeld Azië; besluit opdrachtgever 11 december 2026). Landen met dezelfde regio tellen samen. Een land zonder regio blokkeert de goedkeuring van S1 als S1.2 materieel is. Par. 25 a: de dekking door workers' representatives per zo'n EER-land (S1-7_05). Feiten per entiteit: S1-7_03 of S1-7_04 naar het land van de entiteit, S1-7_05 alleen voor EER-landen, S1-7_04 met de regio in de tekst; S1-7_02 als feit van de groep.
- **Groep:** S1-1_01 (tekst) en S1-1_02 (ja/nee voor trafficking, forced labour en child labour), S1-2_01 tot en met _06 (tekst, grievance mechanism ja/nee; _02 en _03 alleen als het van toepassing is), S1-3_01 en _02 (tekst), de startvraag over non-employees, S1-5_07 (alleen bij een verschil met de jaarrekening) en S1-7_06 (European Works Council, ja/nee); policies, actions en targets zoals in 5.6.
- **Export:** elke cel van S1_1 als feit op S1-5_03 (permanent) of S1-5_04 (temporary) met UD1 (gender) en UD2 (contract); S1_2 op S1-5_05; S1_3 en S1_4 op S1-5_06; S1_5 op S1-6_01; S1_6 op S1-7_01; S1_7 op S1-7_05. Per entiteit berekend: S1-5_01 (totaal en per gender), S1-5_06, S1-7_01 en S1-7_05.

**S1 deel 2: S1-8 tot en met S1-16 (step 27b)**
- **Entiteit (raster *Fill in (S1)*, catalogus v8):** S1_8 werknemers onder de adequate-wage-benchmark (alleen als de groep zegt dat niet alle werknemers een adequate wage krijgen, AR 18); S1_9 werknemers met een beperking; S1_10 werknemers met een formele beoordeling van prestaties en loopbaan (AR 22); S1_11 trainingsuren (AR 23); S1_12 mensen gedekt door het arbo-managementsysteem (AR 24); S1_13 dodelijke arbeidsongevallen (employees, non-employees, other workers op de locaties, par. 37 b i); S1_14 overlijden door werkgerelateerde ziekte; S1_15 registreerbare arbeidsongevallen, inclusief dodelijke (AR 26); S1_16 gewerkte uren (schatting mag met label en reden, AR 25); S1_17 gevallen van registreerbare werkgerelateerde ziekte (AR 27); S1_18 verloren dagen in kalenderdagen (AR 28); S1_19 werknemers met recht op familieverlof (AR 30); S1_20 brutoloon (lokale valuta) en betaalde uren per gender (male, female; AR 31–32); S1_21 discriminatie-incidenten (AR 37); S1_22 mensenrechtenincidenten zonder discriminatie (AR 36); S1_23 boetes en schadevergoedingen uit de jaarrekening in lokale valuta (AR 41). Tellingen van mensen, gevallen en dagen zijn hele getallen. De soort *non-employee* bij S1_12, S1_13, S1_15 en S1_16 verschijnt alleen als de groep de startvraag over non-employees met ja beantwoordt (AR 12). Bij S1_9, S1_13, S1_14 en S1_17 mag *not applicable* met reden "legal restriction" (besluit 10).
- **Sub-topics:** S1.1 S1_8, S1_19 en de groepsvragen S1-9, S1-10, S1-15_02; S1.3 S1_12 tot en met S1_18; S1.4 S1_10, S1_11; S1.5 S1_9, S1_20, S1_21, S1_23 en S1-8; S1.6 S1_22, S1_23 (besluit 11).
- **Groep:** S1-8_01 top management per gender (headcount, AR 17); startvraag S1-9_01 "krijgen alle werknemers een adequate wage?" en S1-9_02 benchmarks per land (tekst); S1-10_01 tot en met _04 per land van de entiteiten een ja/nee (ja = werknemers in dat land zijn niet gedekt tegen dit inkomensverlies); S1-15_02 twee bedragen in EUR (hoogste totale beloning, mediaan zonder die persoon). De twee bedragen ziet alleen de groep en de auditor; ze gaan niet de export in, alleen de ratio (besluit 7). De groepsvragen tellen alleen voor goedkeuring als hun sub-topic materieel is.
- **Berekening (code, exacte decimalen, niet opgeslagen):** aandeel van werknemers (S1-9_03 ook per land, S1-11_01, S1-12_01, S1-14_01) = telling ÷ werknemers uit S1_1 × 100; trainingsuren per werknemer (S1-12_02) = uren ÷ werknemers; arbo-dekking (S1-13_01) = gedekt ÷ (werknemers + non-employees) × 100; rate registreerbare ongevallen (S1-13_05) = ongevallen ÷ gewerkte uren × 1 000 000, totaal en per soort; gender pay gap (S1-15_01) = (gemiddeld uurloon man − gemiddeld uurloon vrouw) ÷ gemiddeld uurloon man × 100, uurloon = brutoloon in EUR ÷ betaalde uren (besluit 6); ratio (S1-15_02) = hoogste ÷ mediaan; top management per gender in % (S1-8_02); som van S1-13_02, _03, _04, _06, _07 en S1-16_01 tot en met _03. Eerst optellen, dan delen. Percentages, rates, uren per werknemer en de ratio half naar boven afgerond op 0,1; bedragen op centen. Een figuur gebruikt alleen entiteiten die alle invoer ervan hebben gegeven; een telling boven het geheel is een fout en telt niet mee.
- **Valuta:** lokale valuta wordt EUR met de wisselkoersen van Cornerstone (jaar van de periode), zoals bij scope 3 (6.3): bedrag ÷ koers van de valuta × koers van EUR. Zonder koers geen EUR-waarde; de entiteit staat in de lijst met fouten.
- **Export:** S1_8 op S1-9_03, S1_9 op S1-11_01, S1_10 op S1-12_01, S1_11 op S1-12_02, S1_12 op S1-13_01, S1_13 op S1-13_02, S1_14 op S1-13_03, S1_15 op S1-13_04, S1_16 op S1-13_05, S1_17 op S1-13_06, S1_18 op S1-13_07, S1_19 op S1-14_01, S1_20 op S1-15_01 (UD1 gender), S1_21 tot en met S1_23 op S1-16_01 tot en met _03; UD2 = soort werker (employee, non-employee, other worker). Per entiteit berekend: de aandelen, uren per werknemer, dekking, rates (ook per soort), gender pay gap en boetes in EUR. Groep: S1-8_01 (UD1 gender), S1-8_02 en de ratio S1-15_02.
- **Niet in deze stap:** gedeeltelijke phase-in (alleen het deel non-employees of buiten de EER uitzetten); de groepsadmin zet een heel datapunt uit zoals in 5.6.

**S2 Workers in the value chain (step 27c)**
- **Alleen de groep:** geen vragen voor entiteiten. De groep vult policies, actions en targets in (5.6) en alle andere datapunten van S2 uit de catalogus: S2-1_01 (tekst), S2-1_02 (ja/nee voor trafficking, forced labour en child labour), S2-1_03 supplier code of conduct (ja/nee), S2-2_01 tot en met _06 (tekst; _05 grievance mechanism ja/nee), S2-3_01 tot en met _03 (tekst).
- **Generieke pagina:** de tool leest de datapunten van het topic uit de catalogus. Elk datapunt is tekst, behalve de ja/nee-datapunten die de tool aanwijst. Datapunten die de catalogus *conditional* noemt (S2-2_02, S2-2_03, S2-3_02), zijn optioneel: de groep vult ze in als ze van toepassing zijn.
- **Hele topic weglaten (phase-in, ESRS 1 par. 127 a):** op de ESRS-pagina van S2 kan de groepsadmin met één reden alle datapunten met een phase-in tegelijk uitzetten, en later weer aanzetten. Elk datapunt krijgt een eigen keuze en logregel. Dit kan alleen bij S2, S3 en S4. Zijn de policies, actions of targets (GDR) uitgezet, dan vraagt de goedkeuring daar niet meer naar. Na goedkeuring van het topic kan de keuze niet meer veranderen.

**S3 Affected communities en S4 Consumers and end-users (steps 27d en 27e)**
- Zoals S2: alleen de groep, dezelfde generieke pagina en hetzelfde weglaten van het hele topic.
- **S3:** S3-1_01 en _02 (tekst; _02 over indigenous peoples), S3-2_01 tot en met _07 (tekst; _06 grievance mechanism ja/nee; _02, _03 en _04 conditional, dus optioneel), S3-3_01 tot en met _03 (tekst; _02 optioneel).
- **S4:** S4-1_01 (tekst), S4-2_01 tot en met _05 (tekst; _04 grievance mechanism ja/nee; _02 optioneel), S4-3_01 tot en met _03 (tekst; _02 optioneel).
- Is een datapunt niet van toepassing (bijvoorbeeld geen indigenous peoples), dan kiest de groep *not applicable* met een reden.

### 5.10 G1 Business conduct

*Plan akkoord opdrachtgever, 11 december 2026 ("Plan G1 Business conduct", met de voorstellen bij de 7 open vragen). Twee stappen: 28a (groep) en 28b (entiteit en berekening).*

- **Geen phase-in voor deze groep:** de G1-datapunten hebben in de catalogus alleen een phase-in voor wave-one-ondernemingen vóór boekjaar 2027 (ESRS 1 par. 126 a). ESRS 1 par. 127 noemt G1 niet, dus de groep (other undertakings) kan G1 niet als geheel weglaten.
- **Sub-topics (ESRS 1 Appendix A):** G1.1 corporate culture en anti-corruptie, G1.2 political influence, G1.3 relaties met leveranciers en betaalgedrag. Een vraag (groep of entiteit) telt alleen als zijn sub-topic materieel is.

**Groep (step 28a)**
- **Generieke pagina** (zoals S2, 5.9): G1-1_01 (beleid volgens UNCAC) en G1-1_02 (bescherming klokkenluiders) ja/nee, G1-1_03 tekst (G1.1); G1-2_01 tot en met _04 over leveranciers (G1.3; _02 conditional, dus optioneel; _03 training voor inkoop ja/nee); G1-2_05 tot en met _07 over anti-corruptie (G1.1); G1-5_02 lobby en G1-5_03 bestuurders uit de overheid (G1.2; *not applicable* met reden mag); G1-6_01 beschrijving van de standaard betaaltermijnen (G1.3). Policies, actions en targets zoals in 5.6.
- **Lijst leverancierscategorieën (G1-6_02, G1-6_03):** de groepsadmin maakt in de G1-sectie de lijst met de belangrijkste leverancierscategorieën: naam, standaard betaaltermijn in hele dagen (0 tot en met 365) en, alleen als die anders is, de termijn voor mkb-leveranciers. Elke wijziging staat in de audit trail; na goedkeuring vergrendeld. Als G1.3 materieel is, kan G1 pas worden goedgekeurd met minstens één categorie.

**Entiteit (step 28b, raster *Fill in (G1)*)**
- G1_1 veroordelingen en sancties voor overtreding van anti-corruptiewetten in de periode, één heel getal (AR 5) (G1.1); G1_2 de boetes daarvoor in lokale valuta, zoals in de jaarrekening van de periode (AR 6) (G1.1); G1_3 politieke bijdragen in lokale valuta, financieel en in natura samen, direct en indirect, per soort ontvanger: *political party*, *elected representative or candidate* (AR 7), *intermediary organisation* (AR 8) (G1.2; geen startvraag, 0 moet expliciet); G1_4 facturen van leveranciers betaald in de periode, *all* en *paid within standard terms*, hele aantallen (G1.3); G1_5 lopende rechtszaken over te late betaling op de laatste dag van de periode (G1.3). Leeg is niet aangeleverd; 0 moet expliciet. Bewijs niet verplicht.

**Berekening (step 28b, code, exacte decimalen, niet opgeslagen)**
- Totalen per entiteit, sub-consolidatie en groep (100% per dochter): G1-4_01 = som G1_1; G1-4_02 = som G1_2 in EUR; G1-5_01 = som G1_3 in EUR, totaal, per land (land van de entiteit) en per soort ontvanger; G1-6_05 = som G1_5. Valuta naar EUR zoals in 5.9 (Cornerstone, jaar van de periode, op centen; zonder koers geen EUR-waarde en de entiteit in de lijst met fouten).
- G1-6_04 = som facturen binnen termijn ÷ som alle betaalde facturen × 100, op basis van het aantal facturen (besluit opdrachtgever), half naar boven afgerond op 0,1. Alleen entiteiten met beide tellingen; meer binnen termijn dan alle is een fout en telt niet mee; geen percentage bij een totaal van 0. Die entiteiten staan in een lijst.

**Export:** G1_1 op G1-4_01, G1_2 op G1-4_02, G1_3 op G1-5_01 met UD2 = soort ontvanger, G1_4 op G1-6_04, G1_5 op G1-6_05; per entiteit berekend: boetes en bijdragen in EUR en het percentage. Groep: elke leverancierscategorie op G1-6_02 en G1-6_03 met UD8, de teksten en ja/nee op hun eigen ID.

**Niet in deze stappen:** een entity-specific metric voor late betaling aan mkb (AR 10). **Vervolgstap (step 29, gebouwd):** phase-in uitzetten kan alleen nog in de kolom die voor de groep geldt (5.6).

### 5.11 Vergelijken met de vorige periode

*Plan akkoord opdrachtgever, 12 december 2026 ("Plan vergelijken met vorig jaar", met de vijf voorstellen).*

- **Vorige periode:** de periode van de groep die het laatst eindigt vóór de start van de nieuwe periode.
- **Starten vanuit de vorige periode (step 41):** de groepsadmin kan een nieuwe periode zonder DMA, zonder groepsteksten en zonder phase-in-keuzes één keer vullen vanuit de vorige periode. De tool neemt als concept over: de DMA (drempels, scores, onderbouwing, IRO's, entity-specific topics, *geldt voor*; opnieuw goed te keuren), per topic de groepsteksten, ja/nee-antwoorden, policies, actions, targets (met basis-, tussen- en doelwaarden) en lijsten van de groep (key materials, key products, stoffen, leverancierscategorieën, regio's buiten de EER, waterstressmarkeringen, biodiversiteitslocaties), de phase-in-kolom met de uitgezette datapunten, en de status per scope 3-categorie. De tool neemt geen getallen over het jaar over (antwoorden van entiteiten, scope 3-bedragen, bedragen en aantallen in groepsantwoorden, eigen biodiversiteitsmetrics), geen bewijs, opmerkingen, indieningen, rekenruns of goedkeuringen. De datauitvraag start de groepsadmin zoals in 5.3. Wat niet bij de standaardversie van de nieuwe periode hoort, wordt overgeslagen en gemeld. Elk overgenomen record staat in de audit trail met de bronperiode. De uitgezette phase-ins moet de groepsadmin nakijken: de tool controleert nog niet of een phase-in is verlopen (5.6); het scherm zegt dat.
- **Vergelijken (step 42):** een groepspagina toont per topic, voor de groep, een sub-consolidatie of een entiteit, elk getal uit de feitenlaag (5.7) van deze en de vorige periode, opgeteld per datapunt, eenheid, bron en uitsplitsing, met verschil (huidig − vorig) en verandering in % ((huidig − vorig) ÷ vorig × 100, half naar boven op 0,1). Ontbreekt een kant of is vorig 0, dan toont de tool –, nooit 0. Emissies en energie komen uit de goedgekeurde rekenrun, anders uit de laatste run met het label *not approved*. Lijstleden worden op naam gekoppeld. De tabel is als CSV te downloaden; de download staat in de audit trail. Alleen de groepsadmin, de groepsreviewer en de auditor zien deze pagina.
- **Bij het invullen (step 42):** het invulraster toont per regel het antwoord van de vorige periode, en het scope 3-scherm per uitgavencategorie het totaal van de vorige periode per valuta, alleen lezen; een entiteit ziet alleen haar eigen waarden. De tool vult geen getallen vooraf in.
- De tool signaleert geen grote verschillen; plausibiliteitscontroles blijven buiten scope (sectie 9).

### 5.12 ESRS 2-basis en concept-duurzaamheidsverklaring

*Plan akkoord opdrachtgever 13 december 2026 (punten 3 en 4 van de review, met de drie voorstellen).*

- **ESRS 2-basis (step 43):** BP-1, GOV-1 tot en met GOV-4, IRO-1 en IRO-2 (34 datapunten) staan op een groepspagina zoals S2 (5.9), met eigen start, vergrendeling, goedkeuring en heropenen door de groepsadmin en audit trail. ESRS 2 geldt altijd: de pagina kan starten zodra de DMA is goedgekeurd, zonder materialiteitsvoorwaarde. Geen policies, actions of targets op deze pagina. SBM-1 tot en met SBM-3 blijven buiten scope (sectie 9).
- **Afgeleid door de tool (niemand typt het):** BP-1_01 *consolidated* (één geconsolideerde verklaring van de groep); BP-1_04 de standaardversie van de periode; BP-1_05 de uitgezette phase-ins (5.6); IRO-1_06 de goedkeuringsdatum van de DMA; IRO-2_01 en IRO-2_02 de IRO's van de materiële sub-topics met hun topic; IRO-2_05 de disclosure requirements die de tool rapporteert (ESRS 2-basis en van elk materieel topic de DR's met ten minste één datapunt dat niet is uitgezet). Deze waarden staan in het goedkeuringsrecord.
- **Invullen door de groepsadmin:** de overige datapunten als tekst; GOV-1_01, GOV-1_03 en GOV-2_04 als percentage (0 tot en met 100, exact decimaal). IRO-2_03 alleen als E1 niet materieel is. Datapunten die de catalogus *conditional* noemt zijn optioneel.
- **Concept-duurzaamheidsverklaring (step 44):** met *Download sustainability statement (Word)* krijgt de groep een .docx (bibliotheek python-docx) in ESRS-volgorde: eerst de ESRS 2-basis, daarna alleen de materiële topics. Per disclosure requirement: de antwoorden van de groep letterlijk, de policies, actions en targets, de getallen van de groep uit de feitenlaag (5.7) als tabel en per uitgezet datapunt een regel *omitted (phase-in)*. Ontbreekt een antwoord, dan staat er *Not provided*. De tool schrijft zelf geen tekst en gebruikt geen AI. Zolang de periode niet is goedgekeurd (5.4) staat *DRAFT* op elke pagina. Alleen de groepsadmin, de groepsreviewer en de auditor kunnen downloaden; de download staat in de audit trail.

## 6. Emissieberekening: regels

### 6.1 Volgorde van betrouwbaarheid (automatische terugval)

| Niveau | Methode | Gebruik |
|---|---|---|
| 1 | Leveranciersspecifiek: hoeveelheid van de factuur (kWh, m³, liter) × leveranciersspecifieke factor | Energie, brandstof, gas. De hoeveelheid staat op de factuur, dus **verplicht invoeren** |
| 2 | Marktgebaseerd (scope 2): garanties van oorsprong of contractspecifieke factor | Als leveranciersfactor ontbreekt |
| 3 | Locatiegebaseerd (scope 2): netgemiddelde factor | **Altijd naast** marktgebaseerd tonen (dual reporting) |
| 4 | Spend-based: uitgave × EEIO-factor (Cornerstone) | Scope 3 waar geen fysieke data is: categorie 1, 2, 4, 5, 6, 7 en 8 (zie 6.2) |

- De tool kiest automatisch het hoogst haalbare niveau per regel.
- Bij elke regel staat welk niveau is gebruikt, met een **datakwaliteitslabel**: *gemeten* · *berekend uit hoeveelheid* · *geschatte hoeveelheid* · *geschat (spend-based)*. *Geschatte hoeveelheid* geldt als de entiteit een hoeveelheid als *estimated* heeft ingevuld (besloten 9 december 2026).
- **Geen dubbeltelling:** een inkoopregel krijgt precies één methode. Heeft een regel al een fysieke hoeveelheid (niveau 1), dan telt de uitgave niet ook nog spend-based mee.

### 6.2 Scope 3

*Akkoord opdrachtgever, 9 december 2026 (step 06).*

- Alle 15 categorieën van het GHG Protocol staan in de tool, per periode, met per categorie een status: *relevant / niet relevant (met reden) / nog niet berekend*. De groepsadmin zet de status; elke wijziging staat in de audit trail.
- Hoe de tool elke categorie behandelt:

| Categorie | Methode in de tool | Standaardstatus |
|---|---|---|
| 1 gekochte goederen en diensten, 2 kapitaalgoederen, 4 inkomend transport (ook uitgaand transport dat de entiteit zelf betaalt), 5 afval, 6 zakenreizen, 7 woon-werkverkeer (vergoede reiskosten), 8 gehuurde bedrijfsmiddelen | Spend-based met Cornerstone (6.3) | relevant |
| 3 brandstof- en energiegerelateerde activiteiten | Uit de energieantwoorden (vragen E1_1, E1_3, E1_4, E1_5, E1_7) × ketenfactor (well-to-tank) van CO2emissiefactoren.nl 2026. Voorlopig alleen Nederland; andere landen "factor missing" | relevant |
| 9, 10, 11, 12 (transport dat de klant betaalt, verwerking, gebruik en afvalfase van verkochte producten) en 13 (verhuurde bedrijfsmiddelen) | Geen berekening in deze fase, alleen een status. Een methode volgt later | nog niet berekend |
| 14 franchises, 15 investeringen | Buiten de tool; alleen een status | nog niet berekend |

- Categorieën 9–15 kunnen niet op *relevant* staan, omdat de tool ze niet berekent; kies *niet relevant* (met reden) of *nog niet berekend*.
- Staat categorie 3 niet op *relevant*, dan rekent de tool die niet uit.
- De tool maakt zichtbaar welk deel van scope 3 is berekend, per categorie, met het aantal regels zonder resultaat.

### 6.3 Scope 3 spend-based: handmatige invoer van bedragen

*Akkoord opdrachtgever, 9 december 2026 (step 06). Vervangt het eerdere voorstel met een grootboekupload en AI-mapping.*

- **Korte lijst uitgavencategorieën (groep):** de groepsadmin beheert een lijst met uitgavencategorieën. Elke uitgavencategorie hoort bij precies één scope 3-categorie (1, 2, 4, 5, 6, 7 of 8) en één Cornerstone-sector. De tool heeft een voorstel voor een maakbedrijf (32 categorieën) dat met één knop wordt toegevoegd. De naam kan later veranderen; scope 3-categorie en sector niet (uitzetten en een nieuwe maken).
- **Geblokkeerde sectoren (geen dubbeltelling met scope 1, 2 en categorie 3):** 211000, 212100, 221100, 221200, 324110, 324190, 424700 (olie en gas, kolen, elektriciteit, aardgas, brandstoffen). Ook sectoren zonder factoren in het bestand zijn niet te kiezen.
- **Invoer (entiteit):** de entiteit voert per uitgavencategorie een jaarbedrag in: bedrag (exact decimaal, max. 2 decimalen, groter dan nul), valuta (standaard die van de entiteit), land van de leverancier (standaard het land van de entiteit), optioneel een omschrijving, label *measured* of *estimated* met reden. Meerdere regels per uitgavencategorie mogen.
- **Invoerraster (plan akkoord opdrachtgever 12 december 2026, step 34):** de entiteit vult de bedragen in één raster in. De uitgavencategorieën van de groep staan vooraf als rijen klaar; de entiteit kiest geen categorie. Per categorie staan de bestaande regels en één lege regel (voor een tweede land of valuta). Kolommen: bedrag, valuta, land van de leverancier, omschrijving, label en reden; plakken vanuit Excel of Word en alles-of-niets opslaan zoals in het invulraster (5.7). Een bedrag leegmaken verwijdert de regel. De controles, rechten, vergrendeling en audit trail blijven die van een losse regel.
- **Restcategorie *other* (besloten 12 december 2026):** de groepsadmin kan bij een uitgavencategorie *omschrijving verplicht* aanzetten, voor restcategorieën als *Other goods* en *Other services*. De groep kiest zelf de Cornerstone-sector; de tool kiest of verzint geen sector. Bij zo'n categorie kan een bedrag niet zonder omschrijving worden opgeslagen. Het scope 3-overzicht van de groep toont per entiteit en valuta het bedrag en aandeel van deze categorieën. Geen automatische drempel. Elke wijziging van de instelling staat in de audit trail.
- **Alleen derde partijen:** het invulscherm zegt duidelijk dat alle bedragen (kosten, investeringen, inkoop) aan externe partijen betaald moeten zijn, **zonder btw** en **zonder intercompany** (geen inkoop bij andere entiteiten van de groep), en zonder energie en brandstof. De intercompany-eliminatie zit in deze instructie; er is geen apart partnerveld (besloten 10 december 2026). Levering aan groepsmaatschappijen speelt niet bij inkoopbedragen: de inkoop die een entiteit voor een andere groepsmaatschappij doet, is derde-partij-inkoop en telt één keer. Uitsluiting van levering aan groepsmaatschappijen geldt bij latere metrics zoals omzet en afval (open vraag 9).
- **Aparte indiening:** de entiteitsmanager dient de scope 3-bedragen los van de energievragen in en bevestigt daarbij dat de bedragen aan bovenstaande regels voldoen; de bevestiging wordt gelogd. Daarna zijn de bedragen vergrendeld. Alleen de groepsadmin kan heropenen, met reden. Indienen kan pas met minstens één bedrag.
- **Voorwaarde:** bedragen invoeren kan pas als er een datauitvraag voor de periode is (5.3).
- **Bron:** Cornerstone EEIO v1-2026 (Final Version, 8 december 2026, CC BY 4.0), ongewijzigd in `reference/factors/`, met koppelbestand en extract. De tool gebruikt blad 2026PUR (**afnemersprijs**), kolom Total GHGs (kg CO₂e per USD, cradle-to-gate, GWP IPCC AR6) en de wisselkoersen van 2026 uit hetzelfde bestand.
- **Berekening:** bedrag ÷ wisselkoers (lokale valuta per USD, jaar van de periode) = USD; bedrag × factor ÷ wisselkoers = kg CO₂e. De factor is die van het land van de leverancier en van het jaar van de periode. Dollarjaar = datajaar, dus geen inflatiecorrectie. Opslag met 12 decimalen, half naar boven afgerond.
- **Land zonder eigen factoren:** geen resultaat, melding "factor missing". Geen terugval op een regiofactor. **Valuta zonder koers:** de invoer wordt geweigerd; in de berekening geeft dat "exchange rate missing".
- **Datakwaliteit:** altijd *geschat (spend-based)*; een geschat bedrag houdt daarnaast de reden.
- **Herkomst per regel:** uitgavencategorie, scope 3-categorie, bedrag en valuta, wisselkoers, USD, land, factor met sector, bibliotheek en versie, prijsbasis, kg CO₂e, ingevoerd door en wanneer, label.
- **Niet in deze fase:** grootboekupload, AI-voorstellen voor de koppeling, bijlagen bij een bedrag, andere scope 3-methodes (fysieke hoeveelheden, leveranciersdata).

### 6.4 Scope 1 en 2 (step 05)

*Akkoord opdrachtgever, 9 december 2026.*

- **Bronnen:** CO2emissiefactoren.nl lijst 2026 voor brandstoffen, Nederlandse stroom, warmte en koudemiddelen; AIB European Residual Mixes 2025 voor de restmix van andere Europese landen. De bestanden staan ongewijzigd in `reference/factors/`, met een koppelbestand dat zegt welke regel en kolom de tool gebruikt. Die koppeling is een keuze van de tool.
- **Factorjaar:** de tool gebruikt de nieuwste gepubliceerde versie op het moment van rekenen en legt de versie per resultaat vast. Opnieuw rekenen met een nieuwere versie mag; oude runs blijven bewaard.
- **Scope 1:** brandstof × verbrandingsfactor (TTW; de ketenemissies horen bij scope 3). Diesel en benzine: pompbrandstof B7 en E10. Koudemiddel: bijgevulde kg × GWP100 (IPCC AR6). Geen factor (bijvoorbeeld stookolie, overige brandstof, overig koudemiddel): geen resultaat, melding "factor missing".
- **Scope 2 location-based:** ingekochte kWh × netfactor van het land (productie-emissies). Warmte × warmtefactor.
- **Scope 2 market-based:** kWh met garanties van oorsprong × 0; de rest × factor van de leverancier (vraag E1_9), anders × restmix van het land. Nederland heeft geen restmix bij AIB; daar geldt "grijze stroom" van CO2emissiefactoren.nl. Garanties boven de ingekochte kWh: geen resultaat, melding.
- **Laden van elektrische auto's (E7):** scope 2, met de factoren van het land van de entiteit.
- **Energie:** de tool rekent het energieverbruik uit in MWh per energiedrager, met vaste omrekeningen uit dezelfde bron (MJ per eenheid). Hernieuwbaar: stroom met garanties van oorsprong en eigen opwek.
- **Rekenrun:** de groepsadmin start een run. Een run bewaart de gebruikte factorversies en alle regels; runs en regels zijn niet te wijzigen of te verwijderen. Uitkomsten worden opgeslagen met 12 decimalen (half naar boven afgerond) en pas bij het tonen afgerond.
- **Vragencatalogus v2:** nieuwe vraag E9 (vanaf v3: E1_9; emissiefactor van de stroomleverancier, per locatie, met bewijs). Een lopende uitvraag gaat bij bijwerken over naar v2; antwoorden blijven staan.
- **Andere landen (China, Turkije, VS en Europese netfactoren):** **[OPEN]** (TODO). Tot er een goedgekeurde bron is, toont de tool "factor missing".

### 6.5 Wat de tool uitdrukkelijk niet doet

- Geen schatting van data die de gebruiker niet heeft ingevoerd, zonder label.
- Geen AI-berekening van cijfers.
- Geen automatische oordelen over materialiteit; de tool geeft hulp, de gebruiker besluit.

### 6.6 Accountboom broeikasgassen

*Plan akkoord opdrachtgever 13 december 2026 (step 46).*

- Op de emissiepagina staan de resultaten van de rekenrun als accountboom, zoals in OneStream: *Scope 1 (total)* met daaronder de bronnen (vraag en soort), *Scope 2 location-based (total)* en *Scope 2 market-based (total)* met hun bronnen, en *Scope 3 (total)* met daaronder de categorieën 1 tot en met 15 en per categorie de uitgavencategorieën van de groep (bij categorie 3 de bronnen). Bovenaan twee totalen: scope 1 + scope 2 (location-based of market-based) + scope 3.
- Elke ouder is de som van de accounts eronder (code, exacte decimalen). Alleen regels met status ok tellen; per account staat het aantal open regels. Een account zonder ok-regel toont –, nooit 0. Accounts klappen in en uit.
- De gebruiker kiest een knooppunt van de entiteitsboom (5.1): de groep (cons), een sub-consolidatie (cons) of één entiteit. Alleen groepsrollen.
- De Excel-export van de groep (5.7) krijgt het tabblad *GHG accounts*: een rij per account, een kolom per knooppunt van de entiteitsboom, uit de goedgekeurde run of anders de laatste.
- Energie, water, afval, S1 en G1 volgen later op dezelfde manier.

## 7. Rol van AI in de tool

| Mag | Mag niet |
|---|---|
| Vragen in plain English uitleggen (altijd Engels, ook als de invoer Nederlands is) | Cijfers berekenen of afronden |
| Voorstel doen voor mapping grootboek → EEIO (niet in fase 1: bedragen worden met de hand ingevoerd, zie 6.3) | Mapping zonder bevestiging toepassen |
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
- **Formaten:** datums als 31 Dec 2026 of ISO (2026-12-31), geen dubbelzinnige notatie; getallen in de notatie die de gebruiker kiest (5.7, standaard 1.234,56) en duidelijke eenheid bij elk invoerveld (kWh, litres, EUR).
- **Apparaten:** de tool is ontworpen voor gebruik op een **laptop** (moderne desktopbrowsers, bijvoorbeeld Chrome, Edge, Firefox, Safari). Mobiel gebruik is geen eis en wordt niet getest of geoptimaliseerd (bevestigd door opdrachtgever). Basisregels voor toegankelijkheid blijven gelden: goed leesbaar contrast, bediening met toetsenbord, duidelijke foutmeldingen.
- **Schermopbouw:** zakelijke layout met linker navigatie, broodkruimels en opdrachtbalk; drie vaste patronen (lijstpagina, detailformulier met zijpaneel, werkbank met stappenbalk). Eigen rustige stijl zonder merkelementen van andere pakketten. Statuskleuren alleen voor status (akkoord opdrachtgever, 10 december 2026).
- **Historie in het zijpaneel (refactorstap 5):** op het detailscherm van een vraag toont het zijpaneel de historie van de regels en bestanden op dat scherm (wie, wat, wanneer, oude en nieuwe waarde), uit de audit trail. Alleen rollen die de audit trail mogen lezen (groepsadmin en auditor, sectie 4) zien dit paneel. De audit trail is als CSV te downloaden (5.7); die download staat zelf ook in de audit trail. Geen inline opmaak in schermen: alle opmaak staat in één stylesheet.
- **Menu-indeling (besloten 10 december 2026, step 11):** het menu volgt de volgorde van de simplified ESRS (2026/1563). Eerst *General disclosures (ESRS 2)* met de dubbele materialiteit (ESRS 2 IRO-1), dan per topic de onderdelen in de volgorde van de disclosure requirements. Voor *Climate change (E1)*: E1-1 tot en met E1-6 (groep), de datauitvraag, *Energy and emissions* (E1-7 en E1-8) en de scope 3-bedragen als onderdeel van E1-8. Daarna volgt elk ander topic (E2 tot en met G1) als eigen blok in ESRS-volgorde; zolang een topic nog niet gebouwd is, bevat het blok de datapunten en phase-ins van dat topic (5.6). Review en goedkeuring staan als laatste blok, omdat ze over het hele rapport gaan. Broodkruimels en paginatitels noemen dezelfde ESRS-verwijzing.
- **Stappenbalken (plan akkoord opdrachtgever 12 december 2026, step 39):** de stappenbalk van de groep toont het proces, los van een topic: 1 *Double materiality*, 2 *Data request* (met het aantal entiteiten dat alles heeft ingediend, bijvoorbeeld 12 van 25), 3 *Group disclosures and results* (het overzicht van alle topics, BP-2), 4 *Review and approval*. De topics zelf staan in ESRS-volgorde in het menu. De stappenbalk van een entiteit toont haar thema's in ESRS-volgorde: *Profile*, elk thema (E1 met de scope 3-bedragen) en als laatste *Reviewed*; elke stap toont of het thema open, compleet of ingediend is. Dit vervangt de stappenbalk *energievragen, scope 3-bedragen, ingediend, reviewed* uit 5.3.
- **Beheeromgeving (step 40, plan akkoord 12 december 2026):** de groepsadmin opent via *Administration* in de topbar een aparte beheeromgeving met een eigen linkermenu in vier blokken, naar het patroon van gangbare consolidatiepakketten (zonder hun merkelementen): *Dimensions* (entities, consolidatieboom, reporting periods en de dimensies van een fact: de vaste dimensies, scenario *Actual* en UD1 tot en met UD8 met hun leden), *Security* (users, rollenoverzicht volgens sectie 4, audit log), *Application settings* (groepsgegevens; links naar de phase-in-kolom en de DMA-drempels) en *Metadata* (vragencatalogus, ESRS-datapunten uit 2026/1563, links naar de lijsten van de groep). Dimensies, rollen, catalogus en datapunten zijn alleen te lezen. De groepsgegevens (naam, land, rapportagevaluta, consolidatiemethode) wijzigt de groepsadmin zolang geen periode van de groep is goedgekeurd; daarna liggen ze vast. Elke wijziging staat in de audit trail. De auditor ziet in de beheeromgeving alleen de audit log. Het menublok *Administration* in het gewone menu is één link naar de beheeromgeving. Bestaande schermen houden hun adres en rechten; de lijsten van de groep blijven op hun topicpagina. Disclosure-teksten van de groep blijven op de topicpagina's.
- **Rondleiding voor nieuwe invullers (step 50, plan akkoord opdrachtgever 13 december 2026):** entiteitsmanagers en entiteitsinvullers zien na hun eerste login (na eigen wachtwoord en tweestapsverificatie) één keer een korte rondleiding van vijf kaarten met *Next*, *Back* en *Skip*: (1) wat de tool is en wat hun deel is, (2) de startpagina van de entiteit met thema's, voortgang en deadline, (3) het invulraster: invoeren, plakken vanuit Excel, eenheden en *Help* per regel, (4) bewijs en het kwaliteitslabel, (5) indienen en vergrendelen (de invuller leest dat de entiteitsmanager indient). Afronden of overslaan wordt per gebruiker bewaard en staat in de audit trail. Via *Tour* in de topbar opent iedere gebruiker de rondleiding opnieuw; groepsrollen krijgen haar niet automatisch. Geen nieuwe weergave bij een nieuwe periode. De kaarten tonen geen data en veranderen geen rechten.
- **Context in de topbar (step 18, na de architectuuraudit):** de gebruiker kiest de periode één keer in de topbar (per groep, bewaard in de sessie); elke module toont die periode. Een gesloten periode is alleen te lezen. Scenario staat vast op *Actual*.
- **Rustige topbar (step 51, plan akkoord opdrachtgever 14 december 2026):** links de naam van de tool en één contextblok: groep, periode (keuzelijst die direct toepast, zonder aparte *Apply*-knop) en scenario *Actual*, plus de entiteit als die open is. Rechts alleen *Administration* (groepsadmin), een menu *Help* (met *Tour*) en een gebruikersmenu met naam en e-mail, *My settings*, de getalnotatie (direct toepassen) en *Log out*. Zonder JavaScript werkt een kleine knop als terugval. Dit verandert geen rechten of data.
- **My settings (step 51):** één pagina per gebruiker met *Profile* (naam, e-mail, laatste login en rollen; alleen te lezen, de groepsadmin beheert ze), *Display* (getalnotatie; voor groepsrollen de entiteiten in het menu), *Security* (eigen wachtwoord wijzigen met het huidige wachtwoord; status van de tweestapsverificatie; nieuwe herstelcodes na het huidige wachtwoord, de oude vervallen) en *Help* (rondleiding opnieuw). Elke wijziging staat in de audit trail. Geen eigen datumnotatie of taal (sectie 8).
- **Opslaan (step 51):** elk bewerkscherm heeft *Save* (blijft op het scherm, met een melding) en *Save and close* (terug naar de lijst of de pagina erboven), in de opdrachtbalk en onder het formulier. Een invoerraster heeft daarnaast *Save and calculate*. Een formulier waarschuwt bij weggaan met niet-opgeslagen wijzigingen. Toevoegformulieren op een lijstpagina (bijvoorbeeld een periode of een IRO toevoegen) houden één knop en blijven op de lijst.
- **Formulieren (step 51):** label en invoerveld staan naast elkaar; in een smal zijpaneel en op de inlogpagina's eronder. Land en valuta kiest de gebruiker uit een lijst (landen uit ISO 3166; valuta's met een koers in de tool, 6.3), niet als vrije tekst.
- **Foutmeldingen (step 51):** de browser controleert formulieren niet zelf, omdat die meldingen in de taal van de browser verschijnen. De server controleert en toont de melding in het Engels, uit het taalbestand.
- **Goedkeuren en indienen (step 51):** de knop *Approve* (DMA, topic, periode) en *Submit* (thema van een entiteit) is actief voor wie het mag. Vóór de klik toont de tool geen lijst met open punten. Na een klik controleert de server; ontbreekt er iets, dan ziet de gebruiker de open punten gegroepeerd per scherm, elk met een link *Go to* (bij indienen opent de vragenlijst van dat thema). De regels voor goedkeuren en indienen veranderen niet.
- **Eén rij per disclosure requirement (step 51):** op de topicpagina staat elke DR-code één keer. Heeft een DR tekstantwoorden én een lijst (bijvoorbeeld E5-1 met policies, E5-5 *Resource outflows* met key products), dan staan die als onderdelen in dezelfde rij. Teksten op de topicpagina's zijn algemeen ("Approve this topic"), niet alleen voor klimaat.
- **Entiteiten in het menu:** gebruikers met een groepsrol zien de entiteiten standaard niet in het menu. Met een schakelaar (*Show/Hide*) zetten ze de lijst aan; de keuze wordt per gebruiker bewaard en gelogd. Een geopende entiteit staat altijd in het menu. Entiteitsgebruikers zien altijd alleen hun eigen entiteiten. Dit verandert geen rechten.
- **Prestaties:** ten minste **50 gelijktijdige gebruikers** zonder merkbare vertraging (bevestigd door opdrachtgever). Wordt getest met een belastingtest voordat fase 1 als klaar geldt. **Geslaagd op 12 december 2026** (akkoord opdrachtgever): 25 entiteiten, 50 gebruikers, 0 fouten, 95% van de verzoeken binnen 0,4 s; ook bij 100 gebruikers 0 fouten. Opzet, cijfers en herhalen: `docs/load-test.md`. Herhalen op de EU-hosting zodra die gekozen is. Grote uploads (grootboekexport) mogen op de achtergrond verwerkt worden, met een duidelijke voortgangsmelding.

## 9. Buiten scope (fase 1)

*Akkoord opdrachtgever, 9 december 2026.*

- Digitale tagging (XBRL/ESEF)
- Koppelingen met boekhoudpakketten (alleen bestandsupload)
- Alle onderwerpen behalve E1 klimaat, E2 tot en met E5 (5.8), S1 tot en met S4 (5.9), G1 (5.10) en een basis ESRS 2 (ESRS 2 en de overige topics komen er uiteindelijk wel bij, in latere stappen; besluit opdrachtgever 10 december 2026)
- Waardeketen en contextanalyse (ESRS 2 SBM-1 tot SBM-3); kan later (besluit opdrachtgever 10 december 2026)
- Vaste plausibiliteitscontroles (jaar-op-jaar, per FTE, per euro omzet) en een export van het auditdossier; voorlopig volstaat dat alles in de tool herleidbaar is (besluit opdrachtgever 10 december 2026)
- Scope 3-methodes anders dan spend-based (categorie 1, 2, 4–8) en well-to-tank (categorie 3); categorie 9–15 krijgen alleen een status (zie 6.2)
- Optimalisatie voor mobiel (en tablet)
- Andere tool-talen dan Engels (de techniek ondersteunt het later, maar we leveren het niet in fase 1)

## 10. Fases en "klaar"-criteria

> **Fasering herzien (9 december 2026, akkoord opdrachtgever):** de DMA en een minimale data-uitvraag komen vóór de volledige E1-berekening. Volgorde: fundament (step 02) → DMA vastleggen en minimale uitvraag → verslaglegging (ESRS 2, policies, actions, targets) → overige materiële onderwerpen → export en marktuitrol. Zie het plan "CSRD-tool: plan en roadmap". De criteria hieronder blijven gelden voor het E1-deel.

### Fase 1: prototype E1 Klimaat
**Klaar als:**
- [x] De tool blijft snel bij 50 gelijktijdige gebruikers (belastingtest geslaagd, 12 december 2026, zie `docs/load-test.md`).
- [ ] Alle data en back-ups staan in de EU.
- [ ] Een groep met 2 entiteiten en alle vier de rollen kan worden aangemaakt.
- [ ] Een entiteitsinvuller ziet uitsluitend eigen entiteit en eigen taken.
- [ ] Elke invoervraag toont de vier toelichtingsonderdelen, in plain English (B1).
- [ ] Alle schermen, meldingen en exports zijn Engels; geen Nederlandse tekst in de gebruikersinterface.
- [ ] Energiefactuurgegevens (hoeveelheid + eventueel leveranciersfactor) worden verwerkt volgens niveau 1 tot 3.
- [ ] Handmatig ingevoerde bedragen per uitgavencategorie worden spend-based berekend (6.3).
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

1. ~~Eerste boekjaar~~ **Besloten (10 december 2026):** de eerste rapportage gaat over boekjaar 2027.
2. ~~Aantal entiteiten~~ Circa 25 entiteiten in drie werkvelden. Nog open: hoeveel **gebruikers**, en in welke landen?
3. ~~Valuta's~~ **Besloten:** elke valuta met een koers in Cornerstone; in de praktijk EUR, CNY, TRY en USD.
4. ~~Boekhoudpakket en exportformaat~~ Niet meer nodig voor scope 3: bedragen worden met de hand ingevoerd (6.3).
5. Is er een **externe assurance-partner**, en wil die eisen meegeven aan de audit trail?
6. ~~Taal van de tool~~ **Besloten: Engels.** Nog open: moet het uiteindelijke verslag (export) ook in het Engels zijn, of wil je daar een andere taal voor?
7. ~~Eigenaar~~ DMA en inhoud liggen bij de groep (sustainability reporting specialist en MT). Nog open: wie is **eigenaar** voor inhoudelijke goedkeuring van teksten en toelichtingen?
8. ~~Drempel~~ **Besloten (10 december 2026):** de groep valt onder wave two (*other undertakings*, ESRS 1 par. 127).
9. **Intercompany-levering:** bij welke cijfers moet levering aan groepsmaatschappijen eruit? Voorstel: omzet (als noemer voor intensiteit) en interne afvalstromen, zodra die metrics in de tool komen.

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
| Spend category | A group of purchases, such as steel or flights, linked to one scope 3 category and one Cornerstone sector |
| Third-party amount | An amount paid to a company outside the group, without VAT |
| Well-to-tank | The emissions from producing and transporting a fuel or energy before you use it (scope 3, category 3) |
| Purchaser price | The price the buyer pays, including trade and transport margins |
| Emission factor | A number that converts an amount or a cost into kilograms of CO2 equivalent (CO2e) |
| Data quality label | A tag that shows how reliable a number is: measured, calculated from quantity, estimated quantity, or estimated (spend-based) |
| Audit trail | A log that shows who changed what, and when |
| Transition plan | The plan that shows how the company will change its strategy and business to limit global warming to 1.5 °C |
| Decarbonisation lever | A type of measure that lowers GHG emissions, such as energy efficiency or electrification |
| Policy | A set of rules or goals that the company has adopted to manage a sustainability topic |
| Action | A concrete step that the company takes or plans, with its timeframe and money |
| Target | A measurable goal with a baseline, a target year and a target value |
| Baseline | The starting value and year from which progress towards a target is measured |
| Water consumption | Water that is taken in and not given back: water withdrawn minus water discharged |
| Area with water stress | An area where there is too little clean water for the needs of people and nature |
| Waste diverted from disposal | Waste that is prepared for reuse, recycled or recovered in another way |
| Waste directed to disposal | Waste that is burned, put in a landfill or disposed of in another way |
| Hazardous waste | Waste that is dangerous for people or the environment, as defined in EU waste law |
| Key material | A material that is most important for the products of the group, chosen by the group |
| Secondary material | Material that was used before and is recycled or reused, instead of new raw material |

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
| 2026-12-09 | 0.8 | Sectie 6.2 en 6.3 herschreven (step 06): scope 3 met handmatige invoer van bedragen in plaats van grootboekupload; alle categorieën behalve 14 en 15, spend-based voor 1, 2, 4–8, categorie 3 uit energiedata (well-to-tank), 9–13 alleen status; Cornerstone 2026 afnemersprijs; geen regiofactor; aparte indiening met bevestiging derde partijen; geblokkeerde energiesectoren; open vragen 3 en 4 afgesloten; klaar-criterium fase 1 en AI-rol aangepast aan handmatige invoer; glossary aangevuld | Claude + Thimo |
| 2026-12-09 | 0.9 | Sectie 5.4 Review en goedkeuring toegevoegd (step 07): opmerkingen door groepsreviewer en groepsadmin, reacties door de entiteit, *reviewed* en goedkeuring over één rekenrun door de groepsadmin, vergrendeling tot intrekken met reden; sectie 9 aangepast aan v0.8 (scope 3) | Claude + Thimo |
| 2026-12-10 | 0.10 | Sectie 5.5 E1-verslaglegging toegevoegd (step 08): E1-1 tot en met E1-6 door de groepsadmin, bron officiële tekst plus EFRAG-datapuntenlijst in reference/, startvragen, policies, actions en targets gekoppeld aan de DMA, voortgang van GHG-targets uit de goedgekeurde run, basisjaar uit goedgekeurde cijfers, keuze phase-in-kolom (groep: wave two), goedkeuring en vergrendeling; open vragen 1 en 8 afgesloten; glossary aangevuld | Claude + Thimo |
| 2026-12-10 | 0.11 | Sectie 8: schermopbouw toegevoegd (zakelijke layout met linker navigatie, broodkruimels en opdrachtbalk, drie patronen, statuskleuren alleen voor status); geen wijziging in functies of rekenregels | Claude + Thimo |
| 2026-12-10 | 0.12 | Besluiten na vergelijking met de workflow van de opdrachtgever: consolidatieboom met sub-consolidaties (5.1), "geldt voor" per materieel sub-topic (5.2) en vragen alleen voor entiteiten waarvoor het sub-topic geldt (5.3), stappenbalk per entiteit, intercompany-instructie (6.3) en open vraag 9; scoring blijft per sub-topic; waardeketen, plausibiliteitscontroles en auditdossier-export later; ESRS 2 en overige topics in latere stappen (9) | Claude + Thimo |
| 2026-12-10 | 0.13 | Sectie 5.3: invulscherm per thema (één raster per thema met het profiel bovenaan, alles-of-niets opslaan) en Calculate als voorlopige berekening per entiteit (niet opgeslagen, geen rekenrun); geen wijziging in rekenregels | Claude + Thimo |
| 2026-12-10 | 0.14 | Sectie 8: menu en stappenbalk in de volgorde van de simplified ESRS (ESRS 2, dan E1-1 tot en met E1-8, dan review); scope 3 en emissies onder E1; schakelaar *Show entities* voor groepsrollen, standaard uit; geen wijziging in functies, rechten of rekenregels | Claude + Thimo |
| 2026-12-10 | 0.15 | Sectie 5.6 toegevoegd: catalogus van alle ESRS-datapunten (ESRS 2, E1–E5, S1–S4, G1) uit verordening en EFRAG-lijst, overzicht per topic met dekking, phase-in uitzetten door de groepsadmin met reden en log; elk topic een eigen menublok (sectie 8); volgorde van de volgende stappen | Claude + Thimo |
| 2026-12-10 | 0.16 | Sectie 5.6: groepsantwoorden voor E1-8 (% EU ETS) en E1-9 tot en met E1-11, E1-6-doelwaarden via het targetscherm, besluit E1-7-splitsing via AIB-restmix (NL TODO) | Claude + Thimo |
| 2026-12-10 | 0.17 | Sectie 5.6: uitwerking E1-7-energiemix (indeling per drager, open regels zonder bron, steenkool, overige fossiel en niet-hernieuwbare productie TODO) | Claude + Thimo |
| 2026-12-10 | 0.18 | Sectie 5.7 toegevoegd: getalnotatie per gebruiker (standaard 1.234,56), plakken vanuit Excel met Save en Calculate in de opdrachtbalk, 8 vaste en 8 vrije dimensies, CSV-export met EFRAG-ID en vindplaats per rij; sectie 8 Formaten aangepast | Claude + Thimo |
| 2026-12-10 | 0.19 | Sectie 5.1: eigendomsaandeel telt niet mee (100% per dochter, zoals ESRS). Sectie 5.7: feitenlaag, kolomomschrijving in rij 2 van de export, export gelogd. Na architectuuraudit | Claude + Thimo |
| 2026-12-10 | 0.20 | Sectie 8: periodekeuze in de topbar voor alle modules, gesloten periode alleen lezen, scenario *Actual*; toetsenbord in het invoerraster (pijltjes, Tab, Enter). Refactorstappen 2 en 3 | Claude + Thimo |
| 2026-12-10 | 0.21 | Sectie 5.3: leeg is niet 0 (elke soort invullen, 0 toegestaan, lege soort blokkeert Validated en indienen, niet aangeleverd totaal toont –); één statusmodel Draft → Validated → Submitted → Reviewed → Approved met één badge. Refactorstap 4 | Claude + Thimo |
| 2026-12-10 | 0.22 | Sectie 8: historie in het zijpaneel van een vraag voor groepsadmin en auditor, CSV-download van de audit trail, geen inline opmaak. Refactorstap 5 | Claude + Thimo |
| 2026-12-10 | 0.23 | Sectie 5.3: vraagsleutels `<topic>_<nummer>` (E1_1 tot en met E1_9, vragencatalogus v3); verwijzingen in 6.2 en 6.4 aangepast. Eerste deel van de basis voor E2–E5 | Claude + Thimo |
| 2026-12-10 | 0.24 | Sectie 5.6: policies, actions, targets en goedkeuring per topic (E1 tot en met E5), klimaatvelden alleen E1, menulink per materieel topic; gecombineerde soorten in het invoerraster. Tweede deel van de basis voor E2–E5 | Claude + Thimo |
| 2026-12-11 | 0.25 | Sectie 5.8 toegevoegd: E3 Water (vragen E3_1 tot en met E3_4 per locatie in m³, verbruik = onttrekking − lozing, waterstress-markering door de groepsadmin met onderbouwing, E3-1 ja/nee, E3-2 per action, export) | Claude + Thimo |
| 2026-12-11 | 0.26 | Sectie 5.8: E5 afval (E5_1 per hazardousness × verwerking in ton, met omschrijving bij other recovery; E5_2 radioactief afval in kg; percentages berekend; E5-1_01 en E5-5_05 als tekst; export). Sectie 5.7: UD7 *Waste treatment*, leden van UD2 voor afval | Claude + Thimo |
| 2026-12-11 | 0.27 | Sectie 5.8: E5 key materials (lijst door de groepsadmin, E5_3 gewicht en secundair deel per key material in ton, berekening, export). Sectie 5.7: UD6-leden komen uit de lijst van de groep (besluit opdrachtgever) | Claude + Thimo |
| 2026-12-11 | 0.28 | Sectie 5.8: E5 key products (lijst door de groepsadmin met levensduur, repareerbaarheid en gewichten; designed recyclability rate van product en verpakking berekend; export). E5-1 krijgt een ja/nee-startvraag | Claude + Thimo |
| 2026-12-11 | 0.29 | Sectie 5.9 toegevoegd: S1 tot en met S4 (plan akkoord 10 december 2026). S1 deel 1 (step 27): vragen S1_1 tot en met S1_7 per entiteit in hele aantallen, S1_5 alleen na de startvraag over non-employees, verloop, cao-dekking en dekking workers' representatives berekend, landen uit de entiteitsgegevens, EER-splitsing TODO, groepsteksten S1-1, S1-2, S1-3, S1-5 en S1-7. Sectie 5.7: UD2-leden *permanent* en *temporary*. Sectie 9 aangepast | Claude + Thimo |
| 2026-12-11 | 0.30 | Sectie 5.9: S1 deel 2 (step 27b): vragen S1_8 tot en met S1_23 per entiteit (catalogus v8), S1_8 alleen als niet alle werknemers een adequate wage krijgen, soort non-employee alleen na de startvraag; groepsvragen S1-8, S1-9, S1-10 per land en S1-15_02; aandelen, trainingsuren, arbo-dekking, ongevallenrate, gender pay gap in EUR, ratio en boetes berekend. Sectie 5.7: UD2-leden *employee*, *non_employee*, *other_worker* | Claude + Thimo |
| 2026-12-11 | 0.31 | Sectie 5.9: S2 (step 27c): groepspagina uit de catalogus, conditionele datapunten optioneel, ja/nee voor S2-1_02, S2-1_03 en S2-2_05; hele topic weglaten via phase-in voor S2, S3 en S4 | Claude + Thimo |
| 2026-12-11 | 0.32 | Sectie 5.9: S3 (step 27d) en S4 (step 27e) op de generieke groepspagina, ja/nee voor S3-2_06 en S4-2_04, conditionele datapunten optioneel, hele topic weglaten via phase-in | Claude + Thimo |
| 2026-12-11 | 0.33 | Sectie 5.10 toegevoegd: G1 Business conduct (plan akkoord 11 december 2026). Geen phase-in voor de groep; groepspagina uit de catalogus met lijst leverancierscategorieën (step 28a); vragen G1_1 tot en met G1_5 per entiteit, totalen in EUR en percentage betalingen binnen termijn (step 28b). Sectie 5.7: UD8 *Supplier category*, UD2-leden voor soort ontvanger. Sectie 9: G1 niet meer buiten scope | Claude + Thimo |
| 2026-12-11 | 0.34 | Sectie 5.6: phase-in-kolom van de groep per periode door de groepsadmin (step 29); uitzetten alleen in die kolom, oude keuzes buiten de kolom blokkeren de goedkeuring; de keuze per topic vervalt | Claude + Thimo |
| 2026-12-11 | 0.35 | Sectie 5.9: EER-splitsing van S1-7 (step 27f) met de EER-lijst van de opdrachtgever in `reference/lists/`; buiten de EER per regio die de groepsadmin per land kiest | Claude + Thimo |
| 2026-12-11 | 0.36 | Sectie 5.8: E2 stoffen en microplastics (lijst door de groepsadmin uit IEPR Annex II of eigen stof, E2_1 per locatie per stof in kg, E2_2 microplastics, export). Referentiebestanden E2 van de opdrachtgever als concept. Sectie 5.7: UD2-leden voor stoffen komen uit de lijst van de groep | Claude + Thimo |
| 2026-12-12 | 0.37 | Sectie 5.8: E2-5 SoC en SVHC (step 30b): drie startvragen van de groep, vragen E2_3 tot en met E2_5 per entiteit in kg, SVHC per belangrijkste gevarenklasse uit het bestand van de opdrachtgever (concept), namen van SVHC in artikelen als groepstekst. Sectie 5.7: UD2-leden voor de gevarenklassen | Claude + Thimo |
| 2026-12-12 | 0.38 | Sectie 5.8: E4 Biodiversiteit (step 31): startvragen transitieplan en offsets, teksten E4-1 tot en met E4-4 met het bedrag van de offsets in EUR, lijst met locaties per materiële E4-IRO in de eigen operaties met gevoelig gebied en activiteit, eigen metrics van de groep | Claude + Thimo |
| 2026-12-12 | 0.39 | Sectie 5.3, 5.4 en 4: indienen per thema (step 32, plan akkoord 12 december 2026): indiening, vergrendeling en heropenen per thema, profiel vergrendeld zolang er één thema is ingediend, entiteit *Submitted* als alle thema's zijn ingediend, review en goedkeuring op de nieuwe voorwaarden. Sectie 5.8: water niet meer bij de gezamenlijke indiening | Claude + Thimo |
| 2026-12-12 | 0.40 | Sectie 5.3: startpagina van de entiteit per thema met voortgang, volgende stap en deadline; toelichting en bewijs per rij in het raster. Sectie 5.7: hulp in het raster (waarschuwing bij niet-opgeslagen wijzigingen, filter op open rijen, teller per blok, naar de eerste fout). Step 33, plan akkoord 12 december 2026 | Claude + Thimo |
| 2026-12-12 | 0.41 | Sectie 6.3: invoerraster voor scope 3-bedragen met vaste rijen per uitgavencategorie en plakken vanuit Excel of Word; restcategorie met verplichte omschrijving en aandeel in het groepsoverzicht. Step 34, plan akkoord 12 december 2026 | Claude + Thimo |
| 2026-12-12 | 0.42 | Sectie 5.3: verantwoordelijke per vraag (naam, geen account) en download van de vragenlijst per thema in Excel, in de volgorde van het raster om terug te plakken. Toewijzen aan invullers vervalt in deze stap (één gebruiker per entiteit). Step 35, plan akkoord 12 december 2026 | Claude + Thimo |
| 2026-12-12 | 0.43 | Sectie 5.3: voortgangsmatrix entiteit × thema voor de groep, met filter op sub-consolidatie en dagen tot de deadline. Step 36, plan akkoord 12 december 2026 | Claude + Thimo |
| 2026-12-12 | 0.44 | Sectie 5.4: overzicht datakwaliteit per entiteit en thema (aandeel measured, estimated, not applicable; spend-based aandeel van scope 3). Step 37, plan akkoord 12 december 2026 | Claude + Thimo |
| 2026-12-12 | 0.45 | Sectie 5.7: Excel-export met tabblad Facts, een breed tabblad per thema met subtotalen per sub-consolidatie (alleen optelbare waarden) en datakwaliteit; filters thema en sub-consolidatie; openpyxl. Step 38, plan akkoord 12 december 2026 | Claude + Thimo |
| 2026-12-12 | 0.46 | Sectie 8 en 5.3: stappenbalk van de groep als proces in vier stappen (DMA, datauitvraag met aantal ingediend, groepsdisclosures en resultaten, review); stappenbalk van de entiteit per thema in ESRS-volgorde met status. Step 39, plan akkoord 12 december 2026 | Claude + Thimo |
| 2026-12-12 | 0.47 | Sectie 8: beheeromgeving (step 40) met Dimensions, Security, Application settings en Metadata; groepsgegevens te wijzigen door de groepsadmin tot de eerste goedgekeurde periode, met audit trail; dimensies, rollen, vragencatalogus en ESRS-datapunten alleen te lezen. Plan akkoord 12 december 2026 | Claude + Thimo |
| 2026-12-12 | 0.48 | Sectie 5.11 toegevoegd: vergelijken met de vorige periode (plan akkoord 12 december 2026): nieuwe periode één keer starten vanuit de vorige als concept zonder getallen over het jaar (step 41); vergelijkingspagina per topic met verschil en procent, CSV, en de waarde van vorig jaar in het invulraster en bij scope 3 (step 42); geen signalering | Claude + Thimo |
| 2026-12-12 | 0.49 | Sectie 8 en 10: belastingtest geslaagd (50 gelijktijdige gebruikers, 25 entiteiten, 0 fouten, 95% binnen 0,4 s; doelcijfers akkoord 12 december 2026); klaar-criterium aangevinkt; herhalen op de EU-hosting | Claude + Thimo |
| 2026-12-13 | 0.50 | Sectie 5.12 toegevoegd: ESRS 2-basis (BP-1, GOV-1 tot en met GOV-4, IRO-1, IRO-2) als groepspagina met afgeleide datapunten (step 43) en een concept-duurzaamheidsverklaring in Word met DRAFT tot goedkeuring (step 44). Plan akkoord 13 december 2026. (v0.49 is de belastingtest in PR 34) | Claude + Thimo |
| 2026-12-13 | 0.51 | Sectie 5.1: weergave van de consolidatieboom zoals OneStream, met *(cons)* bij de groep en sub-consolidaties en de holding-entiteit bovenaan (step 45). Akkoord 13 december 2026 | Claude + Thimo |
| 2026-12-13 | 0.52 | Sectie 6.6 toegevoegd: accountboom broeikasgassen op de emissiepagina per knooppunt van de entiteitsboom en als tabblad in Excel (step 46). Akkoord 13 december 2026 | Claude + Thimo |
| 2026-12-13 | 0.53 | Sectie 5.1: account- en dimensiebomen zoals OneStream (ouderaccounts als som, UD-bomen met totalen) en de groepspagina Accounts and dimensions (step 47). Akkoord 13 december 2026 | Claude + Thimo |
| 2026-12-13 | 0.54 | Sectie 5.1: consolidatielogica per account zoals OneStream: accountcatalogus (type, is consolidated, intercompany, FX rate), dimensieregels per account, top-lid per UD, kolommen Local, Translated, Share, Elimination en Consolidated, ratio's opnieuw berekend per knooppunt en een Flow-dimensie voor de vaste medewerkers (step 48). Akkoord 13 december 2026 | Claude + Thimo |
| 2026-12-13 | 0.55 | Sectie 5.1: de consolidatiekolommen (Local, Translated, Share, Elimination, Consolidated) ook als tabblad *Accounts and dimensions* in de Excel-export van de groep, per knooppunt van de entiteitsboom en per topic; de Flow blijft alleen voor vaste medewerkers, zonder nieuwe vragen (step 49). Akkoord 13 december 2026 | Claude + Thimo |
| 2026-12-13 | 0.56 | Sectie 8: rondleiding voor nieuwe invullers (step 50): vijf kaarten, één keer na de eerste login voor entiteitsrollen, opnieuw te openen via *Tour*, afronden of overslaan in de audit trail. Plan akkoord 13 december 2026 | Claude + Thimo |
| 2026-12-14 | 0.57 | Sectie 8 (step 51): rustige topbar met contextblok, Help-menu en gebruikersmenu; pagina *My settings*; *Save* en *Save and close* op elk bewerkscherm; label naast veld en keuzelijsten voor land en valuta; geen browservalidatie (meldingen in het Engels); open punten pas na een klik op *Approve* of *Submit*; één rij per DR-code op de topicpagina. Plan akkoord 14 december 2026 | Claude + Thimo |
