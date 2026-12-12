1. **Il ramo FALSO non dispone ancora delle garanzie promesse. — Lacuna certa.**

   **(a) Dove:** [§§2.3–2.5](<DESIGN.md#L66>), interfaccia del lavoratore in §4.5 e verificatore in §4.7.

   **(b) Perché:** la coerenza locale può garantire «X non perde», ma **non permette di interpretare ogni etichetta contraria come una sconfitta dimostrata**.

   Controesempio astratto: due posizioni hanno ciascuna una sola mossa, che porta all’altra. La partita continua indefinitamente, quindi è patta. Etichettare la prima come persa per chi muove e la seconda come vinta per chi muove soddisfa le equazioni locali W/L. Eppure entrambe le etichette sono false come affermazioni di vittoria o sconfitta.

   Il salto logico avviene se il lavoratore usa una di queste etichette per restituire FALSO. Non è un controesempio all’indipendenza dalla storia di una **vera dimostrazione di sconfitta**: è una dimostrazione che quella dimostrazione non è stata fornita.

   Inoltre, l’interfaccia restituisce `FALSO` senza certificato, mentre l’obiettivo richiede di funzionare anche quando il gioco risulta vinto.

   **(c) Correzione:** distinguere fra «non sconfitta certificata», «sconfitta certificata» e «nessuna delle due certificata». Richiedere anche per FALSO un certificato: un grafo con ranghi interi strettamente decrescenti lungo gli archi della strategia vincente, fino alla sconfitta di X. Non serve necessariamente un albero duplicato.

   Per le foglie del database servono ranghi verificati oppure un’espansione fino a terminali autentici. Nei materiali locali è già indicata l’esistenza del database MTC italiano fino a dieci pezzi: è una possibile risorsa da studiare, non una certificazione pronta all’uso. [Descrizione di Kingsrow](<../papers/gilbert_kr_italian.txt>).

2. **Le posizioni escluse dal database non sono coperte da una “ricerca delle catture”. — Errore certo nella formulazione; contratto incompleto.**

   **(a) Dove:** [§4.4, punto 4](<DESIGN.md#L162>), con conseguenze per §§2.2 e 2.5.

   **(b) Perché:** bisogna separare due casi.

   Quando chi muove ha una cattura, ogni mossa legale riduce il materiale. Quando invece **solo l’altro giocatore avrebbe una cattura**, chi muove può avere esclusivamente mosse tranquille.

   Esempio con numerazione italiana: dama bianca in 14, pedina nera in 10, tratto al Nero. Il Nero non può catturare la dama; il Bianco, se avesse il tratto, potrebbe giocare `14×5`. Il Nero deve poter essere valutato attraverso la mossa tranquilla `10–13`. Una ricerca delle sole catture non risolve questa posizione.

   Il lavoro sui database del 2003 dice esplicitamente che le catture minacciate richiedono l’esame delle mosse disponibili e possono comportare ricerche costose. Inoltre, valori esclusi possono essere sostituiti con valori utili alla compressione: la presenza di un valore decodificabile non prova che sia interrogabile come risultato. [§3.3 del lavoro](<../papers/acg2003_10piece.txt#L417>).

   **(c) Correzione:** specificare separatamente:

   - il dominio in cui il valore letto è significativo;
   - la gestione di catture, minacce, posizioni terminali e materiale non coperto;
   - la semantica di «sconosciuto», «non disponibile» ed eventuali risultati parziali;
   - la ricostruzione attraverso **tutte le mosse legali necessarie**.

   Per usare l’argomento di §2.5, la verifica deve coprire anche questi collegamenti. Si può estendere l’etichettatura alle posizioni escluse, oppure espanderle nel certificato fino a foglie valide. Non basta verificare le sole righe fisicamente significative ignorando gli stati intermedi.

   Il nucleo matematico di §2.5 resta corretto: serve un insieme davvero chiuso, non necessariamente un database completo di valori esatti.

3. **La condizionalità dei VERO deve propagarsi, non restare sul nodo che incontra l’antenato. — Lacuna certa.**

   **(a) Dove:** [§2.3](<DESIGN.md#L66>), trasposizioni e condivisione fra lavoratori.

   **(b) Perché:** consideriamo questo piccolo grafo, per l’obiettivo di X:

   - A è dell’avversario e permette di andare a B oppure a una sconfitta terminale di X;
   - B è di X e permette soltanto di tornare ad A.

   Esplorando `A → B → A`, la ripetizione produce un VERO condizionato da A. **Anche il VERO restituito da B è condizionato da A.** Se B viene memorizzato come dimostrato, un altro percorso o lavoro può riutilizzarlo erroneamente: in realtà l’avversario può uscire dal ciclo e vincere.

   Quindi «non salvare il VERO della ripetizione» non basta. Bisogna impedire anche il salvataggio incondizionato dei risultati che ne dipendono.

   Anche «diventa incondizionato quando l’antenato viene chiuso» richiede una definizione precisa: tutte le dipendenze residue devono essere soddisfatte. Un semplice flag VERO sull’antenato non costituisce tale controllo.

   **(c) Correzione:** introdurre risultati condizionali espliciti, con dipendenze propagate attraverso AND e OR, oppure verificare il sottografo candidato prima di promuoverlo a risultato condivisibile. La chiusura congiunta di un ciclo è legittima se tutte le condizioni locali e tutte le uscite obbligatorie sono coperte.

   Un risultato incondizionato verificato può essere condiviso fra lavori senza storia. Un’ipotesi appartenente alla pila di un altro lavoratore no.

4. **La specifica delle prese è ambigua e Kingsrow non può essere l’arbitro delle regole FID. — Problema certo; un’interpretazione da fissare.**

   **(a) Dove:** [§2.1](<DESIGN.md#L37>), soprattutto righe 44–47.

   **(b) Perché:** sulla seconda priorità, «cattura la dama invece della pedina» può significare erroneamente scegliere la *vittima*. La priorità riguarda invece il **pezzo catturante**: a parità di numero cattura la propria dama.

   La quarta priorità del regolamento 2025 parla di confronto delle sequenze, non semplicemente dell’indice della prima dama incontrata. La traduzione operativa che adotterei è un confronto lessicografico dei tipi catturati, con dama maggiore di pedina. Per esempio, `D-P-D-P` precederebbe `D-P-P-D`: guardare soltanto la prima dama non distingue i casi. **Questa traduzione va fissata come interpretazione normativa**, con esempi risolti; un eventuale dubbio va chiarito con la FID. [Regolamento FID 2025, §§1.1.6.6–1.1.6.10](https://www.federdama.org/cms/index.php/federazione-1/statuti-e-regolamenti/regolamento-tecnico/statuti-e-regolamenti/regolamento-tecnico/regolamento-tecnico-2025-regole-di-gioco/download).

   L’accordo WLD con Kingsrow non può decidere la questione: due generatori possono ammettere mosse diverse che conducono allo stesso valore, mantenendo identici tutti i risultati confrontati.

   **(c) Correzione:** descrivere le priorità come confronto ordinato di: numero catturato; tipo del catturante; numero di dame catturate; sequenza dei tipi catturati. Conservare tutte le alternative ancora equivalenti.

   Completare inoltre orientamento della damiera, prosecuzione obbligatoria delle prese e trattamento dei pezzi già saltati. La promozione indicata è corretta: non permette di proseguire immediatamente come dama. Anche il ritorno su una casella vuota già attraversata è consentito. [Regole ufficiali FID, artt. 4–6](https://www.fid.it/regolamenti/capo1.htm).

   La deduplicazione per posizione finale è corretta **dopo** aver applicato tutte le priorità alle sequenze complete.

5. **Lo scambio dei colori deve trasformare anche l’obiettivo. — Lacuna certa con possibile effetto sulla correttezza.**

   **(a) Dove:** [§4.3](<DESIGN.md#L148>).

   **(b) Perché:** indicando con T la rotazione e lo scambio dei colori, vale:

   \[
   G_X(p)=G_{\overline X}(T(p)).
   \]

   Non vale in generale \(G_X(p)=G_X(T(p))\). Canonizzare soltanto la posizione e mantenere invariato l’obiettivo può scambiare una prova per il Bianco con una per il Nero.

   La simmetria non permette neppure di dedurre automaticamente i due obiettivi dalla posizione iniziale: trasforma anche il giocatore al tratto.

   **(c) Correzione:** canonizzare la coppia **posizione–obiettivo**, oppure definire una rappresentazione relativa con trasformazioni esplicite delle mosse e dei risultati. Testare che la trasformazione commuti con generazione delle mosse, promozione e interrogazione del database.

   Nel primo verificatore userei posizioni non canoniche. Non serve dimostrare che questa sia l’unica simmetria per utilizzarla; non prometterei un dimezzamento effettivo dei certificati.

   Precisare anche che le maschere bianca e nera contengono **tutti i pezzi**, dame comprese. Se «pedine bianche, pedine nere, dame» fosse interpretato letteralmente, mancherebbe il colore delle dame.

6. **La variante senza contatori va distinta dal regolamento federale completo. — Precisazione necessaria.**

   **(a) Dove:** [§2.1](<DESIGN.md#L30>) e obiettivo generale.

   **(b) Perché:** escludere i contatori è una definizione legittima del gioco studiato, non una dimostrazione che tali regole siano irrilevanti per tutti i valori. Le regole federali prevedono anche la terza ripetizione e il conteggio delle mosse. [FID 2025, §§1.1.9–1.1.10](https://www.federdama.org/cms/index.php/federazione-1/statuti-e-regolamenti/regolamento-tecnico/statuti-e-regolamenti/regolamento-tecnico/regolamento-tecnico-2025-regole-di-gioco/download).

   Una vittoria che richiedesse troppo tempo senza progresso potrebbe diventare patta con un limite di mosse. La storia sarebbe allora parte dello stato necessario.

   **(c) Correzione:** dichiarare esplicitamente «dama italiana con mosse FID, senza limiti di mosse e con partite infinite patte».

   Per il risultato congetturato c’è però una semplificazione importante: **due strategie di non sconfitta restano tali aggiungendo soltanto condizioni che interrompono la partita con una patta**. Quindi una patta dimostrata nel modello scelto si trasferisce al modello con queste condizioni. Una vittoria richiede un argomento ulteriore.

7. **L’indipendenza del verificatore può essere aggirata dall’adattatore del database. — Fragilità architetturale certa.**

   **(a) Dove:** [§§2.4 e 4.2](<DESIGN.md#L132>).

   **(b) Perché:** vietare a `verify/` di collegare `core/` non basta se `egdb/`, che il verificatore considera fidato, risolve catture e minacce usando proprio il generatore di `core/`. Lo stesso problema riguarda il generatore impiegato nella verifica completa del database.

   Anche enumerazione delle posizioni, conversione degli indici, interpretazione del tratto, trasformazioni di colore e lettura dei certificati possono invalidare la prova. Le somme di controllo non rilevano un errore logico condiviso.

   **(c) Correzione:** rendere esplicito il confine:

   - lettore dei valori grezzi e loro dominio di validità;
   - generatore indipendente usato per **ogni** controllo semantico;
   - controllore piccolo di chiusura e ranghi;
   - ricerca e costruzione dei testimoni esterne alla base fidata.

   La verifica del database deve usare le regole indipendenti, non soltanto confrontare risultati prodotti da componenti che condividono codice. Specificare inoltre rifiuto di file incompleti, indici fuori limite e posizioni malformate.

   Concordo con C++20 per la ricerca e Python come terza implementazione di confronto.

8. **Impronte e istruzioni di rigenerazione non sono un certificato conservato. — Contraddizione con il prodotto finale promesso.**

   **(a) Dove:** [§4.7](<DESIGN.md#L193>), fase 5 e rischio di cancellazione dello scratch.

   **(b) Perché:** un’impronta dimostra l’identità di dati disponibili; non permette di controllare dati eliminati. «Era stato verificato» sposta la fiducia sulla precedente esecuzione, mentre il progetto promette un ricontrollo completo indipendente.

   Inoltre, configurazione e seme non garantiscono di riprodurre lo stesso certificato con una ricerca parallela. Potrebbe essere trovata una prova diversa, oppure la rigenerazione potrebbe richiedere molto più lavoro del previsto.

   **(c) Correzione:** conservare in forma compressa tutti i certificati da cui dipende la prova finale, deduplicando posizioni e sottoprove. Possono essere eliminati prima quelli esplorativi non più referenziati.

   Definire subito un formato versionato con posizione iniziale, obiettivo, identificazione delle regole e del database, nodi completi, testimoni delle mosse, riferimenti alle sottoprove e ranghi quando necessari. Il verificatore deve rigenerare le mosse dell’avversario: non fidarsi della lista fornita dal produttore.

   Lo scratch deve essere una copia operativa. La conservazione autorevole richiede uno spazio con politica e quota accertate; `/beegfs` è un candidato da verificare, non una garanzia implicita.

   La rigenerazione resta possibile, ma deve terminare con una nuova verifica e con riferimenti coerenti ai nuovi certificati.

9. **L’estrazione soltanto a fine ricerca rende la prova dipendente da una seconda ricerca potenzialmente enorme. — Rischio progettuale.**

   **(a) Dove:** [§4.5](<DESIGN.md#L177>).

   **(b) Perché:** una voce «dimostrata» sopravvissuta in tabella può avere perso le mosse e le dipendenze che la giustificavano. «Si ricerca di nuovo» non garantisce né una ricostruzione economica né la conservazione della stessa chiusura ciclica.

   La letteratura distingue proprio fra correttezza del valore restituito e correttezza del grafo ricostruito quando vengono sostituite voci della tabella. [Rassegna, §6.2](<../papers/survey2012_pn20years.txt#L816>).

   **(c) Correzione proposta:** separare la tabella di ricerca, sostituibile, dall’archivio dei testimoni delle parti chiuse. Registrare progressivamente sottoprove o componenti cicliche chiuse; eliminare testimoni soltanto con una politica esplicita.

   Misurare separatamente costo della scoperta, estrazione e verifica. Se si mantiene la ricostruzione completa, deve essere un algoritmo specificato e sperimentato, non una frase di recupero.

10. **Il contratto fra gestore e lavoratori non basta a gestire un grafo. — Lacuna certa.**

   **(a) Dove:** [§4.6](<DESIGN.md#L183>).

   **(b) Perché:** i numeri di prova della radice di un lavoro non determinano quelli dei suoi figli. Un minimo e una somma non permettono di ricostruire tutti gli addendi. Quindi «i suoi numeri di prova inizializzano i figli» non è un trasferimento di informazione definito.

   Inoltre, unire le trasposizioni può creare cicli nella parte alta. Un gestore che propaga soltanto risultati dalle foglie può non chiuderli mai, anche quando costituiscono una prova valida.

   **(c) Correzione:** restituire dati distinti per i figli effettivamente esplorati, oppure inizializzarli con una euristica dichiarata. Separare sempre stime, ipotesi e risultati verificati.

   Prevedere la verifica di insiemi candidati chiusi anche nel grafo del gestore. Riferimenti circolari fra lavori non devono essere accettati come semplici attestazioni reciproche: occorre controllarne l’unione e le uscite.

   I lavori autosufficienti sono corretti. Il loro costo aggiuntivo riguarda soprattutto la riscoperta dei cicli e delle sottoprove, non una perdita di informazione necessaria al valore teorico.

11. **La gestione dei cicli di ricerca non dovrebbe essere rinviata interamente al laboratorio. — Problema di completezza.**

   **(a) Dove:** [§4.5 e fase 4](<DESIGN.md#L181>).

   **(b) Perché:** un trattamento corretto dei risultati dipendenti dalla storia non impedisce da solo a df-pn di girare indefinitamente aggiornando numeri senza progredire.

   C’è inoltre un aggiornamento bibliografico importante rispetto alle note locali: Franz e colleghi, nel 2022, hanno dimostrato la completezza della combinazione df-pn–TCA nel modello studiato. L’indicazione della rassegna 2012 secondo cui la questione era aperta è quindi superata. [Franz et al., IJCAI 2022](https://ijcai.org/proceedings/2022/658).

   **(c) Correzione:** includere già nel riferimento iniziale un meccanismo preciso di progresso sui cicli, preferibilmente fondato su TCA. Non estendere automaticamente il teorema a memoria limitata, sostituzioni, parallelismo e aritmetica saturata: queste modifiche richiedono controlli specifici.

   Aggiungere piccoli grafi artificiali con cicli e trasposizioni, risolti anche con un algoritmo elementare di punto fisso.

12. **La topologia proposta assume condivisioni e assegnazioni delle CPU non garantite. — Fatti tecnici e preferenza da misurare.**

   **(a) Dove:** [§§3.1 e 4.6](<DESIGN.md#L96>).

   **(b) Perché:** quattro job sullo stesso nodo non garantiscono che usino insiemi disgiunti di CPU. Centododici thread richiesti non sono automaticamente cinquantasei core fisici distinti correttamente distribuiti.

   La mappatura degli stessi file può condividere le pagine dei file; non condivide automaticamente cache private, indici e blocchi decompressi. «Database una sola volta in memoria» è dunque una proprietà da misurare, non ottenuta semplicemente scegliendo `mmap`.

   Infine, rinomina atomica non equivale a persistenza dopo un guasto né impedisce due gestori contemporanei durante il passaggio di consegne.

   **(c) Correzione proposta:** usare il singolo nodo come prima configurazione da confrontare, con affinità esplicita su CPU assegnate, collocazione NUMA e memoria complessiva misurata. Confrontare anche repliche limitate delle parti più usate per nodo NUMA: possono essere più veloci della condivisione assoluta.

   Il sistema dovrebbe funzionare con un numero variabile di job, senza attendere necessariamente tutti e quattro. Il gestore richiede identificazione univoca della propria generazione, esclusione dei precedenti gestori e un protocollo di pubblicazione durevole. Contare anche i thread di verifica e servizio nel budget.

13. **A/B/C sono una buona base, ma non forniscono ancora un controllo indipendente né un campione sufficiente della campagna. — Lacuna sperimentale.**

   **(a) Dove:** [fasi 3–4](<DESIGN.md#L223>).

   **(b) Perché:** A confronta la ricerca con lo stesso database su cui poggia il progetto. È utile, ma non è un oracolo indipendente; e la sola coerenza di sicurezza non rende tutte le etichette WLD «verità nota».

   B privilegia la vicinanza ai finali. C, descritto come «alcuni sottoalberi», può non rappresentare il problema dalla posizione iniziale. Fissare B una volta non impedisce di adattarsi progressivamente a B attraverso molte scelte sperimentali.

   **(c) Correzione:** aggiungere un insieme piccolo con verità ricavata indipendentemente e un insieme finale tenuto fuori dalla selezione delle varianti. Separare i campioni per aperture e famiglie di trasposizioni, includendo anche le simmetrie, per evitare contaminazioni.

   Stratificare per entrambi gli obiettivi, tipo di risultato, catture e minacce, mobilità, dame, cicli, trasposizioni e costo osservato. C deve contenere obblighi reali anche lontani dai dieci pezzi e risposte avversarie sfavorevoli alla guida.

   Per i certificati corrotti includere soprattutto errori semantici: una risposta avversaria omessa, colore scambiato, riferimento inesistente, falsa foglia del database e ciclo con uscita perdente. Un file con checksum errato è un test molto meno incisivo.

14. **Le misure dei casi irrisolti e il criterio di accettazione delle varianti vanno precisati. — Lacuna metodologica.**

   **(a) Dove:** [fase 4, misure e protocollo](<DESIGN.md#L243>).

   **(b) Perché:** la media geometrica dei tempi non è direttamente disponibile per le posizioni non concluse. Escluderle premia gli algoritmi che risolvono soltanto i casi facili; sostituire il tempo limite al tempo di soluzione altera la misura.

   Inoltre, accettare solo modifiche che migliorano B singolarmente può scartare combinazioni utili e peggiorare la gestione delle aperture.

   **(c) Correzione:** mantenere come misura principale il tempo fino al certificato verificato, includendo estrazione e accessi reali ai dati. Affiancare curve «posizioni risolte entro il budget» e consumo totale di risorse. Eventuali penalizzazioni dei timeout devono essere dichiarate come tali.

   Confrontare a parità di memoria, distinguere cache fredde e calde e ripetere gli esperimenti paralleli. Stimare l’incertezza per famiglie di posizioni, non fingendo indipendenti migliaia di trasposizioni dello stesso sottoalbero.

   Prevedere prove delle interazioni fra modifiche e una verifica conclusiva su C e sull’insieme tenuto da parte.

15. **Il laboratorio è ampio, ma omette alcuni candidati pertinenti e non distingue abbastanza gli obiettivi delle euristiche. — Giudizio tecnico.**

   **(a) Dove:** [fase 4, candidati](<DESIGN.md#L249>).

   **(b) Perché:** aggiungerei esplicitamente:

   - **Expected Work Search**, che combina probabilità di successo e costo previsto della prova; è un’omissione importante per un laboratorio orientato alla massima velocità. [Randall et al., IJCAI 2024](https://ijcai.org/proceedings/2024/774).
   - **Focused df-pn con ampliamento progressivo delle alternative**, già presente nei materiali su Hex. [Gao et al.](<../papers/gao2017_hex.txt>).
   - **Riutilizzo guidato di prove simili**, mediante simulazione delle mosse della prova, verificando nuovamente tutte le risposte necessarie. [Rassegna, §7.4.2](<../papers/survey2012_pn20years.txt#L964>).
   - Chiusura esplicita di componenti cicliche nel grafo esplorato e confronto con una ricerca alfa-beta esatta come alternativa per alcune classi di lavori.

   DeepPN merita almeno una valutazione motivata, visto che il testo completo è già disponibile. Non lo metterei fra le priorità iniziali.

   Un’altra distinzione manca: imparare il valore WLD non significa imparare il costo di una prova. Anche distanza alla vittoria, distanza al database e lavoro necessario per certificare sono quantità diverse.

   **(c) Correzione:** organizzare il laboratorio attorno a ipotesi verificabili: migliore ordinamento, meno riesplorazione, migliore gestione dei cicli, minore costo degli accessi, migliore distribuzione del lavoro. La rete deve avere un bersaglio coerente con l’ipotesi, includendo il problema dei costi censurati.

   Nessun esperimento finito dimostra di aver trovato «l’algoritmo più veloce possibile»: può identificare la migliore configurazione fra alternative dichiarate, sulle distribuzioni misurate.

16. **Le fondamenta della prova e le prove operative arrivano troppo tardi. — Mia proposta sull’ordine delle fasi.**

   **(a) Dove:** [§5](<DESIGN.md#L201>).

   **(b) Perché:** la prima specifica concreta dei certificati e il verificatore arrivano dopo la costruzione di componenti che dovrebbero rispettarne i contratti. La topologia viene valutata prima che sia disponibile un gestore sufficientemente rappresentativo. La verifica completa del database è rinviata alla campagna.

   **(c) Correzione proposta:**

   - **Prima del risolutore:** fissare semantica del gioco, due tipi di certificato, dominio del database, trasformazioni di colore e formato. Provare il controllore su piccoli grafi scritti a mano.
   - **Con le regole:** realizzare anche il generatore del verificatore, indipendentemente; includere esempi normativi, non soltanto accordo fra implementazioni.
   - **Con il database:** verificare presto accessibilità, copertura, convenzioni e fattibilità della scansione completa. Avviarla appena il lettore è stabile; nessun risultato finale può essere accettato prima del suo completamento.
   - **Prima del laboratorio completo:** avere una versione minima del gestore, dei salvataggi e dell’archivio delle prove. Partire da una ricerca seriale controllabile.
   - **Durante il laboratorio:** effettuare piccoli cicli di prova sul cluster, senza aspettare il congelamento per scoprire limiti di memoria, NUMA o conservazione.

   I criteri di uscita devono includere entrambe le risposte certificate, una quota prestabilita di casi effettivamente risolti, ripartenze con risultati duplicati o obsoleti, ricostruzione delle prove e verifica da una macchina che non disponga dello stato interno della ricerca. «Ogni certificato prodotto passa» è soddisfatto anche da un programma che non produce nulla.

Le risposte alle sette domande aperte sono queste.

1. **L’argomento di §§2.2–2.5 è corretto?**

   **Sì, per la non sconfitta, con le ipotesi indicate sopra.** Scriverei esplicitamente: «esiste una strategia di X che, contro ogni strategia avversaria, evita la sconfitta».

   Un insieme chiuso fornisce tale strategia: X sceglie un successore interno; l’avversario non può obbligarlo a uscire. Una partita finita non termina con X senza mosse; una partita infinita è patta. Il caso dell’avversario senza mosse è correttamente accettato. Nel gioco finito senza storia sono sufficienti strategie dipendenti soltanto dalla posizione.

   La coerenza locale del database basta se certifica questa chiusura anche attraverso gli stati esclusi. Non serve che tutte le vittorie etichettate siano vittorie autentiche.

   Questo precisa il mio parere precedente: **coerenza insufficiente per certificare l’intero WLD; sufficiente per certificare gli insiemi di non sconfitta**. Sono affermazioni compatibili.

2. **La politica sui VERO condizionali è corretta? FALSO è sempre memorizzabile?**

   La politica è corretta **se comprende tutti i risultati dipendenti da ipotesi**, non soltanto i nodi di ripetizione. Il suo costo non è deducibile dal documento.

   Un FALSO ricavato da una prova finita con basi valide è indipendente dal percorso e riutilizzabile. Un FALSO proveniente da un’etichetta WLD non certificata come vittoria, da un limite di ricerca o da una deduzione circolare non gode di questa garanzia.

   Conserverei l’asimmetria teorica proposta, ma la renderei visibile nei tipi e nei certificati.

3. **I lavori autosufficienti senza storia perdono qualcosa di importante?**

   **Non perdono correttezza né capacità teorica di dimostrare la non sconfitta.** Possono perdere molto riuso pratico: un ciclo già evidente al gestore deve essere riscoperto dal lavoratore, e lavori diversi possono ricostruire la stessa prova.

   Manterrei questa interfaccia iniziale, consentendo però il riuso di lemmi già verificati. Valuterei lavori con ipotesi esterne soltanto come estensione esplicita, con obblighi che il verificatore globale deve chiudere.

4. **Quattro processi sullo stesso nodo o alternative?**

   **Mia preferenza iniziale:** stesso nodo, processi separati, assegnazioni disgiunte delle CPU e cache del database misurate. È una scelta ragionevole per ridurre traffico e copie dei file.

   Non fisserei subito ventotto thread di ricerca per processo. Confronterei più lavori poco paralleli con pochi lavori molto paralleli, mantenendo lo stesso budget complessivo. La disponibilità del nodo e il comportamento NUMA possono ribaltare la scelta.

   Terrei funzionante fin dall’inizio l’alternativa su nodi diversi.

5. **Quali candidati mancano, quali privilegiare e quali scartare?**

   Le omissioni principali sono al punto 15, soprattutto EWS. **Le mie quattro priorità per rapporto fra beneficio atteso e rischio** sarebbero:

   | Idea | Valutazione |
   |---|---|
   | Ordinamento economico, brevi ricerche ausiliarie, inizializzazione dei numeri e `1+ε` | Beneficio plausibile, costo e rischio contenuti; controllare le interazioni. |
   | Riuso delle sottoprove fra lavori e politica della tabella che riduca le riesplorazioni | Potenzialmente molto utile quando la ricerca supera la memoria; richiede testimoni ben separati dalle stime. |
   | Granularità adattiva dei lavori, parallelismo a due livelli, collocazione NUMA e cache | Agisce direttamente sulle risorse disponibili; va valutato sull’intero sistema. |
   | EWS come concorrente del df-pn ottimizzato | Candidato scientificamente pertinente; beneficio italiano ignoto e rischio d’integrazione maggiore. |

   TCA e corretta gestione delle dipendenze sono prerequisiti, non premi opzionali di velocità.

   Scarterei subito l’uso di tagli euristici come fatti dimostrati, il calcolo esatto dei numeri minimi di prova su grafi generali come nucleo operativo, e il trasferimento automatico di riduzioni specifiche di Go o dei numeri di Grundy di Sprouts.

   Non adotterei come punto di partenza un grande sistema AlphaZero con addestramento continuo e GPU: contrasta con le risorse dichiarate. **Non scarterei** per questo una piccola guida appresa eseguita su CPU. PN², DeepPN e metodi simbolici riceverebbero una priorità inferiore, non un rifiuto privo di esperimenti.

6. **A/B/C misurano la cosa giusta?**

   Misurano parti utili, ma vanno completati come ai punti 13–14. A serve soprattutto alla correttezza; B al costo di chiusura vicino ai finali; C alla validità delle scelte per la prova dalla radice.

   L’accordo fra varianti non è una verità nota. Un certificato verificato sì, entro la base fidata dichiarata. Per scegliere la configurazione servono anche un insieme non usato durante lo sviluppo e misure dei casi irrisolti.

7. **Conservare tutti i certificati, solo le impronte o rigenerarli?**

   **Conserverei tutti quelli necessari alla prova finale**, compressi e deduplicati, insieme alle dipendenze del database. Non necessariamente tutti quelli prodotti durante l’esplorazione.

   Le sole impronte non soddisfano l’obiettivo dichiarato. Userei la rigenerazione come recupero o scelta controllata per parti non ancora definitive, dopo averne verificato concretamente il funzionamento. Il produttore che rigenera può restare non fidato; il certificato rigenerato deve comunque passare integralmente il verificatore.