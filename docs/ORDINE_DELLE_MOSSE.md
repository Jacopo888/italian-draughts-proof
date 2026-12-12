# L'ordine delle mosse di X

17 novembre 2026. Copia di lavoro `dama-ordine`, ramo `opus/ordine`, partito da `main`.
Analisi fuori linea dei dati già sul disco: nessun job, nessuna modifica a gestore o
risolutore. Strumenti in `tools/ordine_mosse/`. Le posizioni dei piloti vengono dal libro
di Kingsrow: il dettaglio per nodo resta in `_libro_carico/ordine_mosse/` (escluso da
git); qui compaiono solo i nomi dei bersagli e numeri aggregati.

## In breve

- **La domanda.** Ai nodi dove muove X basta una mossa buona. Il gestore lancia in
  parallelo tutte le mosse di X. Quanto si risparmierebbe con un ordine migliore, e la
  regola proposta (mosse forzanti e semplificanti prima) è quell'ordine?
- **Il tetto è alto.** Le mosse di X che la prova non usa assorbono l'87–95% delle
  espansioni della corsa. Un ordine perfetto, che prova per prima la mossa della prova
  e non apre le altre, toglierebbe tutto questo lavoro. È un limite superiore: suppone
  che i core restino occupati sotto la mossa scelta, ed è proprio ciò che è fallito nelle
  varianti una alla volta (U, SLU, SLR, SCR).
- **Gli ordini realistici prendono poco più del caso.** Un ordine casuale ne toglie il
  43–48% della corsa. L'ordine del gestore ne toglie il 40–60%, la regola proposta il
  40–46%. L'ordine migliore trovato, «non perdere materiale nella sequenza forzata»,
  arriva al 44–65%.
- **La regola proposta non è migliore dell'ordine del gestore.** Mette per prima la
  mossa della prova solo nel 5–12% dei nodi; il caso arriva al 15–18%. In dama
  italiana «costringere l'avversario a prendere» significa offrire un pezzo. La mossa
  della prova è quasi sempre una mossa quieta: offre una presa in 11 nodi su 74.
  Fra le alternative, invece, la offre il 42–56%, e quelle mosse sono per lo più perse
  secondo il database oppure restano aperte.
- **Il lavoro sprecato non è su mosse cattive.** Le mosse confutate o perse per il
  database costano l'1–4% delle alternative. Il 68–93% sta su mosse plausibili lasciate
  aperte, mai dimostrate né confutate. Un filtro «mosse non perdenti» serve a poco; un
  oracolo dovrebbe dire quale mossa plausibile si chiude a costo minore.
- **Proposta.** Il margine di un ordine realistico sull'ordine attuale è di circa 4–10
  punti delle espansioni, nell'ipotesi ottimistica. Per ottenerlo servirebbe una
  politica una alla volta, già misurata negativa. Non conviene un esperimento del
  gestore su questa base (sezione 6).
- **Kingsrow come oracolo (sezione 8).** Il motore di Kingsrow, a 1 secondo per mossa, è
  l'ordine migliore di tutti. Mette per prima una mossa che chiude in 47 nodi su 74, e
  risparmia il 61–76% del costo delle alternative contro il 46–63% dell'ordine del gestore:
  12–19 punti della corsa in più. Copre però solo il 28–44% della distanza fra l'ordine del
  gestore e l'ordine perfetto, e 10 secondi non danno nulla in più di 1 secondo.

## 1. Che cosa è stato ricostruito

Per ogni corsa chiusa: il grafo del gestore G, la sequenza logica (quando ogni nodo entra
in G, quando ogni fatto diventa usabile), la prova finale (la composizione), il costo di
ogni lavoro e il punto in cui ogni nodo esce dalla prova. Fonti: l'ultima istantanea del
registro (nodi, lavori, esiti, fatti, verifiche, `figli.txt` di ogni lavoro, riferimenti
della composizione), la traccia (`consumo`, `divisione`, `lancio`, `fine`,
`espansioni_fisiche`), CONFIG.

**Controllo.** La composizione ricostruita cita esattamente gli stessi certificati della
composizione vera in **95 corse chiuse su 95**. Due regole del gestore servono per
arrivarci: un fatto vale solo quando il lavoro che lo produce è consumato; a parità di
nodo la composizione cita l'hash più piccolo fra i fatti usabili. Sulle corse con
contabilità il totale fisico coincide con `spreco.json`. Anche le catene della prova
coincidono con LAVORO_SPRECATO: 78,5 M su P16_1B, 69,0 M su L20_4_B.

| Insieme usato | Corse | Configurazione | Nodi X della prova con ≥2 mosse | Mosse per nodo |
|---|---|---|---:|---:|
| Scala | 36952 B1: L20_4_B, P14_0W, P16_0W, P16_1B, P18_4W, P18_0W | CONFIG 4 raccomandata, contabilità | 30 | 7,3 |
| Bersagli duri | 36983 AW_23_24_35-SL, 37016 AB_21_22_10-SL200 | CONFIG 8 (`consumo stima`, `linea dividi`), contabilità | 8 | 7,8 |
| Piloti | 29 uscite chiuse (36957, 36912, 36927, 36962, 36991) | CONFIG 4 raccomandata, uguale alla scala; senza contabilità | 36 (in 24 bersagli) | 8,1 |

Gli insiemi non si sommano: configurazioni e misure sono diverse.

- **Scala.** B2, 36896 e 36993 B1/V0 fanno gli stessi lavori di 36952 B1 (stessa impronta
  della lista delle decisioni; su P14_0W le corse gestore6 hanno un'altra impronta, con
  lo stesso numero di lavori). La quota fisica delle alternative varia di al più un
  punto fra queste copie. Non le conto due volte.
- **Altre corse chiuse.** F, SC e le corse SL della scala sono ricostruite ma non usate
  nelle tabelle: F cambia solo il lavoro fisico, SL sulla scala ripete B. Le varianti
  negative U, SLU, SLR e SCR sono in 6.3.
- **Non ricostruibile** (corsa aperta, senza istantanea finale):
  - piloti: AB_23_24_07, AW_23_24_35 (36957), BW_19_20_03, AW_19_20_28 (36912),
    AB_21_22_10 (36947), SAW_19_20_198, SAW_21_22_044, SAW_23_24_010, SAW_23_24_017,
    SBW_17_18_031, GAB_21_22_10, SAB_21_22_117;
  - piloti senza dati: SAB_19_20_105, SAB_21_22_127;
  - AB_21_22_10 e SAW_23_24_017 in 36983;
  - in 37014 le SLR e SCR aperte e P18_0W-SC;
  - SAW_23_24_017 in 37016.
- **Piloti senza nodi utili.** Cinque piloti chiusi (AW_19_20_26, AW_21_22_08,
  AW_21_22_34, SAW_21_22_071, GNB_19_20_033) non hanno nodi X divisi con almeno due
  mosse nella prova: lì l'ordine del gestore non conta.

**Il grafo del gestore è basso.** I nodi X della prova divisi dal gestore sono pochi:
1–7 per bersaglio sulla scala, 0–4 nei piloti. Sono però i nodi dove sta quasi tutto il
lavoro (sezione 5). Tutte le altre scelte di X avvengono dentro i lavori.

## 2. Come si misura

- **Nodo.** Un nodo X della prova (la composizione vi registra una `scelta`) con almeno
  due mosse, diviso dal gestore. Le sue mosse sono tutte in G.
- **Mossa della prova.** È la `scelta` della composizione: la prima mossa dimostrata
  nell'ordine di G alla chiusura. È *una* prova, non la più economica.
- **Costo di una mossa.** Le espansioni di ogni lavoro il cui nodo, risalendo per il
  primo genitore, passa per quella mossa. Per le alternative è la stessa attribuzione
  della sezione 3; per la mossa della prova comprende anche le alternative più in basso.
- **Unità di costo.** Tre unità:
  - fisiche: segmenti di esecuzione della traccia;
  - fisiche senza anticipi scartati: senza gli anticipi mai decisi o fermati come inutili.
    È il lavoro che F non toglie già;
  - logiche: le espansioni del resoconto di ogni lavoro, meno quelle del predecessore
    nella catena. È l'unica unità per i piloti.
- **Prima e dopo.** La spesa prima o dopo che la mossa della prova sia dimostrata si
  ottiene dalla sovrapposizione nel tempo con l'istante logico della dimostrazione:
  fatto consumato e nodo in G.
- **Esito di un'alternativa a fine corsa.** Si guardano tutti i fatti verificati del
  registro, consumati o no, e i certificati figli dei resoconti. Gli esiti possibili:
  - dimostrata;
  - confutata;
  - indizio: persa se il database ha ragione, o lavoro finito `PERDE_INDIZIO`;
  - aperta: lavorata ma senza verdetto;
  - mai lavorata.
- **Ordini.** Chiave più piccola prima. I pari merito sono risolti a caso: ranghi e
  risparmi sono attese. Il gestore li risolve con l'ordine di G, che è anche l'ordine in
  cui la composizione sceglie fra mosse dimostrate: usarlo favorirebbe per costruzione la
  mossa della prova. Gli ordini confrontati:
  - perfetto; casuale;
  - **gestore alla divisione**: i numeri (pn, dn) che la politica dà alle mosse quando il
    nodo è diviso. Sulla scala i nodi X nascono nella prima onda: tutte le mosse valgono
    (1, 1), quindi l'ordine è casuale. Alla radice dei piloti pn di una mossa è il numero
    di risposte dell'avversario: l'ordine coincide con «meno risposte»;
  - **sonda**: i numeri del *primo* lavoro di ogni mossa (o aggregati dai figli, se la
    mossa era già divisa). Niente tentativi successivi, niente fatti. Il costo della sonda
    è pagato da ogni ordine con sonda. Sonda, poi pn e dn insieme, solo pn, solo dn,
    oppure solo l'indizio del database («persa» per ultima);
  - **regola del responsabile**: prima le mosse dopo cui l'avversario deve prendere, poi
    meno pezzi alla fine della sequenza forzata, poi meno risposte. Anche le tre
    componenti da sole;
  - **regola rovesciata**: prima le mosse quiete, con molte risposte;
  - **materiale**: il materiale di X alla fine della sequenza forzata. Le prese si giocano
    finché sono obbligatorie: X sceglie la presa migliore per sé, l'avversario la
    peggiore per X. Le dame valgono 1,5;
  - **combinazioni** fissate in anticipo, non regolate su questi dati: filtro della sonda
    (mosse perse per la sonda o per il database per ultime), poi materiale, poi dn.
- **X prende / non prende.** Non distingue nulla dentro un nodo: le prese sono
  obbligatorie, quindi al nodo o tutte le mosse di X prendono o nessuna. X prende in 4,
  1 e 3 nodi dei tre insiemi.
- **Risparmio di un ordine.** Il costo delle alternative messe dopo la mossa della prova;
  quelle messe prima restano pagate.

## 3. Il tetto (punto 3)

Milioni di espansioni fisiche senza anticipi scartati. «Alternative» è il tetto
dell'ordine perfetto. Le colonne «risp.» danno il risparmio di ciascun ordine come quota
della corsa.

| Bersaglio | nodi | totale | alternative | quota | risp. gestore alla divisione | risp. gestore dopo la sonda | risp. regola del responsabile | risp. caso |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| L20_4_B | 1 | 1389 | 1320 | 95% | 37% | 59% | 37% | 48% |
| P14_0W | 7 | 1343 | 1183 | 88% | 44% | 64% | 54% | 44% |
| P16_0W | 3 | 440 | 320 | 73% | 36% | 25% | 3% | 36% |
| P16_1B | 5 | 409 | 331 | 81% | 40% | 34% | 52% | 40% |
| P18_0W | 7 | 455 | 417 | 92% | 46% | 53% | 42% | 46% |
| P18_4W | 7 | 508 | 402 | 79% | 40% | 20% | 34% | 40% |
| **scala** | 30 | 4545 | 3973 | **87%** | 40% | 50% | 40% | 44% |
| AW_23_24_35 | 5 | 52075 | 47685 | 92% | 30% | 34% | 30% | 46% |
| AB_21_22_10 | 3 | 82635 | 80376 | 97% | 78% | 41% | 54% | 49% |
| **duri** | 8 | 134709 | 128061 | **95%** | 60% | 38% | 45% | 48% |
| **piloti** (logiche) | 36 | 193809 | 178215 | **92%** | 49% | 44% | 46% | 46% |

Con gli anticipi scartati inclusi, il tetto della scala sale al 94% (8892 M su 9465 M).
La differenza è quasi tutta P14_0W: lì gli anticipi sono 3,0·10⁹ e F li toglie già.

**Perché più del «95% / circa metà» della contabilità.** La contabilità mette prima
altre categorie: anticipi scartati, lavoro prima di una divisione. Qui conta il posto nel
grafo. Su AW_23_24_35 il 94% fisico fuori dalla prova si divide così: 50% «alternative
di X», 26% anticipi scartati, 18% prima della divisione. Tutto sta sotto mosse di X non
usate: con l'ordine perfetto sparirebbe anche questo.

**Sintesi: espansioni risparmiate, in % della corsa.**

| Ordine | scala | duri | piloti |
|---|---:|---:|---:|
| perfetto (tetto) | 87% | 95% | 92% |
| casuale | 44% | 48% | 46% |
| gestore alla divisione | 40% | 60% | 49% |
| gestore dopo la sonda | 50% | 38% | 44% |
| solo dn (sonda) | 62% | 50% | 37% |
| indizio del database (sonda) | 42% | 46% | 45% |
| regola del responsabile | 40% | 45% | 46% |
| solo presa obbligata | 36% | 31% | 41% |
| solo meno pezzi | 36% | 31% | 46% |
| solo meno risposte | 40% | 46% | 44% |
| regola rovesciata (mosse quiete) | 47% | 49% | 48% |
| materiale dopo la sequenza | 44% | 65% | 59% |
| filtro (sonda) + materiale | 42% | 63% | 58% |
| filtro (sonda) + materiale + dn | 50% | 53% | 59% |

Scala e duri: fisiche senza anticipi scartati. Piloti: logiche. Con le logiche la scala dà
gli stessi numeri a ±5 punti.

## 4. Dove sta la mossa della prova (punto 1) e che cosa costano le altre (punto 2)

**Per nodo.** «Prima» è la quota dei nodi in cui la mossa della prova è prima
nell'ordine. «Risp.» è la parte del costo delle alternative che l'ordine risparmia.

| Ordine | scala: prima | scala: risp. | duri: prima | duri: risp. | piloti: prima | piloti: risp. |
|---|---:|---:|---:|---:|---:|---:|
| casuale | 18% | 50% | 17% | 50% | 15% | 50% |
| gestore alla divisione | 18% | 46% | 12% | 63% | 29% | 53% |
| gestore dopo la sonda | 9% | 57% | 12% | 40% | 33% | 48% |
| solo pn (sonda) | 9% | 57% | 12% | 40% | 33% | 48% |
| solo dn (sonda) | 58% | 70% | 0% | 53% | 38% | 40% |
| indizio del database (sonda) | 21% | 48% | 17% | 48% | 15% | 49% |
| regola del responsabile | 5% | 46% | 12% | 47% | 6% | 50% |
| solo presa obbligata | 4% | 42% | 14% | 33% | 5% | 44% |
| solo meno pezzi | 5% | 42% | 12% | 32% | 6% | 50% |
| solo meno risposte | 5% | 46% | 14% | 48% | 6% | 48% |
| regola rovesciata (mosse quiete) | 22% | 54% | 8% | 52% | 15% | 52% |
| materiale dopo la sequenza | 23% | 51% | 22% | 68% | 26% | 64% |
| filtro (sonda) + materiale | 26% | 48% | 22% | 66% | 26% | 63% |
| filtro (sonda) + materiale + dn | 48% | 57% | 0% | 56% | 53% | 64% |

Il rango medio della mossa della prova è 4,2–4,6 col caso e 4,9–5,8 con la regola del
responsabile; il materiale lo porta a 3,1–3,4. La distribuzione completa dei ranghi è in
`tabelle.md` (sezione 7).

**Quanto è stabile.** Risparmio per bersaglio, contro il caso:

- il **materiale** fa meglio del caso in 23 piloti su 24 (nessuno peggio), in 5 bersagli
  della scala su 6 e in 2 duri su 2;
- la regola del responsabile fa meglio in 11 piloti e peggio in 12; sulla scala meglio
  in 2 e peggio in 4;
- «solo dn» dopo la sonda è forte sulla scala (6 su 6) ma uguale al caso nei piloti (12
  e 12) e nullo sui duri;
- il risparmio totale dipende da pochi nodi grandi: nei piloti quattro bersagli hanno
  il 74% delle alternative.

**Che cosa sono costate le altre mosse.** Unità come sopra.

| Esito dell'alternativa | scala: mosse | scala: costo | duri: mosse | duri: costo | piloti: mosse | piloti: costo |
|---|---:|---:|---:|---:|---:|---:|
| dimostrata | 16 | 7% | 7 | 30% | 15 | 6% |
| confutata | 0 | 0% | 0 | 0% | 0 | 0% |
| indizio (persa per il database) | 69 | 4% | 3 | 2% | 38 | 1% |
| aperta | 104 | 89% | 44 | 68% | 202 | 93% |
| mai lavorata | 0 | 0% | 0 | 0% | 2 | 0% |

- **Le aperte.** Con almeno 256 M nel sottoalbero: 3 sulla scala, 39 sui duri, 86 nei
  piloti.
- **Prima della mossa della prova.** Quasi tutta la spesa sulle alternative avviene
  prima che la mossa della prova sia dimostrata: 96% sulla scala, 97% sui duri, 99% nei
  piloti. Con gli anticipi scartati inclusi, sulla scala la quota scende al 48%: gli
  anticipi corrono dopo, e F li toglie.
- **Più di una mossa buona.** Un'altra mossa è dimostrata in 11 nodi su 30 (scala), 5 su
  8 (duri), 12 su 36 (piloti). Delle alternative dimostrate, 5 su 16, 2 su 7 e 8 su 15
  sono costate meno della mossa della prova: la prova trovata non è la più economica.

## 5. La regola sceglie mosse sicure? (punto 4) Dove sta lo spreco? (punto 5)

**La prima mossa di ogni ordine**, conteggi attesi sui pari merito. La colonna di
destra dà quanto la corsa ha speso sotto le prime mosse non buone. È ciò che una
politica una alla volta pagherebbe almeno, prima di passare alla mossa successiva.

| Insieme, ordine | = prova | altra dimostrata | confutata o indizio | aperta ≥256 M | aperta <256 M | costo delle prime mosse non buone |
|---|---:|---:|---:|---:|---:|---:|
| scala (30), regola del responsabile | 1,5 | 2,5 | **19,8** | 0 | 6,2 | 230 M (6% delle alternative) |
| scala, gestore dopo la sonda | 2,6 | 4,7 | 8,5 | 0 | 14,2 | 562 M |
| scala, materiale | 6,9 | 3,6 | 4,5 | 0,1 | 14,8 | 563 M |
| duri (8), regola del responsabile | 1,0 | 0 | 1,0 | 5,0 | 1,0 | 7097 M (6%) |
| duri, materiale | 1,7 | 1,4 | 0,2 | 4,2 | 0,5 | 7252 M |
| piloti (36), regola del responsabile | 2,3 | 0,5 | 8,7 | **10,0** | 14,5 | 9009 M (5%) |
| piloti, gestore dopo la sonda | 12,0 | 1,5 | 5,0 | 7,5 | 10,0 | 10495 M |
| piloti, materiale | 9,4 | 2,0 | 2,2 | 9,0 | 13,2 | 16635 M |

- **Sulla scala.** La prima mossa della regola è persa per il database (o confutata) in
  2 nodi su 3. Costa poco: il lavoratore lo vede presto.
- **Sui duri e nei piloti.** La prima mossa della regola resta più spesso aperta dopo
  oltre 256 M: è l'«abbandonata dopo un budget grande».
- **Perché.** La mossa della prova offre una presa all'avversario in 2 nodi su 30, 2 su
  8 e 7 su 36. Fra le alternative la offre il 42%, 56% e 42%. Di queste mosse, sono perse
  per il database il 59% sulla scala, il 10% sui duri e il 23% nei piloti; quasi tutte le
  altre restano aperte.

**Dove sta il lavoro delle alternative** (quota del loro costo):

| | scala | duri | piloti |
|---|---|---|---|
| profondità del nodo X | 0: 33% (L20); 1: 67% | 2: 89%; ≥3: 11% | 0 (radice): 84%; 2: 16%; ≥3: 1% |
| mosse di X | 2: 0%; 3–6: 31%; 7–9: 20%; ≥10: 49% | 2: 2%; 7–9: 13%; ≥10: 84% | 2–6: 0%; 7–9: 62%; ≥10: 38% |
| pezzi | ≤16: 46%; 17–20: 54% | 17–20: 65%; 21–24: 35% | 17–20: 55%; 21–24: 45% |

Lo spreco sta in cima a G, nei nodi X con 7–12 mosse. Lì un ordine conterebbe di più.
Nei nodi con due mosse non c'è quasi nulla. Il numero di pezzi non separa nulla.

## 6. La risposta

### 6.1 Quanto si può risparmiare

- **Tetto.** L'ordine perfetto toglie l'87% delle espansioni della scala (94% con gli
  anticipi scartati), il 95% dei duri e il 92% dei piloti. È un limite superiore per tre
  ragioni:
  - suppone che i core siano usati sotto la mossa scelta, ed è questo che è mancato in
    U e SLU (slot liberi dal 29% al 62–79% su L20);
  - suppone che la mossa scelta costi da sola quanto è costata in parallelo;
  - prende la prova trovata, non la più economica.
- **Ordini realistici.** Il caso toglie il 44–48% della corsa. Gli ordini realistici
  stanno quasi tutti fra il 36% e il 65%:

| Ordine | scala | duri | piloti |
|---|---:|---:|---:|
| ordine del gestore alla divisione | 40% | 60% | 49% |
| gestore dopo la sonda | 50% | 38% | 44% |
| regola del responsabile | 40% | 45% | 46% |
| materiale dopo la sequenza | 44% | 65% | 59% |
| filtro + materiale + dn | 50% | 53% | 59% |

### 6.2 La regola del responsabile

- **Non è migliore dell'ordine del gestore**: 40 contro 40 (scala), 45 contro 60 (duri),
  46 contro 49 (piloti). Nel rango è l'ordine peggiore: mette prima la mossa della prova
  nel 5–12% dei nodi, contro il 15–18% del caso.
- **Le componenti.**
  - La presa obbligata e i meno pezzi portano il danno: mettono in testa i sacrifici. Da
    sole tolgono il 31–46% della corsa, mai più del caso.
  - Le meno risposte sono neutre. Alla radice dei piloti sono già l'ordine del gestore.
  - Nessuna componente porta un guadagno.
- **Il segno utile è il contrario.** Prima le mosse che non cedono materiale: meglio
  del caso in 30 bersagli su 31 dove c'è differenza. La regola rovesciata (mosse quiete
  prima) è appena sopra il caso.

### 6.3 Le varianti una alla volta come registro

U, SLU, SLR e SCR seguono l'ordine dei numeri del gestore. Dimostrano con le stesse mosse
di B in tutti i nodi comuni di L20, P16_0W e P16_1B, e in 5–6 su 7 su P18. Le alternative
restano l'88–97% del lavoro fisico e il totale cresce (P18_0W 1,5–3,0 G contro 0,9 G).
Con l'ordine del gestore la prima mossa provata è spesso sbagliata: sulla scala il
gestore alla divisione mette prima la mossa della prova nel 18% dei nodi.

### 6.4 Che cosa dovrebbe aggiungere un oracolo

- **Il divario.** Dal miglior ordine realistico (circa 50% della corsa sulla scala, 59–65%
  sui duri e nei piloti) al tetto (87–95%) restano **30–40 punti della corsa**.
- **Non basta un filtro di sicurezza.** Le mosse perse o confutate costano l'1–4% delle
  alternative: un filtro «mosse non perdenti», anche perfetto, toglierebbe solo quelle.
  Il costo sta sulle mosse plausibili lasciate aperte (68–93%).
- **Che cosa servirebbe.** Un oracolo utile dovrebbe ordinare le mosse quiete secondo il
  costo per chiuderle, non secondo il valore. Spesso le mosse buone sono più di una:
  delle 38 alternative dimostrate, 15 sono costate meno della mossa della prova.
- **Dove.** Nodi in cima a G con 7–12 mosse, 17–24 pezzi: la radice dei piloti, la
  profondità 2 dei duri.

### 6.5 Proposta

**Il margine è troppo piccolo per un esperimento del gestore basato sull'ordine.**

- **Il guadagno possibile.** Il materiale guadagna 4–10 punti delle espansioni
  sull'ordine attuale (scala +4, duri +5, piloti +10) e 0–17 punti sul caso. «Solo dn»
  dopo la sonda arriva a +22 sulla scala, ma non regge sugli altri due insiemi.
- **A quali condizioni.** Anche questo vale solo nell'ipotesi ottimistica, e solo
  trattenendo le alternative. Trattenerle è stato misurato negativo quattro volte: core
  fermi, anticipi buttati, tempo raddoppiato.
- **Il primo colpo.** Con il materiale la prima mossa è quella della prova nel 22–26% dei
  nodi; con la combinazione, al più nella metà. Nella maggior parte dei nodi una politica
  sequenziale proverebbe ancora più mosse una dopo l'altra.

Se si vuole comunque una misura economica e senza rischio di stallo, l'unico segnale di
segno costante è il materiale. L'esperimento possibile:

- **Che cosa.** Usare «materiale di X dopo la sequenza forzata» come secondo criterio
  della politica ai nodi X, dopo (pn, dn) e prima dell'ordine di G. È il caso della prima
  onda, dove tutti i numeri sono pari. Il parallelismo resta lo stesso.
- **Dove.** La scala di sei bersagli e i 24 piloti chiusi con nodi utili.
- **Che cosa misurare.** Espansioni fisiche, `alternative_x`, tempo, stessi esiti e
  certificati `VALIDO`.
- **Soglia.** Quella del metro: −10% espansioni e −5% tempo.

Mi aspetto poco: con 28 slot quasi tutte le mosse partono comunque. Il passo che conta è
un oracolo del costo, che oggi non c'è.

## 7. Che cosa i dati non dicono

- **Una prova sola.** È stata trovata una prova per bersaglio. Le alternative aperte non
  hanno verdetto: non sappiamo se tenevano.
- **Il controfattuale non è misurato.** Il costo di una mossa provata da sola, con tutti
  i core, non è nei dati. I risparmi contano espansioni, non tempo.
- **Campione piccolo.** 74 nodi in tutto, e pochi nodi grandi dominano le somme. Le
  combinazioni sono esplorative: vanno confermate su altri bersagli.
- **Piloti in unità logiche.** Niente anticipi; i lavori in volo alla chiusura senza
  resoconto non sono contati. Sulla scala logiche e fisiche senza anticipi danno gli
  stessi ordinamenti.
- **Attribuzione per primo genitore.** Una trasposizione può essere contata sotto la
  mossa sbagliata. I nodi sotto un'alternativa con più genitori sono 0 su 334 nodi di G
  sulla scala, 55 su 1186 sui duri e 147 su 2633 nei piloti.
- **Le varianti U/SLU.** CONFIG non registra l'opzione `--alternative`, il cui codice non
  è nell'albero: le leggo solo come registro.
- **Il database.** Nei nodi di G non ci sono foglie del database: gli unici indizi del
  database sono gli `INDIZIO` dei resoconti dei lavori.

## 8. Kingsrow come oracolo

**Le risposte del motore sono indizi.** Ordinano le mosse da provare; nessun certificato,
nessun fatto e nessuna verifica della catena della prova dipende da esse.

### 8.1 Che cosa è stato eseguito e come

- **Il motore.** Kingsrow Italian 1.19e, non modificato, caricato dove si trova, sul PC
  Windows del proprietario del progetto, che lo ha autorizzato solo per questo esperimento.
  Lo ha eseguito il coordinatore; questo lavoro ha scritto gli strumenti e letto i registri.
- **I file.** Prima di ogni caricamento il programma controlla due impronte SHA-256:
  - `egdb64.dll` `eb3dadda930cd4215f8c658c1683bbecd38391953aacfd2ff2c39f40b7d772f3`;
  - `engines\kr_italian64.dll` `91fbbd16ce36c2997493318b3ee9872bd564930d3fd6c2586d1bb82442e05de3`.
- **Solo l'interfaccia documentata di CheckerBoard:** `getmove` ed `enginecommand`. Nessuna
  altra funzione esportata, nessun disassemblaggio, nessun installatore, nessuna rete.
- **Impostazioni:** libro d'apertura spento (`set book 0`), hash 256 MB, un thread di
  ricerca, database 2–8 pezzi acceso (`set enable_wld 1`, cache 256 MB), `info 0`, e
  `set gamehist <FEN>` prima di ogni ricerca, come fa CheckerBoard.
- **Il punteggio.** Per ogni mossa di X il motore valuta la posizione dopo la mossa, con
  l'avversario al tratto. Il punteggio è letto dalla riga di stato («value=…»), girato
  dal punto di vista di X. Budget di 1 s e di 10 s per posizione.
- **Il programma.** `tools/ordine_mosse/kingsrow_guida.py`, che rifiuta di partire senza
  `--eseguo-kingsrow` e senza le due impronte. Ogni motore gira in un processo figlio a
  priorità bassa, legato a una CPU logica, con un limite di tempo per chiamata; il figlio
  viene ucciso se supera il limite o si blocca. Ogni chiamata è registrata in
  `_libro_carico/ordine_mosse/kingsrow/` (escluso da git).
- **Effetti sul PC.** Nessun file creato nelle cartelle del motore. Il registro che il
  motore dichiara di scrivere in `Documenti\Ed Gilbert` non è stato creato.
- **Il lotto.** 574 posizioni (le mosse di X dei 74 nodi, senza doppioni), a 1 s e a 10 s,
  più 20 chiamate di controllo. 1168 chiamate tutte riuscite. Circa 80 minuti di ricerca,
  26 minuti di parete.

**Due tratti diversi.** Le prime 443 chiamate (le 20 di controllo e 423 a 1 s) sono state
fatte con un motore solo; le altre 725 con quattro motori insieme (`--paralleli 4`), su
quattro core fisici distinti. Con quattro motori ogni ricerca è andata a circa metà
velocità:

| budget | motori | chiamate | profondità nominale mediana | profondità media delle foglie | migliaia di nodi al secondo |
|---:|---:|---:|---:|---:|---:|
| 1 s | 1 | 423 | 20 | 17,7 | 2108 |
| 1 s | 4 | 151 | 18 | 16,6 | 1133 |
| 10 s | 4 | 574 | 23 | 20,4 | 1090 |

Le cause sono cache e memoria condivise, i limiti termici e il PC in uso. Quindi i
«10 secondi» valgono circa 5 secondi di un motore solo, e 151 posizioni a 1 s sono state
cercate circa due mosse meno a fondo delle altre. I tempi di parete dei due tratti non si
confrontano. Sulla conclusione pesa poco: 1 s e 10 s danno lo stesso risultato (8.4).

### 8.2 Le convenzioni, validate prima di ogni conclusione

| Controllo | Risultato |
|---|---|
| Tipo di gioco | `get gametype` = 22, italiana |
| Numerazione | `get movelist` dà le nostre mosse con la nostra numerazione (posizione iniziale e tre prese obbligate) |
| Damiera | sedici combinazioni provate (8 simmetrie × 2 convenzioni di colore). Passa solo `board[colonna][riga]` con riga 0 dal lato del Nero, Bianco = Bianco (t4n), più la sua equivalente girata con i colori scambiati: mossa legale e forzata in 65 posizioni su 65, risposte speculari in 32 coppie su 32. Le altre sono «Illegal position.» |
| Segno | positivo = buono per il Nero, chi muova (come dice la guida del motore): 40 posizioni su 40 con due pedine in più o in meno; mediane +2723 e −2717 (oltre ±2000 = vittoria vista) |
| Libro d'apertura (indipendente) | 100 posizioni del libro decodificato, libro spento: segno concorde 50 su 50 dove il libro vale almeno 30, Spearman 0,919, Pearson 0,452 |

- **La pendenza contro il libro (0,054) non è una scala.** È trascinata dagli estremi: il
  libro arriva a ±2047, il motore dà oltre ±2000 alle vittorie viste. La scala è quella
  della guida: 100 = una pedina. Conta l'accordo dei ranghi.
- **Le forme delle risposte nel lotto:** 1145 punteggi esatti e 3 limiti (`value<`), tutti
  a 10 s e tutti su alternative. Ho usato il limite come punteggio approssimato. In tutti
  e tre i nodi la prima mossa di Kingsrow è comunque la mossa della prova: nessun risultato
  «prima mossa» cambia.
- **Le diagnosi prima del lotto.** Senza la cartella del motore come cartella di lavoro,
  ogni ricerca si fermava per un accesso non valido: il motore non trova i suoi pesi.
  Con `info 3` (tempo esatto) il motore dà limiti invece di punteggi. Il programma usa
  quindi la cartella del motore e `info 0`.

### 8.3 Le tabelle

**Per nodo e per corsa.** Stessi 74 nodi, stesse corse, stesse unità delle sezioni 3–4.
«Risp. alt.» è la quota del costo delle alternative che l'ordine risparmia; «risp. corsa»
la stessa cosa come quota di tutte le espansioni della corsa.

| Ordine | scala: prima | scala: risp. alt. | scala: risp. corsa | duri: prima | duri: risp. alt. | duri: risp. corsa | piloti: prima | piloti: risp. alt. | piloti: risp. corsa |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| perfetto | 100% | 100% | 87% | 100% | 100% | 95% | 100% | 100% | 92% |
| casuale | 18% | 50% | 44% | 17% | 50% | 48% | 15% | 50% | 46% |
| gestore alla divisione (attuale) | 18% | 46% | 40% | 12% | 63% | 60% | 29% | 53% | 49% |
| regola del responsabile | 5% | 46% | 40% | 12% | 47% | 45% | 6% | 50% | 46% |
| materiale dopo la sequenza | 23% | 51% | 44% | 22% | 68% | 65% | 26% | 64% | 59% |
| filtro (sonda) + materiale + dn | 48% | 57% | 50% | 0% | 56% | 53% | 53% | 64% | 59% |
| **Kingsrow 1 s** | 48% | **61%** | **53%** | 62% | **76%** | **72%** | 49% | **74%** | **68%** |
| **Kingsrow 10 s** | 45% | 61% | 54% | 54% | 74% | 70% | 47% | 76% | 70% |

Kingsrow con il materiale come secondo criterio dà gli stessi numeri: i punteggi sono quasi
mai pari.

**La prima mossa di Kingsrow e le mosse che chiudono.**

| budget | nodi | prima = mossa della prova | prima = un'altra mossa che chiude | prima = una mossa che chiude | rango medio della mossa della prova |
|---:|---:|---:|---:|---:|---:|
| 1 s | 74 | 38 | 9 | **47** | 2,32 |
| 10 s | 74 | 37 | 7 | 44 | 2,35 |

Per insieme, a 1 s: scala 20 su 30, duri 6 su 8, piloti 21 su 36 (rango medio 2,05, 1,88 e
2,65; il caso dà 4,2–4,6). Quando la prima scelta non chiude è quasi sempre una mossa
lasciata aperta: 9 + 1 sulla scala, 2 sui duri, 14 nei piloti. Non è mai una mossa persa
per il database.

**Per fascia di pezzi e per colore di X** (i tre insiemi insieme; quota dei nodi):

| Gruppo | nodi | caso: prima | gestore: prima | Kingsrow 1 s: prima | Kingsrow 10 s: prima | Kingsrow 1 s: risp. alt. | caso: risp. alt. |
|---|---:|---:|---:|---:|---:|---:|---:|
| ≤16 pezzi | 15 | 18% | 18% | 57% | 57% | 51% | 50% |
| 17–20 pezzi | 35 | 17% | 29% | 37% | 33% | 72% | 50% |
| 21–24 pezzi | 24 | 15% | 16% | 65% | 60% | 79% | 50% |
| X = Bianco | 58 | 17% | 27% | 52% | 47% | 77% | 50% |
| X = Nero | 16 | 16% | 6% | 44% | 47% | 69% | 50% |

Sotto i 16 pezzi Kingsrow mette prima la mossa della prova nel 57% dei nodi, ma il
risparmio resta quello del caso (51%): lì le alternative che sceglie per prime pesano quanto
quelle che scarta. I dati non dicono perché. Non c'è una differenza netta fra i colori; 16
nodi col Nero sono pochi.

**Le candidate entro un margine dal migliore** (1 s; 100 = una pedina):

| Insieme | margine | candidate per nodo (su mosse) | prova dentro | almeno una mossa che chiude dentro | risp. alt. |
|---|---:|---:|---:|---:|---:|
| scala | 5 | 1,5 su 7,3 | 18/30 | 24/30 | 64% |
| scala | 20 | 2,3 su 7,3 | 23/30 | 25/30 | 53% |
| duri | 5 | 1,6 su 7,8 | 7/8 | 7/8 | 86% |
| duri | 20 | 3,1 su 7,8 | 7/8 | 8/8 | 79% |
| piloti | 5 | 1,5 su 8,1 | 19/36 | 23/36 | 74% |
| piloti | 20 | 2,6 su 8,1 | 26/36 | 26/36 | 78% |

Un oracolo che dice «queste due vanno bene, lascia le altre» tiene in media 1,5–2,6 mosse
su 7–8. Contiene una mossa che chiude in 54 nodi su 74 con margine 5, in 59 con margine 20.

**Il motore separa gli esiti delle alternative?** Distanza dal migliore a 1 s, mediana:

| Esito | scala | duri | piloti |
|---|---:|---:|---:|
| mossa della prova | 2 | 0 | 4 |
| altra mossa dimostrata | 10 | 42 | 30 |
| persa per il database | 152 | 92 | 213 |
| aperta, costosa (≥256 M) | 0 (3 mosse) | 36 | 44 |
| aperta, meno costosa | 42 | 48 | 50 |

- **Le mosse perse le scarta tutte**, a più di 20 punti dal migliore. Erano già economiche.
- **Le alternative aperte e costose** stanno in mediana a 36–44 punti, meno di mezza
  pedina. Il 20–33% è entro 20 punti dal migliore: per il motore sono mosse plausibili.
  Nessun ordine «per qualità» le evita tutte.

**Il controllo di `allscores`.** Una ricerca sul nodo stesso dà il punteggio di tutte le
mosse in una volta. Con il segno «buono per il Nero» la classifica coincide con quella di
una chiamata per mossa (Spearman 0,74–1,00; stessa prima mossa in 18 nodi su 20). È
stato solo un controllo; le tabelle usano una chiamata per mossa.

### 8.4 1 secondo contro 10 secondi

Il guadagno è già tutto a 1 s. Sulle alternative 61% contro 61% (scala), 76% contro 74%
(duri), 74% contro 76% (piloti); la prima mossa chiude in 47 nodi a 1 s e 44 a 10 s.
I punteggi delle mosse a 1 s e a 10 s hanno Spearman 0,99; la prima scelta è la stessa in
61 nodi su 74. Con la riserva di 8.1 (i «10 s» valgono circa 5 s di un motore solo), più
tempo non migliora l'ordine. Per una campagna l'oracolo costa quindi circa 1 s di un core
per mossa, 7–8 s per nodo diviso.

### 8.5 Che cosa ci si può aspettare sul gestore

- **Il guadagno, ottimistico.** Se il gestore provasse per prima la mossa preferita da
  Kingsrow e aprisse le altre solo se questa fallisce, e se i core restassero tutti usati,
  sui nodi osservati risparmierebbe:
  - in % della corsa: 53% contro 40% sulla scala, 72% contro 60% sui duri, 68% contro 49%
    nei piloti, cioè **12–19 punti** in più dell'ordine attuale;
  - in espansioni: circa 0,6 G sulle 4,5 G della scala (fisiche senza anticipi),
    16 G sulle 135 G dei duri, 37 G sulle 194 G dei piloti (logiche).
- **Il resto resta un tetto.** Fra Kingsrow e l'ordine perfetto restano 34, 23 e 24 punti
  della corsa: in 27 nodi su 74 la prima scelta del motore non chiude.
- **Le cautele:**
  - **solo corse chiuse.** Le uscite che oggi non chiudono non sono nel campione; su di
    loro questa analisi non dice nulla, né in meglio né in peggio;
  - **solo i nodi X della prova che il gestore ha diviso.** I nodi fuori dalla prova finale
    e le scelte di X dentro i lavori non sono osservati;
  - **una prova sola per corsa.** Le alternative aperte non hanno verdetto: una mossa
    lasciata aperta e preferita da Kingsrow potrebbe chiudere, o no;
  - **il controfattuale non è misurato.** Il costo di una mossa provata da sola, con tutti
    i core sotto di lei, non è nei dati; i tempi di parete nemmeno. Le varianti una alla
    volta (U, SLU, SLR, SCR) hanno mostrato che trattenere le alternative lascia core fermi
    e butta lavoro di anticipo;
  - **campione piccolo:** 74 nodi, e pochi nodi grandi pesano molto nelle somme.
- **Che cosa significa per un esperimento.** L'oracolo dà una lista corta (1,5–2,6 mosse su
  7–8 entro 5–20 punti) che contiene una mossa che chiude in 7–8 nodi duri su 8, in 24–25
  su 30 della scala e in 23–26 su 36 dei piloti. Un esperimento sensato nel gestore non tratterrebbe tutte le
  alternative. Darebbe prima i core alle mosse entro il margine, e alle altre solo i core
  liberi. Va misurato in tempo di parete, non solo in espansioni, sugli stessi bersagli
  chiusi e su alcune uscite oggi aperte.

### 8.6 Usarlo in una campagna (nota, nulla avviato)

- **Sul cluster.** Kingsrow è una DLL per Windows: lì servirebbe Wine dentro un
  contenitore. L'utente ha deciso di farlo. La preparazione (ospite, contenitore, script,
  validazione) è in `docs/KINGSROW_SUL_CLUSTER.md`; nulla è ancora scaricato né lanciato.
- **In alternativa, sul PC.** Le valutazioni si possono calcolare in anticipo per le sole
  posizioni di X dello scheletro (le uscite note): circa 1 s per mossa. Le posizioni che il
  gestore crea dividendo i nodi durante la corsa non sono note in anticipo; per quelle
  servirebbe il motore durante la corsa.
- **In ogni caso** i punteggi restano indizi d'ordine, fuori dalla catena dei certificati.

### 8.7 La seconda, la terza, la quarta mossa di Kingsrow

**La domanda.** Invece della mossa migliore per il motore, conviene provare per prima la
seconda, la terza o la quarta? Una mossa che semplifica potrebbe arrivare prima al
database anche se il motore la mette terza.

**La risposta, secca: no.** Nodo per nodo la prima di Kingsrow costa meno delle altre in
quattro casi su sei. La mossa che chiude più economica non è sempre la prima, ma non sta a
un rango fisso e nessuna caratteristica semplice la riconosce. I dati però sono pochi:
solo 28 nodi su 74 hanno due mosse che chiudono note.

**Il modello del costo pagato al nodo.** Si prova per prima la k-esima, poi le altre
nell'ordine di Kingsrow, fino alla prima mossa che chiude; si paga il costo osservato di
ogni mossa provata. È un modello diverso dalla metrica di 8.3, perché qui anche un'altra
mossa che chiude conta come successo, con il suo costo. Le mosse aperte non hanno verdetto,
quindi c'è una forchetta:
- **pessimista:** la mossa aperta non chiude e il suo costo, che è parziale, è sprecato;
- **ottimista:** si escludono i nodi in cui la k-esima è aperta.

Tutto a 1 s; a 10 s il quadro è lo stesso, con le differenze dette sotto.

**Che cosa c'è a ogni rango** (i tre insiemi insieme, conteggi di nodi; per «5+» conteggi
di mosse):

| rango k | mossa della prova | altra che chiude | aperta | persa | meno di k mosse |
|---|---:|---:|---:|---:|---:|
| 1 | 38 | 9 | 27 | 0 | 0 |
| 2 | 8 | 9 | 53 | 4 | 0 |
| 3 | 13 | 6 | 47 | 0 | 8 |
| 4 | 5 | 6 | 46 | 9 | 8 |
| 5+ (mosse) | 10 | 8 | 179 | 97 | — |

La prima chiude in 47 nodi su 74; la seconda in 17 su 74, la terza in 19 su 66, la quarta
in 11 su 66. Quando la mossa di rango k chiude, il suo costo mediano è circa quello della
più economica nota nel nodo (rapporto mediano 1,0–1,6). Fanno eccezione i duri dal rango 3
in giù: da 4 a 10 volte, e senza limite dove la più economica è stata dimostrata gratis.

**«Provo per prima sempre la k-esima»**: risparmio sul costo di tutte le mosse del nodo,
pessimista / ottimista (fra parentesi i nodi del caso ottimista):

| strategia | scala | duri | piloti |
|---|---|---|---|
| k = 1 (Kingsrow) | 59% / 79% (20) | 79% / 79% (6) | 77% / 92% (21) |
| k = 2 | 50% / 79% (10) | 89% / 87% (4) | 69% / 84% (7) |
| k = 3 | 65% / 90% (14) | 75% / 77% (2) | 72% / 63% (11) |
| k = 4 | 67% / 76% (15) | 66% / 71% (2) | 65% / 76% (11) |
| ordine casuale (atteso) | 52% | 60% | 53% |
| prima la più economica che chiude (tetto) | 88% | 91% | 90% |

- **Nei piloti** la prima di Kingsrow è la migliore in entrambi i casi e a entrambi i budget.
- **Sulla scala e sui duri** k = 2, 3 o 4 a volte vincono nel totale, ma i vincitori
  cambiano col budget: sulla scala a 10 s vince k = 4 con 78%; sui duri a 1 s vince k = 2,
  a 10 s k = 3. Sono somme di pochi nodi grandi. Il caso ottimista, poi, tiene da 2 a 21
  nodi.

**Lo stesso, nodo per nodo**, che non dipende dai nodi grandi:

| provo prima la | nodi | costa meno della prima | uguale | costa di più | dove entrambe hanno un verdetto: meno / uguale / di più |
|---|---:|---:|---:|---:|---|
| seconda | 74 | 11 | 21 | 42 | 4 / 1 / 9 |
| terza | 66 | 15 | 10 | 41 | 3 / 0 / 4 |
| quarta | 66 | 10 | 7 | 49 | 2 / 0 / 7 |

A 10 s: 15 / 20 / 39, 13 / 13 / 40 e 10 / 8 / 48.

**Dove sta la mossa che chiude più economica.** Nei 28 nodi con almeno due mosse che
chiudono, il suo rango Kingsrow è:

| | rango 1 | rango 2 | rango 3 | rango 4 o oltre |
|---|---:|---:|---:|---:|
| 1 s | 13 | 4 | 4 | 7 |
| 10 s | 9 | 7 | 6 | 6 |

La prima di Kingsrow:
- in 13 nodi è la più economica;
- in 7 chiude ma costa di più (2,8 volte in mediana);
- in 8 non chiude.

**Per la mossa della prova il rango non dice il costo.** Il suo costo è l'11–16% del costo
del nodo, al rango 1 come al rango 4 o oltre.

**L'ipotesi dell'utente, in parte vera.** La mossa che chiude più economica spesso non è la
prima di Kingsrow (15 nodi su 28 a 1 s, 19 su 28 a 10 s). Ma non sta a un rango fisso.
Scegliere sempre la seconda, la terza o la quarta perde più spesso di quanto vinca.

**Chi è la mossa economica quando non è la prima** (34 nodi, a 1 s):
- **pezzi alla fine della sequenza forzata:** uguali alla prima di Kingsrow in 27 nodi,
  meno in 5, di più in 2;
- **materiale:** uguale in 31;
- **risposte dell'avversario:** meno in 11, uguali in 18, di più in 5;
- **offre una presa:** in 9 nodi, contro 5 della prima di Kingsrow;
- **distanza dal primo:** entro 20 punti in 16 nodi su 34.

Non è una mossa «che semplifica»: quasi sempre ha gli stessi pezzi e lo stesso materiale.

**La regola combinata non aiuta.** «Fra le mosse entro N punti dal migliore, prima quella
con meno pezzi dopo la sequenza» è stata scelta guardando questi stessi dati, con il
rischio di adattarsi al campione. Non batte Kingsrow puro:

| | scala | duri | piloti |
|---|---:|---:|---:|
| Kingsrow puro | 61% | 76% | 74% |
| regola combinata, N = 5, 10 o 20 | 61% | 74–75% | 74% |

È la metrica di 8.3; con il modello pessimista la regola perde 0–3 punti.

**Fasce di pezzi.** Con 28 nodi a due mosse che chiudono, divisi per fascia, i numeri non
reggono; non li riporto.

**Che cosa i dati non possono dire.**
- **Il gestore non finisce le mosse.** Chiude un nodo di X appena una mossa chiude; le
  altre restano aperte con un costo parziale.
- **Mosse dimostrate gratis.** In 6 dei 28 nodi la mossa che chiude più economica è costata
  meno di 1 M nel suo sottoalbero: è stata dimostrata quasi gratis, dal lavoro di altri
  rami. Il suo costo «da sola» non è noto.
- **La misura che servirebbe.** Sugli stessi nodi, far correre ogni mossa di X fino alla
  chiusura o a un tetto fisso, una per una. Darebbe il costo vero di ogni mossa e quindi la
  risposta esatta per ogni rango. Richiede il cluster: è una proposta, non avviata.

### 8.8 Il costo «da sola» di ogni mossa (misura sul cluster)

**Perché.** La 8.7 non poteva rispondere: il gestore chiude un nodo appena una mossa
chiude, e le altre restano aperte con un costo parziale. Qui ogni mossa di X dei 74 nodi è
stata misurata da sola.

**Che cosa è stato eseguito.**
- **Il lavoro:** 37065, etichetta `ordine`, cpu04, 28 core, script
  `tools/ordine_mosse/cluster/da_sola.sh`, arrivato in fondo.
- **I bersagli:** 574, uno per mossa: la posizione dopo la mossa, con l'avversario al
  tratto e obiettivo «X non perde».
  - Prima del lancio è stato controllato che ogni posizione sia una mossa legale del suo
    nodo, col colore giusto, e che l'elenco coincida con le posizioni valutate da Kingsrow.
  - Nessuna ha 10 pezzi o meno: nessuna era già decisa dal database.
- **Il lavoro su ogni bersaglio:** un solo lavoro del risolutore (`risolvi`, modo indizi,
  opzioni del lavoratore della configurazione raccomandata, database 2–10).
- **Il tetto:** 10⁹ espansioni, in due stadi: 10⁸ per tutti, poi 10⁹ per i 333 bersagli
  ancora aperti.
  - A 10⁸ sarebbero rimaste senza verdetto quasi tutte le mosse che chiudono dei piloti e
    dei duri (dentro il gestore costano 171 M e 729 M in mediana).
  - I due stadi equivalgono a un tetto unico di 10⁹: 4 bersagli chiusi a 10⁸, rifatti a
    10⁹, danno le stesse espansioni, 4 su 4.
- **Che cosa conta:** solo il numero di espansioni. Nessuna ripetizione; i certificati non
  sono stati verificati.

**Esiti:**
- **chiude entro 10⁹:** 134 mosse;
- **persa per il database** (`PERDE_INDIZIO`): 154;
- **censurata:** 286, ancora aperte a 10⁹. Il loro costo è sconosciuto: si sa solo che è
  oltre 10⁹.

In 19 nodi su 74 (0 della scala, 5 dei duri, 14 dei piloti) nessuna mossa chiude da sola
entro il tetto. Il gestore li ha chiusi dividendo e usando 28 core; un lavoro solo non ci
riesce entro 10⁹.

**Da sola contro dentro il gestore.**
- **Scala: costi identici.** Lì ogni mossa era una foglia con un suo lavoro, e un lavoro
  deterministico con le stesse opzioni rifà la stessa ricerca: è anche un controllo della
  misura.
- **Duri e piloti.** Quando la mossa della prova chiude da sola, costa meno che nel gestore:
  129 M contro 729 M sui duri, 101 M contro 172 M nei piloti, in mediana. Ma 5 delle 8
  mosse della prova dei duri e 17 delle 36 dei piloti restano censurate.
- **Le mosse «dimostrate gratis» della 8.7**, quasi zero dentro il gestore, da sole costano
  0,1 M sulla scala (5 mosse), 169 M sui duri e 69 M nei piloti. Lì il gestore le aveva
  avute dal lavoro di altri rami.

**Per rango Kingsrow (1 s).** Quota delle mosse che chiudono da sola entro 10⁹:

| rango k | scala | duri | piloti | tutte (mosse che chiudono / mosse) |
|---|---:|---:|---:|---:|
| 1 | 90% | 38% | 42% | 45/74 |
| 2 | 67% | 0% | 22% | 28/74 |
| 3 | 58% | 14% | 24% | 24/66 |
| 4 | 46% | 0% | 18% | 18/66 |
| 5 o oltre | 6% | 3% | 8% | 22/294 |

Costo mediano, fra quelle che chiudono:
- **scala:** 7,8 M al rango 1, 11,8 M al rango 2, 18,0 M al rango 3, 14,9 M al rango 4;
- **piloti:** 95, 92, 101 e 162 M;
- **duri:** troppo poche mosse chiudono per dirlo.

**Provare una mossa alla volta, fino alla prima che chiude.** Una mossa censurata costa il
tetto e non chiude. «Rapporto» = costo / costo del tetto teorico (prima la mossa che chiude
più economica):

| strategia | scala | duri | piloti |
|---|---:|---:|---:|
| ordine di Kingsrow | 12,3 | 1,00 | 1,16 |
| prima la 2ª di Kingsrow | 18,8 | 1,08 | 1,21 |
| prima la 3ª | 21,8 | 1,06 | 1,18 |
| prima la 4ª | 18,2 | 1,08 | 1,22 |
| ordine attuale del gestore | 18,3 | 1,26 | 1,24 |
| ordine casuale (atteso) | 27,3 | 1,24 | 1,29 |
| prima la mossa della prova trovata dal gestore | 1,04 | 1,00 | 1,05 |

- **Sulla scala il rapporto è grande per una ragione sola.** Basta che la prima mossa
  provata non chiuda entro il tetto in 3 nodi su 30 per pagare 1 G ciascuno, contro 0,5 G
  del tetto di tutta la scala. È il rischio di provare una mossa alla volta.
- **La mossa della prova trovata dal gestore** è quasi sempre la mossa che chiude più
  economica (rapporto 1,00–1,05).

**Dove sta la mossa che chiude più economica.** Nei 55 nodi in cui almeno una mossa chiude
entro 10⁹, il suo rango Kingsrow è:

| rango | 1 | 2 | 3 | 4 | 5 o oltre |
|---|---:|---:|---:|---:|---:|
| nodi | 28 | 5 | 10 | 4 | 8 |

**Probabilità di chiudere secondo lo scarto dal primo di Kingsrow** (1 s, 100 = una pedina):

| scarto | mosse | chiude entro 10⁹ | persa | censurata | costo mediano se chiude (M) |
|---|---:|---:|---:|---:|---:|
| 0 | 78 | 59% | 0 | 32 | 43 |
| 1–10 | 68 | 37% | 1 | 42 | 57 |
| 11–20 | 40 | 32% | 0 | 27 | 90 |
| 21–50 | 107 | 22% | 12 | 71 | 87 |
| 51–100 | 110 | 15% | 25 | 68 | 24 |
| oltre 100 | 171 | 5% | 116 | 46 | 10 |

La mossa che chiude più economica è entro uno scarto S in 28 nodi (S = 0), 31 (S = 5),
36 (S = 10), 40 (S = 20) e 50 (S = 50), su 74. In 19 nodi nessuna mossa chiude.

**Risposta all'utente.** No: provare per prima la 2ª, la 3ª o la 4ª di Kingsrow non
avvicina al tetto più della 1ª.
- **Lo dicono le tre misure:** la 1ª chiude più spesso di ogni altro rango, è la mossa più
  economica nel 51% dei nodi che chiudono (28 su 55), e l'ordine di Kingsrow costa meno di
  ogni «prima la k-esima» in tutti e tre gli insiemi.
- **La 3ª** è la più economica in 10 nodi su 55, la 2ª in 5, la 4ª in 4.
- **Per tenere la più economica nel gruppo in metà dei nodi** serve uno scarto di circa 10
  punti (36 su 74); per due terzi circa 50 punti (50 su 74).

**Per il resto rimandi:** Kingsrow gira ora anche sul cluster sotto Wine (validazione
passata, ramo `opus/wine`); come si fa e come è stato validato è in
`docs/KINGSROW_SUL_CLUSTER.md` di quel ramo.

### 8.9 Dati per chi disegna la politica del gestore

**La tabella per mossa,** leggibile da programma: `_libro_carico/ordine_mosse/da_sola/mosse.tsv`
(fuori da git: le posizioni dei piloti vengono dal libro). Una riga per ognuna delle 574
mosse dei 74 nodi, con:
- insieme, corsa, nodo, X, mossa (posizione dopo la mossa);
- punteggio Kingsrow 1 s e 10 s, rango e scarto dal primo a 1 s;
- esito, costo e tetto da sola, pn e dn finali da sola;
- esito e costo dentro il gestore, con la sua unità;
- se è la mossa della prova;
- presa, pezzi dopo la sequenza, risposte e materiale (`caratteristiche.py`);
- numero di mosse del nodo.

La rigenera `analizza.py --da-sola _cluster/ordine`.

**Tre numeri per S = 0, 5, 10, 20, 50.** Costi da sola, in milioni di espansioni:
- **(a)** tutte le mosse entro S dal migliore di Kingsrow in parallelo, le altre mai;
- **(b)** lo stesso, ma quando una mossa del gruppo finisce senza chiudere il suo posto
  passa alla prossima nell'ordine di Kingsrow;
- **riferimento:** tutte le mosse in parallelo, con le stesse regole;
- **(c) il costo effettivo dei nodi nel gestore**, nella sua unità: fisiche senza anticipi
  per scala e duri, logiche per i piloti.

| Insieme | S | mosse nel gruppo per nodo | (a) costo | (a) nodi non chiusi | (b) costo | (b) nodi non chiusi | tutte in parallelo | (c) gestore |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| scala | 0 | 1,1 | 4500 | 3 | 6814 | 0 | 2749 | 4518 |
| scala | 5 | 1,5 | 1991 | 1 | 4121 | 0 | 2749 | 4518 |
| scala | 10 | 1,9 | 2248 | 1 | 4377 | 0 | 2749 | 4518 |
| scala | 20 | 2,3 | 2472 | 1 | 4601 | 0 | 2749 | 4518 |
| scala | 50 | 3,3 | 2332 | 0 | **2376** | 0 | 2749 | 4518 |
| duri | 0 | 1,0 | 5386 | 5 | 35397 | 5 | 38143 | 141788 |
| duri | 10 | 2,0 | 10858 | 5 | 35869 | 5 | 38143 | 141788 |
| duri | 50 | 4,8 | 23188 | 5 | 37198 | 5 | 38143 | 141788 |
| piloti | 0 | 1,1 | 23588 | 21 | 128892 | 14 | 123554 | 200491 |
| piloti | 10 | 2,0 | 38056 | 18 | 125875 | 14 | 123554 | 200491 |
| piloti | 50 | 4,3 | 77179 | 14 | **118566** | 14 | 123554 | 200491 |

(Righe complete, anche per S = 5 e 20, in `tabelle_da_sola.md`.)

**Come si legge.**
- **(a) costa poco ma lascia nodi aperti.** Nei piloti, a S = 0, restano aperti 7 nodi in
  più dei 14 in cui nessuna mossa chiude; a S = 50 nessuno in più. Sulla scala, fino a
  S = 20, 1–3 nodi. Le mosse buone sono fuori dal gruppo. Nei duri i 5 nodi aperti sono
  quelli in cui nessuna mossa chiude comunque.
- **(b) chiude quanto tutte in parallelo, ma con S piccolo costa di più.** Provare una sola
  mossa per volta paga il tetto quando la mossa scelta non chiude.
- **Con S = 50 (b) costa meno di tutte in parallelo,** il 4% in meno nei piloti e il 14%
  sulla scala, e chiude gli stessi nodi.
- **Il margine utile è largo:** circa mezza pedina e 3–5 mosse per nodo. Un margine stretto
  non conviene.

**Le ipotesi.**
- Una mossa da sola è un lavoro con un lavoratore, non il gestore con 28 core che divide e
  continua le catene.
- I core sono divisi in parti uguali e il lavoro è perfettamente divisibile: il modello
  conta espansioni, non tempo di parete né core fermi.
- Il costo nel gestore (c) ha un'altra unità, e comprende divisioni e prefissi: non si
  confronta alla pari.

**Che cosa resta censurato.** 286 mosse su 574 sono aperte a 10⁹, e in 19 nodi nessuna
mossa chiude. Lì i costi del modello sono al più quello che si è visto: una mossa censurata
è contata 10⁹ e «non chiude», mentre con più espansioni potrebbe chiudere. Le cifre dei
duri e dei piloti dipendono molto da questo tetto.

## Riproduzione

Tutto a bassa priorità, un processo, sola lettura sui dati:

```sh
python -I -B tools/ordine_mosse/test_ordine_mosse.py      # corsa minuscola fatta a mano
python -I -B tools/ordine_mosse/estrai.py                 # una volta per corsa, incrementale
python -I -B tools/ordine_mosse/analizza.py --uscita _libro_carico/ordine_mosse/tabelle.md
```

- `estrai.py` legge le cartelle dei job elencate in `RADICI`. Scrive un JSON per corsa in
  `_libro_carico/ordine_mosse/estratti/` e salta quelle già fatte (`--forza` per
  rifarle). La corsa più lunga richiede meno di un minuto.
- `analizza.py` stampa tutte le tabelle e scrive il dettaglio per nodo, con le posizioni,
  in `_libro_carico/ordine_mosse/nodi.tsv`.
- I moduli:
  - `corsa.py`: la ricostruzione di una corsa;
  - `caratteristiche.py`: le caratteristiche delle mosse, con il generatore di `ref/`.

Kingsrow (sezione 8). Le tabelle si rifanno dai soli registri, senza il motore:

```sh
python -I -B tools/ordine_mosse/test_kingsrow.py          # strumenti del motore, con un motore finto
python -I -B tools/ordine_mosse/analizza.py --kingsrow --uscita _libro_carico/ordine_mosse/tabelle.md
```

Il motore stesso si esegue solo con l'autorizzazione del proprietario del progetto, sul suo
PC, nell'ordine `sonda`, `diagnosi`, `valida`, `lotto [--stima] [--paralleli N]`:

```sh
python -I -B tools/ordine_mosse/kingsrow_guida.py --eseguo-kingsrow valida
python -I -B tools/ordine_mosse/kingsrow_guida.py --eseguo-kingsrow lotto --paralleli 4
```

- `kingsrow_guida.py`: il programma che esegue il motore; nessun altro strumento lo importa;
- `kingsrow_lettura.py`: mappature, lettura delle risposte, campioni, ripresa (senza motore);
- `kingsrow_analisi.py`: le tabelle della sezione 8 dai registri.

Costo «da sola» (8.8–8.9). Elenco dei bersagli, prova dell'esecutore, lancio sul cluster (un solo
lavoro, ripresa automatica), ritiro e tabelle:

```sh
python -I -B tools/ordine_mosse/da_sola_lista.py --stima     # controlli e tools/ordine_mosse/_carico_da_sola/ (fuori da git)
python3 -I -B tools/ordine_mosse/test_da_sola.py               # Linux: esecutore con un risolutore finto
SOL_FULLDB=1 SOL_HOST=cpu04 scripts/cluster/sol_lungo.sh ordine 28 1500 190 tools/ordine_mosse/cluster/da_sola.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
scripts/cluster/sol_ritira.sh ordine <id>
python -I -B tools/ordine_mosse/analizza.py --da-sola _cluster/ordine --uscita _libro_carico/ordine_mosse/tabelle_da_sola.md
```
