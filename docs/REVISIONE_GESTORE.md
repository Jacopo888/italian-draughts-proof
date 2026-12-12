# Revisione del gestore

Registro del 15 novembre 2026, copia `sol/gestore` (base: commit `6d2003d`). Nessun
commit. Si modificano solo i file autorizzati dal mandato.

**Chi ha fatto che cosa.** La revisione è stata cominciata da un primo revisore (Codex
«Sol»), interrotto da un limite d'uso a metà di un ciclo di modifiche e prove, e
completata da un secondo revisore (Claude Opus 5.5) che ne ha ereditato il lavoro non
registrato. In questo documento:

- i rilievi 1–14 e i due esperimenti della Parte 2 (`--gestione-sessioni costo`,
  `--anticipa si` con la politica pn) sono del primo revisore; per ognuno è riportato
  l'esito del controllo del secondo (**Controllo**), con le correzioni dove il secondo
  non era d'accordo;
- i rilievi 15 e seguenti, le verifiche concluse, tutte le misure della Parte 2 e la
  configurazione raccomandata sono del secondo revisore;
- i lavori sul cluster 36726, 36729 e 36731 (etichetta `gestore3`) sono del primo
  revisore; quelli con etichetta `gestore4` del secondo.

## Parte 1 — correttezza

Letti GESTORE_PER_IL_PILOTA, CONTINUAZIONE_DEI_LAVORI, REVISIONE_LAVORATORE e
PUNTA_MOTORE; consultati DESIGN, CERTIFICATI e manager/README.

**Come si è controllato il lavoro ereditato.** Il secondo revisore ha riletto tutta la
differenza rispetto a `6d2003d` (codice e prove), ha verificato che ogni riproduttore
fallisca sul gestore iniziale *per il motivo dichiarato* (messaggi di asserzione del
lavoro 36729, poi di nuovo, uno per uno, nel lavoro finale: vedi «Riproduzione») e passi
sul codice finale, e che nessuna prova esistente sia stata indebolita. Il controllo
negativo del lavoro 36729 era debole: falliva se *almeno uno* dei riproduttori passava
sul gestore iniziale, non se *ognuno* falliva; i messaggi mostrano che tutti e 14
fallivano davvero, ma il controllo finale è ora per singolo riproduttore.

### Rilievi del primo revisore, con il controllo del secondo

1. **Alta, M1: verdetto riusato per un'altra richiesta.** La cache indicizzata
   dalla sola impronta permetteva `FATTO b NON_PERDE <certificato di a>` e
   persino il tipo opposto. Riproduttori: cinque casi di `test_revisione.py`,
   tutti falliti prima e passati dopo; iniezione completa
   `certificato_riusato` in `test_iniezioni.py` (ora passa). Correzione:
   controllare tipo, obiettivo e radice dichiarati dal certificato prima di
   registrare un fatto o riusarlo dopo la ripartenza; il rifiuto della
   richiesta resta nel registro e blocca quel lavoro. Il certificato valido
   per la richiesta originaria rimane utilizzabile.
   **Controllo:** confermato. Il verificatore lega già tipo, obiettivo e radice quando
   controlla davvero; il difetto era solo nel riuso del verdetto in cache. La
   correzione legge l'intestazione del certificato (testo o binario) una volta per
   impronta. Effetto collaterale voluto: un fatto mal legato registrato da una versione
   precedente non diventa utilizzabile, ma partecipa ancora al controllo dei conflitti
   M5 (un registro vecchio con un fatto falso e il suo opposto vero si ferma con un
   allarme, come deve).
2. **Alta, ripartenza: compattazione con un'istantanea esclusa.** `carica`
   scartava un'istantanea di una generazione superata, `compatta` la contava
   fra le due copie di sicurezza. Poteva quindi cancellare l'ultima vera
   istantanea di ripiego. Riproduttore unitario: istantanee (seq,g) (5,1),
   (20,1), (30,2), con AVVIO della generazione 2 a seq 10. Prima spariva
   (5,1); dopo resta. La selezione nella compattazione ora applica la stessa
   esclusione della lettura. Si controlla anche la corrispondenza fra nome
   del file e intestazione. **Controllo:** confermato.
3. **Media, M2: alterazione con dimensione e mtime conservati.** Il controllo
   saltava l'impronta. Riproduttore unitario fallito prima, passato dopo.
   La firma comprende ora anche ctime; le vecchie firme a due campi causano
   un nuovo controllo dell'impronta. Questo non rileva un guasto fisico che
   non aggiorni alcun metadato: resta necessario il controllo completo.
   **Controllo:** confermato; la prova era però debole (verificava solo che le firme a
   due campi non valgano più). Il secondo revisore l'ha completata: firma a tre campi
   presa dal file vero, file intatto accettato senza rilettura (la scorciatoia è
   viva), poi un byte riscritto con mtime ripristinata, e il file viene riletto e
   rifiutato perché ctime è cambiata. Costo: dopo `esporta` (che cambia ctime) la prima
   ripartenza rilegge tutti i certificati una volta.
4. **Media, eredità: archivio diverso dal contenuto registrato.** `prepara`
   controllava solo l'esistenza del file. Un archivio altera anche gli
   indizi, quindi non è vero che ogni errore finisca necessariamente davanti
   al verificatore: può cambiare un arresto `PERDE_INDIZIO`. Il test con un
   archivio alterato falliva; ora il lavoro è rifiutato con
   `archivi_mancanti`, come un archivio assente. Si ricontrolla SHA-256.
   **Controllo:** confermato. Con il controllo dell'impronta un archivio ereditato
   corrotto o sostituito costa un lavoro rifiutato, non uno stato sbagliato; resta
   vero che un archivio *scritto* da un lavoratore che mente è una pretesa non
   verificata che può spostare gli indizi (come può farlo il lavoratore stesso).
   `--eredita` resta spenta per difetto; non è stata misurata in questa revisione.
5. **Media, determinismo promesso per `--perdite`.** Un indizio corretto
   propagato dal tentativo di un genitore veniva riconosciuto solo con
   `perdite indizio`. Riproduttore senza database, aggiunto a `test_punta`:
   radice OR con un ramo perso e un ramo buono; dopo la divisione,
   `certifica` decideva cinque lavori e `indizio` quattro. Il certificato
   finale era lo stesso. Correzione: riconoscere l'indizio in entrambe le
   modalità; il passaggio a `certo` resta una scelta di `certifica` quando
   la radice non ha più una strada dimostrabile.
   **Controllo:** confermato, con una precisazione che il primo revisore non aveva
   scritto: la correzione cambia le decisioni della modalità `certifica` (quella
   predefinita), non di `indizio` (quella raccomandata, invariata). È la scelta
   coerente: in `certifica` un nodo il cui *proprio* lavoro finiva `PERDE_INDIZIO` era
   già un indizio; ora lo è anche con la stessa evidenza dal lavoro di un genitore
   diviso. PUNTA_MOTORE 2.1 diceva «con `--perdite certifica` nulla cambia»: con questa
   correzione non è più vero, ed è quanto serve perché valga l'identità promessa.
6. **Alta per disponibilità, protocollo.** I casi del servizio
   iniettato fallivano: peer che non legge (invio bloccante), numero
   malformato, risposta finale persa, riga senza fine troppo grande,
   mancata conferma d'avvio. Invio ora accodato su pipe non bloccante;
   buffer limitato; errore di protocollo trattato come interruzione.
   Dopo un mancato avvio o la morte osservata di un figlio senza risposta,
   il servizio viene terminato e i lavori pendenti sono rilanciabili.
   Il termine operativo predefinito è 30 s; non è un limite alla ricerca
   di un figlio ancora vivo. I cinque casi ora passano. Un sesto caso
   controlla EOF sul canale mentre il servizio è ancora vivo: il servizio
   viene terminato, altrimenti le richieste successive andrebbero ancora
   a un processo che non può più rispondere.
   **Controllo:** confermato per questi sei casi, ma una regola aggiunta insieme era
   sbagliata: vedi rilievo 15.
7. **Media, memoria liberata troppo presto nei conti.** Dopo `abbandona`
   la sessione spariva subito dal totale, prima della morte del processo.
   Ora resta nel conto fino a `chiusa` o alla morte osservata; si aspetta
   anche quando non ci sono altri lavoratori attivi. Riproduttore unitario.
   **Controllo:** confermato (vedi anche 15 e 17).
8. **Media, CONFIG sostituita con una vecchia copia valida.** Mancava un
   legame fra il registro e CONFIG. `AVVIO` ora aggiunge l'impronta di
   CONFIG; lo stato e le istantanee la conservano. Una CONFIG diversa,
   anche con checksum valido e formato precedente, ferma la ripresa con 6.
   Le cartelle precedenti alla revisione acquisiscono il legame al primo
   avvio: non si può ricostruire un'identità che non era stata registrata.
   **Controllo:** confermato. Solo `crea` scrive CONFIG ed `esporta` la copia
   byte per byte; GESTORE_PER_IL_PILOTA 7 chiede già gli stessi percorsi dopo uno
   spostamento, quindi il legame non toglie nessun uso previsto.
9. **Bassa, robustezza dei formati.** Lunghezze negative in gruppi e pacchi
   potevano bloccare i lettori; un'impronta figlio era accettata per la sola
   lunghezza, anche se conteneva segmenti di percorso. Si richiedono
   lunghezze non negative e impronte esadecimali. Una scrittura che non
   avanza ora fallisce invece di ciclare. Il test del registro tronca un
   PASSO a ogni confine di byte: compare tutto il passo o nulla.
   **Controllo:** confermato.
10. **Bassa, comando `stato`.** Mostrava la radice risolta da una riga FATTO
    anche senza VERIFICA. Ora richiede il verdetto e la corrispondenza della
    richiesta; il riproduttore falliva prima e passa dopo. **Controllo:** confermato.
11. **Media, esportazione durante compattazione.** L'elenco dei file veniva
    preso prima della copia, ma registro, istantanee e certificati potevano
    essere eliminati nel frattempo. L'esportazione ora mantiene un blocco
    condiviso `CONSERVA`; compattazione, potatura e rimozione delle cartelle
    già impacchettate saltano le eliminazioni finché la copia è aperta.
    La scrittura del gestore prosegue. Il test invoca la compattazione da
    dentro una copia e controlla che i file sorgente restino presenti;
    dopo la copia la compattazione torna a eliminarli.
    **Controllo:** confermato, con un costo residuo: una cartella di lavoro
    impacchettata mentre una copia è aperta non viene rimossa né allora né dopo
    (resta un doppione su disco, innocuo; la successiva compattazione dei registri e
    delle istantanee invece riprende). `esporta` ora crea il file `CONSERVA` nella
    cartella di origine: richiede di poterci scrivere.
12. **Media, controllo delle uccisioni ancora dipendente dal tempo.** Il
    SIGSTOP era atteso correttamente, ma si attribuiva l'uccisione al lavoro
    letto prima dello stop: nel frattempo una sessione poteva continuare
    un altro tentativo. Inoltre una cartella già impacchettata non contiene
    più esito.txt e non prova che il lavoro sia incompleto. Ora si legge
    l'identità dopo lo stop e si considera certa solo una cartella temporanea
    ancora esistente senza risultato. Un test unitario controlla identità,
    ripetizione e cartella eliminata. Il test di continuazione poteva
    uccidere lo stesso tentativo senza limite, esaurendo legittimamente
    `max_interruzioni`: usa ora lo stesso meccanismo, una sola uccisione
    per lavoro e nessuna uccisione del classificatore. Restano tutti i
    confronti esatti di lavori, certificato e allarmi; nessuna tolleranza
    numerica è stata aggiunta.
    **Controllo:** confrontata riga per riga con `6d2003d`: in `test_interruzioni`
    restano il codice d'uscita, `n_al <= uccisi`, ogni uccisione certa registrata o
    mai raccolta, e `controlla_finale` (esito e certificato identici al riferimento,
    certificato `VALIDO` altrove, ripartenza idempotente); è stato *aggiunto* il
    controllo che nessun lavoro risulti interrotto senza essere stato ucciso (che però
    aveva ancora una corsa critica: rilievo 21). In
    `test_continuazione` restano `uguale` (stessi lavori decisi, stesso certificato,
    nessun processo rimasto). La classificazione «certa» coincide con quella di prima
    per ogni processo che lavora in una cartella `.tmp`; diventa «incerta» solo per
    cartelle già completate (rinominate o impacchettate), dove prima era un falso
    «certa». Un indebolimento c'era, ma altrove: le uccisioni del gestore e dei
    lavoratori in `test_continuazione` giravano ormai *solo* con
    `--anticipa si --gestione-sessioni costo`, e la configurazione predefinita non
    era più coperta. Il secondo revisore le fa girare con entrambe (rilievo 18).
13. **Media, misure dopo compattazione.** `bench/analizza.py` contava solo
    le righe rimaste nei segmenti del registro, ignorando l'istantanea:
    sparivano lavori, espansioni e fatti già compattati. Il banco ora usa
    la stessa ricostruzione dello stato del gestore; esporta anche l'elenco
    completo degli identificativi per confrontare le decisioni. Il nuovo
    test conserva un lavoro soltanto nell'istantanea. Gli anticipi non
    adottati sono contati come costo, non scompaiono dalla misura; per
    quelli ancora in corso all'arresto si riporta un limite conservativo
    delle espansioni invece di inventare una misura esatta.
    **Controllo:** confermato. Conseguenza per i confronti: le misure di PUNTA_MOTORE
    prese con `--istantanea 20000 --compatta` potevano sottostimare i lavori; le
    misure di questa revisione usano il banco corretto.
14. **Media, ultimo resoconto di una catena non allineata alla crescita.**
    Con crescita 2 e fattore di catena 3 il tentativo a budget 2 faceva
    ancora un resoconto leggero (2 < tabella 3), ma il successivo budget 4
    apriva un'altra catena. Il presunto ultimo resoconto completo non
    esisteva. Test unitario fallito sul riferimento e passato dopo: si
    controlla il prossimo budget effettivo, non solo il confronto fra budget
    corrente e tabella; il caso oltre budget_max resta coperto. Non si
    sospende più una sessione che si sa già impossibile continuare.
    **Controllo:** confermato (la regola è la stessa di `prossimo_oltre`).

### Rilievi del secondo revisore

15. **Media, servizio intero abbattuto per una sessione lenta a morire** (codice del
    primo revisore, rilievi 6–7). Se una sessione abbandonata era ancora viva 30 s dopo
    `abbandona`, il gestore uccideva *tutto il servizio*: si perdevano tutti i lavori in
    corso e tutte le sessioni, e la sessione lenta usciva dal conto della memoria pur
    potendo essere ancora residente (l'opposto di un limite superiore). Il servizio ha
    già mandato SIGKILL; un processo che non muore in 30 s sta liberando molta memoria
    o è bloccato nel kernel, e abbattere il servizio non lo accelera. Correzione: il
    gestore manda lui SIGKILL a quel processo (dopo aver controllato che sia ancora
    figlio del servizio) e lo tiene nel conto finché non lo vede morto. Riproduttore
    unitario `test_slow_release_is_killed_directly_and_still_counted`: sul codice
    ereditato chiama `p.kill()` del servizio e toglie la sessione dal conto.
16. **Alta per disponibilità, `--anticipa si` poteva fermarsi per sempre** (codice del
    primo revisore). Con le catene anticipate il gestore riserva per ogni catena aperta
    la memoria del suo budget finale e, finché la riserva non c'è, non apre catene
    nuove «finché una catena finisce». Ma se nulla girava (nessun lavoro, anticipo,
    verifica o chiusura) e una sessione tenuta non veniva né continuata né anticipata,
    l'ammissione restava falsa per sempre; con `--gestione-sessioni ordine` bastava una
    continuazione già decisa ferma dietro una catena nuova in testa alla coda.
    Riproduttore unitario `test_run_ahead_admission_cannot_stall_with_nothing_running`
    (sul codice ereditato l'ammissione risponde `False` con nulla in corso).
    Correzione: con nulla in corso si abbandonano le sessioni nell'ordine solito finché
    il lavoro entra (costo, non blocco); con le catene anticipate le continuazioni già
    decise passano comunque davanti alle catene nuove.
17. **Media, `--memoria-gb` non era un limite** (verifica del mandato, già annotata
    come aperta dal primo revisore). Vedi «Memoria» sotto: il conto ora usa anche la
    memoria misurata del cgroup del lavoro.
18. **Bassa, copertura persa nelle prove di continuazione** (rilievo 12): ripristinata
    la configurazione predefinita accanto a quella sperimentale.
19. **Bassa, la rete non eseguiva le prove nuove.** `run_all.sh` le aveva nella lista
    predefinita, ma `solver/cluster_jobs/punta_03_rete.sh` passa a ogni modo una lista
    esplicita; il primo revisore le eseguiva a parte nel proprio lavoro. Ora `revisione`
    e `protocollo_gestore` sono nella lista del modo `onde` della rete, così chi rilancia
    la rete le esegue.

20. **Bassa, prova delle uccisioni dei lavoratori con `--anticipa si`** (trovato
    eseguendo `test_interruzioni` in un modo con le opzioni sperimentali, che nessuno
    aveva eseguito). Dieci errori «ucciso da fermo senza esito.txt, ESITO senza ALLARME»:
    non un difetto del gestore. Un'esecuzione anticipata uccisa prima che un `LAVORO` la
    adotti non è il lavoro logico: il gestore la scarta, e quando il lavoro viene deciso
    lo esegue da capo (non ucciso: ogni lavoro è ucciso al più una volta), quindi nessuna
    interruzione da registrare. La prova ora legge dalla traccia le esecuzioni anticipate
    finite per segnale e non le pretende interrotte; ogni altro controllo resta, compreso
    il risultato finale identico. Le conta a parte («uccisioni di esecuzioni anticipate
    non adottate»: 10 nello scenario reale in locale).

21. **Bassa, il controllo d'identità aggiunto dal primo revisore era ancora dipendente dal
    tempo** (rilievo 12). Nella prima esecuzione della rete finale (lavoro 36741, modo
    `pn_eredita`) «interruzione senza uccisione» su un lavoro dello scenario reale, con
    due uccisioni di cui una «incerta». Causa: una sessione sospesa a cui il gestore ha
    appena chiesto di continuare come lavoro nuovo scrive ancora nella cartella del
    tentativo precedente (già completata) finché non ridirige l'uscita; la prova, che
    legge l'identità dalla cartella dopo lo stop, attribuisce l'uccisione al tentativo
    vecchio, e il gestore registra (giustamente) l'interruzione del nuovo. Non è un
    difetto del gestore. Il controllo ora è esatto per le uccisioni «certe» (cartella
    `.tmp` in corso: l'identità non può essere vecchia) e ammette al più un'interruzione
    non attribuita per ogni uccisione «incerta»; restano il conteggio totale
    (interruzioni ≤ uccisioni) e tutti gli altri controlli.

### Verifiche concluse

- **Resoconto leggero.** L'affermazione «decisioni identiche» rispetto al resoconto
  completo è falsa e non va resa vera: sono due CONFIG diverse. Il resoconto leggero
  non porta i certificati dei figli trovati dai tentativi intermedi né la soluzione
  della chiusura finale a quel budget, quindi la politica può prendere un'altra strada.
  Controesempio senza database in `test_punta` (`resoconti_diversi`, grafo
  `manager/tests/fixtures/gestore3_resoconto.grafo`, budget 8, tabella da 64 voci,
  guardia 1): con il resoconto completo un lavoro chiude la radice, con il leggero ne
  servono di più; entrambi i certificati `VALIDO`. La proprietà che vale, ed è provata,
  è un'altra: **una sessione continuata equivale al lavoro da capo con le stesse
  opzioni**, anche dopo un'evizione per memoria, un abbandono casuale, una sessione
  morta, un'uccisione del gestore o dei lavoratori (`test_continuazione` nel modo
  `pn_leggero` della rete: stessi lavori decisi e stesso certificato del riferimento
  senza sessioni). Errata aggiunta in testa a PUNTA_MOTORE 2.2. Se un tentativo
  leggero non viene mai continuato (evizione, uccisione, fine catena) i certificati
  intermedi omessi non sono fatti persi dal registro: non erano mai stati prodotti; si
  perde lavoro utile, non correttezza. Il caso prevedibile di fine catena non allineata
  è il rilievo 14.
- **Memoria (`--memoria-gb`).** Il modello del gestore *non* è un limite superiore.
  Conta: per ogni lavoro in corso il modello M(B) = tabella + resto (LAVORATORE_PER_LAVORO
  6), o la memoria già misurata della sessione che continua se maggiore; le sessioni
  sospese con la loro Pss_Anon misurata alla pausa; le sessioni abbandonate fino alla
  morte del processo; 0,4 GB per verifica in corso; con `--anticipa si`, la riserva fino
  al budget finale della catena. Non conta: il gestore stesso (Python, cresce con il
  grafo), il processo `servizio`, una verifica che usi più di 0,4 GB, il classificatore,
  un lavoratore oltre il suo modello (il «resto» è una stima log-lineare, non un tetto),
  la crescita di una sessione dopo la pausa, la cache delle pagine (recuperabile, e per
  questo giustamente fuori). Correzione (rilievo 17): `gestore/memoria.py` legge la
  memoria non recuperabile (anonima più shmem) del cgroup del lavoro, il più vicino
  antenato con un limite, al più una volta al secondo; il gestore usa
  max(modello, misura), togliendo dalla misura ciò che il modello toglie apposta (la
  sessione che il lavoro continua; per la previsione, le sessioni già abbandonate in
  rilascio). È una decisione fisica (quando lanciare, quali sessioni lasciare), mai
  logica. Senza un cgroup con limite (portatile) resta il modello. La soglia sicura
  misurata è nella Parte 2.
- **Disco pieno.** Nuovo punto di prova `disco_pieno` (prove.py): l'n-esima scrittura
  durevole (gruppo del registro, record di un pacco, file atomico) scrive metà dei byte
  e fallisce con ENOSPC. Nuova prova in `test_interruzioni` (tutti i modi in cui gira):
  il gestore si ferma con un errore (non prosegue con un record troncato in mezzo a un
  file), non lascia lavoratori, e la corsa successiva arriva allo stesso esito e allo
  stesso certificato del riferimento. Riuscita localmente in tre modi (5 fermate per
  scenario) e nella rete finale. Il registro e i pacchi di una generazione nuova vanno in
  file nuovi, quindi un record troncato resta sempre in coda al suo file. Nessun difetto
  trovato.
- **Interruzioni con le vie nuove.** `anticipa` non scrive nel registro: crea cartelle
  di lavoro complete e indirizzate dal contenuto, adottate solo da un `LAVORO` identico
  (come gli anticipi della politica onde); `conservazione` scrive solo il blocco
  `CONSERVA`. Prove: uccisioni casuali del gestore e dei lavoratori con
  `--anticipa si --gestione-sessioni costo` in `test_continuazione`; l'intera
  `test_interruzioni` (uccisioni casuali, ogni punto di crash, disco pieno, uccisioni dei
  lavoratori) e `invarianti` (due gestori, registri corrotti, CONFIG precedente) in un
  modo con le due opzioni attive, localmente e nel lavoro finale. Nessun difetto trovato
  oltre al 16.
- **Due gestori.** Restano i controlli di inode di LOCK, generazione e segmenti
  successivi; le prove con intercalamenti forzati e rimozione di LOCK passano anche con
  le opzioni nuove. Il blocco `CONSERVA` è condiviso solo fra copia e cancellazioni e non
  sostituisce LOCK.
- **Determinismo 1 contro N processi, con ogni opzione nuova.** `test_continuazione`
  confronta con il riferimento senza sessioni (2 processi, un processo per lavoro):
  sessioni, `costo`, `anticipo`, `anticipo` con memoria minima, 0 e 1 sessioni, memoria
  minima, abbandoni casuali, sessioni che muoiono o rispondono male, un solo processo:
  stessi lavori decisi, stesso certificato. Le evizioni (per memoria, ora anche per la
  misura del cgroup) cambiano solo il costo, perché un lavoro continuato ha gli stessi
  file del suo gemello da capo con le stesse opzioni.

### Percorsi esaminati senza altri difetti individuati

- **Composizione e cicli:** il massimo punto fisso NON_PERDE accetta insiemi
  chiusi anche ciclici; PERDE usa il minimo punto fisso con ranghi. Le stime
  e i punti fissi ottimistici della pianificazione non scrivono fatti.
  La composizione passa dal verificatore completo, comprese le uscite.
  Risposte condizionali non hanno un percorso speciale verso FATTO.
- **Indizi:** il minimo punto fisso delle sconfitte per indizio non presume
  perso un ciclo solo perché non trova una dimostrazione; parte da sconfitte
  e indizi espliciti. Un limite del budget produce IGNOTO nel lavoratore,
  non un nuovo indizio di sconfitta. INDIZIO in figli.txt viene da un
  terminale o dalla propagazione di sconfitte per indizio, non da un numero
  pn saturo. Questo argomento presuppone il lavoratore corretto: un
  lavoratore che mente può naturalmente inventare PERDE_INDIZIO anche con
  un database corretto. Non è una sconfitta certificata.
- **Ordine fisso:** fatti e dati usati dalla politica provengono dai lavori
  consumati nel loro ordine logico. Una verifica anticipata non rende
  utilizzabile il lavoro in ritardo. Sessioni, abbandoni e anticipi sono solo
  stato fisico.
- **Registro e pacchi sotto interruzione:** un gruppo PASSO/ONDA incompleto
  è scartato intero; una riga corrotta nel mezzo ferma la ripresa. ESITO e
  FATTO duplicati sono applicati una volta. Il pacco viene sincronizzato
  prima di rimuovere la cartella del lavoro; una scrittura fallita la lascia
  recuperabile. Le copie dei certificati diventano durevoli prima di ESITO.

## Parte 2 — velocità

### 2.0 Il giro esplorativo del primo revisore (lavoro 36731)

Lanciato dal primo revisore prima dell'interruzione, da uno stato intermedio del codice
(prima di `--anticipa` e dei rilievi 13–20): quattro configurazioni su P20_0W (20 minuti,
fronte pieno), un campione ciascuna, poi i gradini da 16–18 pezzi; il lavoro ha esaurito
i 120 minuti durante il sesto bersaglio, quindi i gradini P16_1B e P18_4W e i profili del
gestore non ci sono. Nodo cpu05, carico all'inizio 0,58; durante le corse 22–25 (i 28
lavoratori). Opzioni di PUNTA_MOTORE 7.3, `--memoria-gb 160`.

| Bersaglio | Corsa | Esito | Lavori | Espansioni | di cui rifatte | Slot liberi | Sessioni max (n / GiB) | Abbandoni per memoria | Picco PSS (GiB) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| P20_0W | A: catena 4, ordine | non chiuso | 328 | 14,4 G | 45% | 13% | 17 / 19,4 | 76 | 158 |
| | B: catena 4, costo | non chiuso | 360 | 14,7 G | 34% | 13% | 18 / 34,6 | 68 | 153 |
| | D: catena 0, ordine | non chiuso | 315 | 14,4 G | 50% | 14% | 23 / 90,5 | 197 | 158 |
| | C: catena 0, costo | non chiuso | 359 | 14,9 G | 33% | 15% | 28 / 110,5 | 138 | 154 |
| P16_0W | A: catena 4, ordine | NON_PERDE, 251 s | 90 | | | 86% | | | |
| | C: catena 0, costo | NON_PERDE, 183 s | 96 | | | 84% | | | |

Lettura. `costo` non cambia le decisioni (i primi 441 lavori decisi sono identici fra A e
B e fra D e C: è solo esecuzione fisica) e abbassa il rifatto a fronte pieno di 11–17
punti, restando però lontano dal 10%. Sui gradini, catena unica con `costo` conferma
PUNTA_MOTORE 6.3 (251 → 183 s su P16_0W). Gli slot liberi a 20 pezzi (13–15%) sono quasi
tutti «decisi ma non lanciati» (9–12% degli slot-secondi): l'ammissione per memoria con
`--memoria-gb 160`, non la forma del fronte (0,1–3%) né il gestore (1%). Un campione per
configurazione: indicazioni, non misure; le misure ripetute sono in 2.1.

### 2.1 Lavoro rifatto a fronte pieno: misura ripetuta (lavoro 36736)

Codice finale (salvo le modifiche successive elencate in «Riproduzione», nessuna delle
quali tocca l'esecuzione misurata qui), nodo cpu05, carico all'inizio 0,28; durante le
corse 17–24. P20_0W, 13 minuti per corsa (invece di 20, per avere due ripetizioni di tre
configurazioni in un lavoro), ordine O B X X B O. Opzioni di PUNTA_MOTORE 7.3 (catena 4,
finestra 168, resoconto leggero, `--perdite indizio`, `--dividi utile`, budget massimo
256 B0, `--sessioni 400`, `--memoria-gb 160`); O = esecuzione nell'ordine deciso (la
raccomandazione di prima), B = `--gestione-sessioni costo`, X = B più `--anticipa si`.

| Corsa | Lavori decisi / consumati | Espansioni | di cui rifatte | Lavoro nuovo (fatte − rifatte) | Slot liberi | di cui «decisi, non lanciati» | Abbandoni per memoria | Sessioni max (n / GiB) | Picco PSS (GiB) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| O1 | 324 / 290 | 7,97 G | 43% | 4,53 G | 13% | 11% | 66 | 17 / 23,1 | 142 |
| O2 | 322 / 289 | 7,71 G | 43% | 4,39 G | 13% | 11% | 65 | 18 / 16,8 | 144 |
| B1 | 322 / 289 | 8,65 G | 30% | 6,04 G | 14% | 10% | 39 | 17 / 38,9 | 155 |
| B2 | 325 / 291 | 8,53 G | 33% | 5,73 G | 13% | 11% | 42 | 18 / 16,8 | 151 |
| X1 | 441 / 313 | 8,56 G | **15%** | **7,29 G** | 27% | 7% | **0** | 7 / 34,7 | 162 |
| X2 | 441 / 313 | 8,62 G | **15%** | **7,35 G** | 26% | 7% | **0** | 8 / 26,4 | 163 |

- **Stesse decisioni.** Le sequenze dei lavori decisi coincidono in tutte e sei le corse
  sul prefisso comune (322–324 lavori): le tre configurazioni cambiano solo l'esecuzione
  fisica, come promesso. X percorre la stessa sequenza più in fretta: 441 lavori decisi
  in 13 minuti contro 322–325.
- **Lavoro rifatto: dal 43% al 15%** con X (30–33% con B), nessuna sessione abbandonata
  per memoria (65–66 con O). Nessun anticipo scartato: ogni esecuzione anticipata è stata
  poi decisa identica e adottata (`anticipo_scartate` 0; in X2 un limite di 1,3·10^8
  espansioni per gli anticipi ancora in corso alla fine della corsa).
- **Lavoro nuovo per unità di tempo: +64%** con X (7,3 G contro 4,5 G in 13 minuti;
  +32% con B). Le ripetizioni differiscono di meno del 3% (O 3%, B 5%, X 1%).
- **Prezzo:** slot liberi 26–27% invece di 13% (7% per l'ammissione, il resto senza
  lavoro deciso da lanciare, 2.2): X riserva per ogni catena aperta la memoria del suo
  budget finale e non apre catene nuove che non potrebbe finire; meglio un core fermo
  che un lavoro rifatto. E il picco PSS supera la soglia di 2–3 GiB (162–163
  con `--memoria-gb 160`): il modello non conta gestore, servizio e verifiche, e X lo
  porta a saturazione. Sul cluster non esiste un cgroup di memoria per lavoro (il lavoro
  sta in `/system.slice/pbs.service`, senza limite), quindi la misura del rilievo 17 qui
  non si attiva: vedi 2.4.
- **Criterio d'uscita del mandato (rifatto sotto il 10%) non raggiunto** a fronte pieno:
  15%. Il resto viene da catene che ripartono da capo a ogni fattore 4 (la tabella della
  catena successiva è più grande); `--catena 0` lo toglierebbe, ma a fronte pieno costa
  memoria (PUNTA_MOTORE 6.3) e con X le catene uniche riserverebbero 4 GiB l'una fin
  dal primo lavoro: non misurato.

### 2.2 Gradini da 16–18 pezzi e slot fermi (lavoro 36738)

Nodo cpu05, carico all'inizio 0,20 (coda di 36736 nelle medie lunghe); fra una corsa e
l'altra 2–4. Ordine O Z Z O per bersaglio, `--memoria-gb 160`; Z = X di 2.1.

| Bersaglio | Corsa | Tempo (s) | Lavori | Espansioni | di cui rifatte | CPU lavoratori (s) | Anticipi scartati (espansioni / CPU s) | Slot liberi | di cui «fronte» / gestore | Picco PSS (GiB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P16_0W | O | 244, 242 | 90 | 481 M | 156 M (32%) | 850, 844 | — | 85% | 80% / 4,5% | 39 |
| | Z | 238, 246 | 90 | 641 M | 156 M (24%) | 1 138, 1 151 | 160 M / 290 | 81% | 75% / 4,5% | 32–33 |
| P16_1B | O | 203, 207 | 109 | 508 M | 155 M (30%) | 918, 914 | — | 83% | 75% / 5,7% | 32 |
| | Z | 212, 199 | 109 | 540 M | 155 M (29%) | 994, 979 | 32 M / 71 | 81% | 73–74% / 5,5–6% | 26–27 |
| P18_4W | O | 208, 212 | 175 | 728 M | 241 M (33%) | 1 358, 1 350 | — | 74% | 64% / 8,8% | 48–49 |
| | Z | 208, 213 | 175, 174 | 752 M, 688 M | 241 M, 209 M | 1 391, 1 297 | 24 M / 60 | 72% | 62–63% / 8% | 46 |

Tutti i certificati `VALIDO` in una cartella con la sola chiusura; stessi lavori decisi.

- **Sui gradini X non cambia il tempo** (differenze entro ±3%, dentro la dispersione
  delle ripetizioni) e spende fino al 34% di CPU in più (P16_0W) in anticipi poi non
  adottati, su core che altrimenti sarebbero fermi. Il rifatto (24–33%) qui non viene da
  sessioni abbandonate (zero abbandoni in tutte le corse) ma dalle catene che ripartono
  da capo a ogni fattore 4: X non lo tocca. `--catena 0` sì (PUNTA_MOTORE 6.3; 36731:
  P16_0W 251 → 183 s con `costo`), ma con X non è stato misurato.
- **Slot fermi (punto 2 del mandato): sui gradini sono il fronte della politica**, non
  la finestra (0%) né l'ammissione per memoria (≤ 1,5%): il 64–80% degli slot-secondi
  passa senza alcun lavoro deciso da lanciare, perché la politica dà un solo lavoro per
  nodo aperto rilevante e in cima a queste posizioni i nodi rilevanti sono pochi
  (PUNTA_MOTORE 4.1, 4.6). È una scelta della politica (un lavoro per nodo, nessun
  lavoro su nodi che non contano ora), ma cambiarla vuol dire lavoro speculativo su
  altri nodi, cioè proprio quello che X fa entro le catene: sui gradini non ha
  accorciato il cammino critico. Il gestore stesso tiene fermi il 4,5–9% degli
  slot-secondi (fasi di pianificazione e valutazione mentre gli slot aspettano): è la
  parte di «politica» che si potrebbe ancora togliere (valutazione incrementale, 2.3).
  A fronte pieno (20 pezzi) gli slot fermi sono l'ammissione per memoria (11%, O); con X
  17–20% «fronte» e 7% ammissione: non ho scomposto oltre il «fronte» di X (residuo).
- La scomposizione degli slot fermi in `gestore3_analizza.py` contava come «decisi, non
  lanciati» i lavori già in corso come anticipi prima della loro decisione; corretto
  (tutte le cifre qui sono ricalcolate con lo strumento corretto).

### 2.3 Il costo del gestore a scala di campagna (lavoro 36736, dopo le corse, un core)

Grafi sintetici (`manager/bench/gestore3_profilo.py`): una catena lunga di nodi espansi
(il caso peggiore per i punti fissi), un fronte largo (selezione), uno stato con dieci
lavori per nodo (ricostruzione dal registro). Tempo di una valutazione più una
decisione.

| Forma | Nodi | Prima (scansioni) | Dopo (liste di lavoro) |
|---|---:|---:|---:|
| catena | 10^4 | 16,8 s | — |
| catena | 10^5 | oltre 120 s (interrotto) | 0,76 s |
| catena | 10^6 | (stima quadratica: decine di minuti) | 18,1 s, 0,7 GiB |
| fronte, 4 decisioni | 10^6 | — | 11,1 s in tutto, 0,5 GiB |
| stato, 10^7 lavori | 10^6 | — | ricostruzione 52 s, 8,9 GiB |

**La prima cosa che si rompe** sono i tre punti fissi di `superiore.py` (NON_PERDE,
PERDE con i ranghi, indizi): scansioni ripetute di tutti i nodi finché qualcosa cambia,
quindi tempo proporzionale a nodi × profondità; su una catena di 10^5 nodi una sola
valutazione non finisce in due minuti. Sostituiti da liste di lavoro (contatori dei
successori buoni o non ancora decisi, coda per i ranghi in ordine crescente): lineari.
Stessi insiemi e **stessi ranghi** (il rango di un nodo dell'avversario è 1 + il minimo
dei ranghi dei successori, e la coda li estrae in ordine crescente; per X 1 + il
massimo): la prova `test_worklist_fixed_points_match_scans` li confronta con le vecchie
scansioni (tenute in `manager/bench/gestore3_punti.py` solo come riferimento) su 1000
grafi casuali con trasposizioni, duplicati, cappi e cicli; la rete intera passa con le
stesse decisioni; il profilo su una catena di 2000 nodi dà la stessa scelta con e senza
(prova locale, senza tempi).
**Il limite successivo** è il costo lineare di ogni valutazione: a 10^6 nodi 11–18 s
(numeri della politica, punti fissi, discesa della selezione, in parti simili), a 10^7
nell'ordine dei minuti per ogni versione dello stato logico; la memoria (circa 0,7 GiB
per 10^6 nodi, 9 GiB per 10^7 lavori nello stato) non è ancora il limite. Il rimedio è
una valutazione incrementale (aggiornare numeri e punti fissi lungo gli antenati del
nodo cambiato): non fatto.

Scartato: un cursore di selezione riutilizzato fra decisioni (`politica.Selettore`,
lasciato dal primo revisore spento e mai misurato). La sua correttezza dipendeva da
un'ipotesi non dimostrata (che un nodo segnato in volo torni libero solo dopo un cambio
di versione); tolto insieme alla sua prova.

### 2.4 Memoria per 28 lavoratori in un lavoro da 190 GB, misurata

Picco PSS dell'albero di processi del gestore (campioni di `minipilota.py`), P20_0W a
fronte pieno, cpu05:

| Configurazione | `--memoria-gb` | Picco PSS (GiB), per corsa | Lavori |
|---|---:|---|---|
| O (ordine) | 160 | 158 (36731), 142, 144 | 36731, 36736 |
| B (costo) | 160 | 153 (36731), 155, 151 | 36731, 36736 |
| X (anticipa + costo) | 160 | **162, 163** | 36736 |
| X (anticipa + costo) | 170 | 177, 175 | 36738 |
| O, catena 4 e 16 (PUNTA_MOTORE 6.2–6.3) | 180 | 176 (catena 4), 178 (catena 16) | 36716, 36724 (cpu04) |

Con X il gestore porta la memoria fino alla soglia e la supera di 2–7 GiB (ciò che il
modello non conta, 2.1). **Valore raccomandato: `--memoria-gb 160`**, misurato: picco
163 GiB, 27 GiB sotto il limite del lavoro. Con 170 il picco arriva a 177 (13 GiB di
margine) e il lavoro nuovo cresce solo del 3–4% (7,5–7,6 G contro 7,3 G in 13 minuti):
non vale il margine. Il limite di 190 GB su questo cluster non è un cgroup per lavoro
(i processi stanno in `/system.slice/pbs.service`): la misura del cgroup (rilievo 17)
qui non si attiva, e la sicurezza viene dal margine misurato, non da un limite garantito.

## Configurazione raccomandata

```
dama_gestore crea ... --politica pn --finestra 168 --continuazione si --catena 4 \
    --resoconto leggero --perdite indizio --dividi utile   (come PUNTA_MOTORE 7.3)
dama_gestore esegui ... --esecutore servizio --processi 28 --sessioni 400 \
    --memoria-gb 160 --anticipa si --gestione-sessioni costo
```

Rispetto a PUNTA_MOTORE 7.3 cambiano solo due opzioni di `esegui` (esecuzione fisica,
stesse decisioni) e la soglia di memoria, ora misurata. Guadagno misurato: a fronte pieno
+64% di lavoro nuovo nello stesso tempo e rifatto dal 43% al 15%; sui gradini fino a 18
pezzi nessuna differenza di tempo (±3%) e fino al 34% di CPU in più su core altrimenti
fermi.

## Provato e scartato, o lasciato aperto

- `politica.Selettore` (cursore di selezione): tolto, mai misurato e corretto solo sotto
  un'ipotesi non dimostrata (2.3).
- `--gestione-sessioni costo` da solo: misurato (+32% di lavoro nuovo, rifatto 31%),
  tenuto come parte di X; da solo è dominato da X.
- Criterio d'uscita «rifatto sotto il 10%» del mandato: **non raggiunto** (15% a fronte
  pieno, 24–33% sui gradini, dove viene dalle catene e non dalle sessioni). Prossimo
  passo: X con `--catena 0` o 16 sui gradini (memoria libera) e una tabella che cresca
  invece di ripartire da capo (lato lavoratore, fuori da questo mandato).
- Slot fermi sui gradini: sono il fronte della politica; nessuna modifica di politica è
  stata misurata migliore (X non accorcia il cammino critico).
- Costo del gestore oltre 10^6 nodi: valutazione incrementale non fatta (2.3).

## Riproduzione e lavori sul cluster

Solo `scripts/cluster/sol_job.sh`, nodo `cpu05`, un lavoro alla volta. Script in
`manager/bench/cluster/gestore3_*`.

| Job | Etichetta | Nodo, carico iniziale | Contenuto | Esito |
|---|---|---|---|---|
| 36726 | gestore3 | cpu05, 0,07 | rete completa sul riferimento iniziale, 28 CPU | RETE VERDE: gestore 9/9, ASan+UBSan 5/5; sola ablazione ammessa 16/20, 13/20, 13/20 e 229/229 per m=1 e m=2 |
| 36729 | gestore3 | cpu05, 0,29 | riproduttori contro il gestore iniziale e rete delle prime correzioni, 28 CPU, 128 GiB | RETE VERDE e REVISIONE VERDE (non sul codice finale) |
| 36731 | gestore3 | cpu05, 0,58 | `gestore3_03_sessioni.sh`: esplorazione sessioni (2.0), da uno stato intermedio del codice | esaurito il tempo al sesto bersaglio; profili non eseguiti |
| 36736 | gestore4 | cpu05, 0,28 | `gestore3_05_abba.sh`: P20_0W O B X X B O, 13 minuti; profili del gestore (2.1, 2.3, 2.4) | completo |
| 36738 | gestore4 | cpu05, 0,20 | `gestore3_06_gradini.sh`: P16_0W, P16_1B, P18_4W O Z Z O; P20_0W X con 170 GiB (2.2, 2.4) | completo, ogni certificato `VALIDO` |
| 36741 | gestore4 | cpu05, 1,33 | `gestore3_04_finale.sh`, prima versione | RETE ROSSA per il rilievo 21 (prova); due errori dello script (decimo modo con `--perdite indizio` su scenari in modo certo; due riproduttori di `test_punta` cercati nel file iniziale): corretti |
| **36743** | gestore4 | cpu05, 0,43 | `gestore3_04_finale.sh` sul **codice finale**: rete completa, riproduttori uno per uno contro `6d2003d`, decimo modo con `--anticipa si --gestione-sessioni costo` | **RETE VERDE** (gestore 9/9 compresi `revisione` e `protocollo_gestore`, ASan+UBSan 5/5, sola ablazione ammessa 16/20, 13/20, 13/20, 229/229 per m=1 e m=2); 20 riproduttori su 20 falliscono sul gestore iniziale per il motivo dichiarato e passano; 3 proprietà passano su entrambi; 9 prove del codice nuovo passano; decimo modo verde: **REVISIONE VERDE** |

Carico: le corse di misura (36736, 36738) sono partite con il nodo scarico (0,28 e 0,20) e
durante le corse il carico è quello dei nostri 28 lavoratori (17–24 a fronte pieno, 2–6
sui gradini); nessun altro lavoro sul nodo risulta nelle righe di carico. Le conclusioni
poggiano comunque su quantità indipendenti dal carico (lavori decisi, espansioni,
rifatte, abbandoni, picco di memoria, CPU); i tempi dei gradini servono solo a dire «nessuna
differenza». Il lavoro 36743 (solo prove) si è sovrapposto in parte a un lavoro di un altro
ingegnere sullo stesso nodo: non contiene tempi.

Per rifare tutto, dalla radice della copia di lavoro (Git Bash), un lavoro alla volta:

```
SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_job.sh gestore4 28 120 128 manager/bench/cluster/gestore3_04_finale.sh solver manager core egdb egdb_raw verify ref corpus scripts docs
SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_job.sh gestore4 28 120 190 manager/bench/cluster/gestore3_05_abba.sh   (stesse cartelle)
SOL_FULLDB=1 SOL_HOST=cpu05 scripts/cluster/sol_job.sh gestore4 28 120 190 manager/bench/cluster/gestore3_06_gradini.sh (stesse cartelle)
```

Le tabelle: `python3 -I -B manager/bench/riassunto_punta.py _cluster/gestore4/<id>/P*_*` e
`python3 -I -B manager/bench/gestore3_analizza.py _cluster/gestore4/<id>/P*_*` (slot fermi
per causa, sequenze delle decisioni). Prove locali senza database:
`manager/tests/quick_review.sh <onde|leggero|anticipo> <test> ...` (in WSL, `nice -n 19`).
`gestore3_base.tar` è `git archive 6d2003d manager` (controllato byte per byte);
`gestore3_corretto.tar` è lo stato intermedio usato da 36731. I due
`gestore3_0*_wrapper.log` sono registri del lanciatore del primo revisore, non risultati.

## File cambiati

`manager/gestore/`: `principale.py`, `continuo.py`, `esecutore.py`, `superiore.py`
(punti fissi), `registro.py`, `istantanea.py`, `pacchi.py`, `durevole.py`, `foglie.py`,
`prove.py` (punto `disco_pieno`); nuovi `anticipo_catene.py`, `conservazione.py`,
`memoria.py`. `politica.py` torna identico a `6d2003d`. Prove: `test_revisione.py`,
`test_protocollo_gestore.py`, `gestore3_riproduttore.py`, `fixtures/`, `cerca_resoconto.py`,
`quick_review.sh` (nuovi); `test_interruzioni.py`, `test_continuazione.py`,
`test_iniezioni.py`, `test_invarianti.py`, `test_punta.py`, `lavoratore_iniettato.py`,
`run_all.sh`. Banco: `analizza.py`, `minipilota.py`, `gestore3_analizza.py`,
`gestore3_profilo.py`, `gestore3_punti.py`, `cluster/gestore3_0[1-6]_*.sh`. Rete:
`solver/cluster_jobs/punta_03_rete.sh` (solo la lista del modo `onde`). Documenti:
questo, `manager/README.md`, una riga di errata in PUNTA_MOTORE 2.2. Nessun sorgente del
risolutore (`solver/src/`) è stato toccato da nessuno dei due revisori, e nessuna modifica
del protocollo del lavoratore è necessaria: anche `--anticipa` usa le richieste
`sessione` e `continua` esistenti.
