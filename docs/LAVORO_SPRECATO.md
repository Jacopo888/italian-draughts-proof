# Lavoro sprecato: secondo passaggio sul gestore

16–17 novembre 2026. Worktree `dama-sol-gestore2`, ramo `sol/gestore2`.
Revisione: `964ac70..513ffa1c889d75276b104cefc30bc4d79c4bda47`.
Modifiche non committate. Wrapper invariato, etichetta `gestore5`.
Invii sempre sul nodo di `_cluster/NODO.txt`. Ultimo acquisito: 36965 su cpu04.
**36966 acquisito**: cpu04, carico 0,88, rete principale, revisione, libro,
22 unità, contabilità, modo 11 F e due riproduttori worker ASan verdi.
PBS termina il job a 120 minuti durante il libro ASan aggiuntivo: SIGTERM,
nessun errore del sanitizzatore osservato, copertura incompleta. Non è un
verde complessivo. Risultati e output del wrapper acquisiti; nessun job attivo.
Riordinato soltanto il banco: controlli aggiuntivi in parallelo tra loro
prima della rete originale, senza togliere casi. Nessun codice operativo cambia.
**36979 acquisito**, cpu04 da NODO.txt, 28/120/190. Carico iniziale **758,25**.
Tutti i **216 lavori ASan libro verdi**, modo F verde, 22 unità e contabilità
verdi. La rete originale successiva è interrotta da PBS a 120 minuti sotto
quel carico. Nessun verde complessivo attestato. Nessun job gestore5 attivo.
Il file NODO.txt è ancora cpu04 (scritto il 16 alle 19:41). Chiesto al
coordinatore di aggiornarlo quando un nodo è libero col DB completo. **Non
inviare un altro job su cpu04 con quel carico noto.** Il prossimo lavoro è
la stessa rete 04, 28/120/190, sul nodo aggiornato, non un nuovo benchmark.
Output del wrapper in `_cluster/gestore5_final2_wrapper.log`.
Stato di consegna: **attesa del nodo dal coordinatore, attività non conclusa**.
Nessun processo locale di prova o wrapper lasciato attivo. Il diff è pulito
da errori di spaziatura; nessun file delle aree vietate modificato.

## Stato acquisito

Corrette le falle riprodotte di memoria, libro e configurazione. Non trovata
una perdita erronea della sessione nei due casi segnalati di catena unica.
Tolto il filtro generale che nascondeva gli errori di copertura del test.

Il riferimento 36896 chiude i cinque bersagli. Tutti i certificati sono
VALIDO nella sola chiusura. La contabilità fisica è completa: nessun residuo.
Domina il lavoro sugli anticipi e sulle alternative di X. I prefissi sulla
prova sono tutti riusati. Solo P14 divide un nodo già lavorato.

Prima F, 36903: meno espansioni su P18_4W, ma due mancate chiusure su P14.
Trovato e corretto un errore nell'esperimento. **36908 acquisito**: P14 chiude
in tutte e quattro le corse, con stessi lavori e certificato. Il carico ferma
il job prima degli altri bersagli. F resta spenta e non ancora raccomandata.
**36928 su cpu02: RETE VERDE, REVISIONE VERDE, libro verde**, soglie invariate,
21 unità e modo 11 F verdi. SPRECO ROSSO solo per timeout dell'ulteriore suite
libro sotto ASan (un'ora). L20 non è partito: il controllo iniziale lo impedisce.
**36952 completo**, sei chiusure per ogni variante, contabilità completa.
**36955 completo**, metro P20/P22 verde, nessuna nuova chiusura e nessun
guadagno distinto dalla dispersione. **36965 completo**, finestra 28 negativa
su L20: sposta lavoro tra categorie senza ridurlo. Nessun codice operativo
aggiunto per questa prova. Resta la rete finale 04, 28/120/190, sul codice
conservato, con controllo ASan aggiuntivo completo e partizionato.

**FEN di L20_4_B ricevuta alla ripresa.** Lista in
`manager/bench/_privati/l20.txt`, esclusa da git e copiata dal wrapper con
`manager`. Nessuna copia del libro. Contabilizzazione acquisita in 36952.

## Parte 1: rilievi e correzioni minime

I nomi seguenti sono metodi di `manager/tests/test_spreco_review.py`.
Gli archivi negativi conservano il codice iniziale del passaggio: solo manager
in `gestore5_base.tar`, solo solver in `gestore5_worker_base.tar`.
La rete finale confronta ogni riproduttore col suo codice iniziale.

| Gravità | Difetto riprodotto | Prova | Correzione |
|---|---|---|---|
| Media | Tabella crescente con tetto implicito: omessa la copia del relatore da 1 GiB | `test_growing_default_cap_counts_reporter_copy` | Applicare il ramo crescente anche col tetto predefinito di 1024 MiB |
| Media | Riserva futura da 6,2 GiB nasconde tentativo attuale da 10,2 GiB | `test_reservation_cannot_hide_current_reporter` | Massimo fra riserva e costo attuale |
| Media | Libro letto senza limite; accettate FEN e cifre rifiutate dal worker | `test_manager_bounds_hint_file_before_read`, `test_manager_rejects_worker_invalid_hints` | File regolare, limite 256 MiB prima di allocare, FEN canonica, punteggio ±100000, pezzi 0–32 |
| Media | CONFIG accetta passo zero e parametri fuori dai limiti di `crea` | `test_config_rejects_invalid_book_parameters` | Stessi intervalli di `crea`, SHA esadecimale |
| Media | Cache del gestore ignora il libro cambiato dopo la prima lettura | `test_book_change_after_cached_guide_is_rejected` | Firma con device, inode e ctime; ricontrollo prima del lancio |
| Media | `crea` può copiare contenuto diverso da quello validato; lettura concorrente può memorizzare una firma successiva | `test_create_checks_the_copied_book_content`, `test_book_change_during_read_is_rejected` | Ricontrollo dell'impronta della copia; firma prima e dopo la lettura |
| Bassa | Il nuovo ricontrollo della copia lascia uscire `ErroreLibro` o `UnicodeDecodeError` se la copia diventa malformata | `test_create_rejects_malformed_copied_book` | Stesso errore d'uso della lettura iniziale, prima di scrivere CONFIG |
| Media | `esporta` omette `libro.txt`, necessario alla ripresa | `test_export_preserves_the_book_needed_to_resume` | Aggiunto ai file statici copiati; prova anche byte e SHA |
| Bassa | Catena unica accetta soglia crescente −1 o 2^64 | `test_single_chain_requires_a_valid_growth_threshold` | Intervallo [1, UINT64_MAX] |
| Media | Worker continuato usa libro in cache cambiato conservando size e mtime | `test_server_book_cache_checks_ctime` | Firma con ctime, device e inode |
| Bassa | Worker accetta `fine junk` e metadati pezzi illegali | `test_worker_rejects_malformed_metadata` | Rifiuto nel parser |
| Bassa, misura | Il nuovo F annulla anticipi senza `fine`; l'analisi li lascia occupare slot fantasma | `test_benchmark_releases_slots_of_cancelled_run_ahead` | Rimuoverli su stop fisico, annullamento o incompletezza; annullamenti contati una volta |

Queste due modifiche al parser/cache del solver servono alla funzione libro
del gestore. Le altre due modifiche al solver pubblicano il contatore per
misurare i lavori fermati. Nessun cambiamento al percorso per espansione.

Negativi acquisiti: 36896, sei casi del gestore e due del worker, fallimento
per asserzione sul codice iniziale e successo dopo la correzione. I quattro
nuovi casi del gestore (copia, lettura concorrente, esportazione, soglia)
sono aggiunti alla rete finale. Al primo passaggio erano 19 unità verdi;
le due prove della contabilità sono verdi. La compilazione locale è verde.

### Catena unica: causa dei casi documentati

36893, diagnosi senza tempi: semi 7/tetto 1 e 31/tetto 2, uno e tre processi.
Stessi lavori e certificato. Con tre processi le continuazioni partono vive.
Con uno la radice chiude prima che siano lanciate.

Seme 7: `144f3243a8752c92` su n12 è scartato per `prossimo_oltre` perché
n12 viene diviso. La continuazione pianificata `00c8f20d1878d87a` riguarda
invece n33, predecessore `79f877de8c8adeea`, tenuto fino a `fine`. Anche nel
seme 31 i predecessori restano fino alla chiusura. La spiegazione in
CATENA_UNICA §2.7 confonde continuazioni decise ed effettivamente lanciate.
Non giustifica una correzione della politica base.

Il test prima sopprimeva ogni errore «nessuna sessione continuata». Ora ogni
scenario senza continuazioni vive deve provare che tutte quelle pianificate
non siano mai state lanciate, non abbiano ESITO e abbiano il predecessore
sospeso conservato fino a `fine`. Rimane la copertura viva per configurazione.
La richiesta originaria per scenario di `test_continuazione` è invariata.
Non si obbliga il gestore a lanciare lavori dopo la chiusura della radice.
Scala piena verde in 36915 nei modi dieci e undici. La rete complessiva va
ripetuta dopo le ultime correzioni delle prove e della copia del libro.

### Controllato senza trovare altre falle

- Catena: confrontati `argv_lavoro`, `resoconto_pieno`, `continua_nella_catena`,
  `modo_avvio`, `prossimo_oltre`, `decidi_foglia`, `inutile` e anticipo. Leggero
  sotto il tetto, pieno e sospendibile dal tetto. Divisione sul resoconto pieno.
  L'anticipo non oltrepassa la decisione al tetto. Identità UINT64_MAX coerente.
- Memoria: raddoppi strettamente prima della prossima espansione, estrazione,
  tetto e copia del relatore confrontati con `Session` e `TT::grow`. La tabella
  riserva indirizzi e cresce sul posto: non tiene due tabelle complete.
  Il resto del processo non è un limite superiore: archivio, stack, parser
  del libro e copie possono superare la stima. Il limite di 256 MiB riguarda
  l'input, non tutta la memoria del parser. La misura anonima ha ritardo fino
  a 5 s; rimane necessario margine fra 160 GiB del gestore e 190 GB PBS.
- Fuori modello: ogni relatore è ricondotto al primo antenato già modellato.
  Sessioni in rilascio contate fino alla morte. Le misure decidono ammissione
  ed evizione fisica, non nodi, budget, fatti o ordine di consumo. La regola
  che lascia partire un lavoro sovradimensionato quando tutto è fermo evita
  lo stallo. Le prove pregresse di memoria piccola e ripartenza restano.
- Libro: ordinamento e semina conservano tutti gli archi. La stima conserva
  INF e stati chiusi. Nel worker FEN validate, duplicati rifiutati, occupazione
  al più metà tabella, prodotti a 128 bit saturati a MAXF; il chiamante limita
  i numeri a [1, MAXF]. Gli indizi non scrivono risultati o certificati. Con
  opzione spenta il file non viene letto. Non emersa una prova o rimozione
  di nodo dovuta al libro.
- Identità: `configurazione.txt` e continuazione confrontano impronta del
  libro e parametri, soglia crescente e tabella. Le eccezioni di budget e
  resoconto sono quelle già previste. Round trip CONFIG 1–6 e combinazione
  libro/catena unica verdi. La nuova F usa CONFIG 7; sono provati anche
  libro/catena/F insieme e i segnaposto con le prime due funzioni spente.

La cache assume metadati coerenti del filesystem. Una modifica che conservi
anche inode e ctime non viene rilevata dalla scorciatoia. Non è un controllo
contro chi può alterare arbitrariamente il filesystem durante l'esecuzione.

## Parte 2: contabilità prima delle modifiche

`manager/bench/lavoro_sprecato.py STATE TRACE`, prima della compattazione.
`DAMA_GESTORE_CONTABILITA=1` abilita soltanto la misura. Il worker pubblica
indirizzo e base del contatore esistente all'avvio e alla continuazione.
Il gestore misura i delta dei lavori finiti; prima dello stop congela il
processo e i relatori, legge `/proc/pid/mem`, poi termina e raccoglie i figli.
Controlla discendenza e identità del processo; usa pidfd quando disponibile.
Il resoconto completo atomico prevale su un relatore già morto.

Non si sommano di nuovo i prefissi continuati. Le espansioni del relatore
sulla copia sono contate separatamente e non attribuite allo stato sospeso.
Un contatore assente invalida la completezza: non diventa zero. La prova
integrata confronta hook spento/acceso e F, stessi lavori e certificato;
toglie una misura e deve ottenere incompletezza. Un certificato valido
attribuito al nodo sbagliato non ottiene credito nella prova. Il test di stop
conta 6 espansioni del padre più 8 del relatore: totale 14.

L'unità di attribuzione è il segmento di esecuzione, non ogni posizione
visitata. «Produttore finale» è il delta del lavoro che fornisce un certificato
usato dalla chiusura; non significa che ogni nodo della sua ricerca compaia
nel certificato. I prefissi IGNOTO sono esposti a parte con riuso e perdita.
Ogni espansione fisica va esattamente in una categoria. Precedenza esplicita:
anticipo scartato, produttore, IGNOTO superato sulla prova, prima di divisione,
altro lavoro che copre il nodo, alternative di X, altro. Un'esecuzione
speculativa uccisa resta scartata anche se lo stesso id viene poi rilanciato.

Il JSON conserva segmenti, provenienza dei certificati, nodi della prova,
archi, eredità effettiva e ritardi. Questi ultimi usano l'intervallo corrente
di irrilevanza: una trasposizione può ricollegare un nodo. La prova controlla
le rientrate e transizioni con lo stesso timestamp. Dopo SIGKILL senza
osservazione fisica il rapporto dichiara incompletezza.
Controlla anche la presenza della storia degli ESITO e dei marcatori di
inizio/chiusura. Una traccia vuota era dichiarata completa: nuova asserzione
fallita prima, verde dopo la correzione. Per ora è supportata una sola
`esegui` completa: più esecuzioni nella stessa traccia, oppure uno stato
con risultati anteriori alla traccia, vengono dichiarati incompleti.

### Riferimento 36896

28 core, 190 GB, cpu05, carico iniziale 12,45. Configurazione CATENA_UNICA §5.
Cinque chiusure NON_PERDE, certificati VALIDO altrove. Nessun residuo o misura
assente. Milioni di espansioni fisiche; colonne disgiunte. «Altro» è zero.

| Bersaglio | Carico avvio | s | Totale M | Produttore finale M | IGNOTO superato M | Prima divisione M | Chiuso da altro lavoro M | Alternative X M | Anticipi scartati M |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| P14_0W | 17,82 | 542,7 | 4388,3 | 9,2 | 151,0 | 256,0 | 0 | 967,8 | 3004,3 |
| P16_0W | 27,13 | 220,1 | 992,6 | 28,4 | 92,0 | 0 | 0 | 329,7 | 542,4 |
| P16_1B | 24,73 | 152,9 | 623,3 | 18,5 | 60,0 | 0 | 0 | 347,8 | 196,9 |
| P18_4W | 29,33 | 196,3* | 1118,1 | 30,8 | 75,0 | 0 | 0 | 402,3 | 610,0 |
| P18_0W | 22,76 | 99,8 | 869,5 | 8,2 | 30,0 | 0 | 0 | 416,6 | 414,7 |

*Tempo escluso dal confronto: carico >28; ripetuto validamente in 36952.
Il conteggio resta valido. I carichi sono i primi campioni, al vero avvio del gestore.

Tutti i prefissi IGNOTO sulla prova sono riusati: 151/92/60/75/30 M, zero
gettati, zero espansioni di relatori nella configurazione raccomandata.
Sommando prefissi e produttori, le catene della prova costano rispettivamente
160,208/120,450/78,544/105,762/38,208 M. Fuori dalle catene della prova:
96,35/87,87/87,40/90,54/95,61% del lavoro fisico.

Il vecchio totale escludeva i processi ancora attivi allo stop. P14:
3,410 G completate contro **4,388 G fisiche**; P16_0: 0,679 contro 0,993 G.
I contatori completati di P16_1B e P18_4W coincidono con quelli storici
(559040067 e 1005740219). Non basta contare i lavori logici.

Solo P14 divide un nodo già lavorato, dopo 256 M. I figli ricevono stima e
budget nel gestore, nessuna tabella o archivio aperto del padre. Il prefisso
di 128 M della catena è stato conservato fino a quel punto. Gli altri quattro
bersagli non misurano alcuna occasione di eredità dopo una divisione.
Su P14 l'ultimo produttore usato finisce a 364,8 s, il tentativo poi diviso
a 516,2 s, la radice a 542,7 s. Il 6% delle espansioni può quindi pesare
molto sulla parete per l'ordine fisso di consumo.

L'ipotesi di LIBRO_COME_GUIDA §5 non è confermata su questa scala: dominano
anticipi e alternative, non tentativi persi prima delle divisioni. La misura
successiva su L20 è riportata sotto. Alcuni anticipi continuano per centinaia di secondi dopo la
perdita di rilevanza; i lavori decisi ancora attivi si fermano solo alla fine.

### Esperimento F: fermare anticipi inutili non ancora decisi

`crea --ferma-anticipi si`, **CONFIG 7, spento per difetto**. Richiede PN e
continuazione. Nessuna opzione nuova al worker. Non cambia il tetto, la
riserva o la profondità dell'anticipo. Non ripete le tre regole scartate in
CATENA_UNICA 2.3–2.6. Non cancella mai un lavoro già deciso nella sequenza
fissa. Conserva una sessione con successore già deciso. L'irrilevanza corrente
serve solo a fermare lavoro fisico: una rientrata futura può costare un
rilancio, mai togliere un fatto o cambiare il risultato del lavoro.

**36903**, carico iniziale 18,27, B–F–F–B. P14: B chiude a 555,8/618,7 s;
F resta aperto a 722,3 s entrambe le volte. Non è un guadagno. P18_4W:
B 1133,1/1141,9 M; F 621,6/609,2 M; stessa lista e certificato VALIDO.
Per il tempo sono validi solo F2 (carico 27,21, 213,5 s) e B2 (26,72,
228,8 s); gli altri due partono sopra 28. Una coppia valida non misura
la dispersione. Tutte le partizioni complete; P14 ha lo stesso prefisso deciso.

La prima F confondeva una sessione non continuabile con un lavoro inutile.
Su P14 cancellava due anticipi appena arrivati al tetto (`fine_catena`),
`c0fbeb2609d1409e` e `1bc8bfe6188a7526`. Il risultato completo serviva
ancora; quando diventavano decisi, ripartivano a freddo. Non osservate
rientrate per trasposizione nei nodi cancellati di questo esperimento.

`test_run_ahead_at_chain_end_is_still_a_useful_job` fallisce sulla prima F
e passa con `motivo_inutile(..., sessione=False)`: esclude i soli criteri
di continuabilità della sessione. La gestione ordinaria delle sessioni non
cambia. È un errore dell'esperimento, non del codice base. 19 unità e
integrazione verdi. **36908** ripete i cinque bersagli, P14 per primo;
stop su chiusura mancante, diversa sequenza o contabilità incompleta.
Prima di ogni partenza lo script attende carico ≤28, altrimenti interrompe.

### Ripresa: 36908 e controllo del contatore

cpu05, carico iniziale 24,15. Solo P14 completato, B–F–F–B. Le quattro
liste di 153 lavori decisi sono uguali (144 completati); stesso certificato, VALIDO nella sola
chiusura. Le quattro partizioni sono complete. Carico al vero avvio ≤28.

| P14 | s, intervallo di due corse | Espansioni fisiche M | Anticipi scartati M |
|---|---:|---:|---:|
| B | 616,63–699,14 | 4354,11–4367,67 | 3037,39–3038,55 |
| F corretta | 534,37–561,34 | 1347,24–1362,62 | 42,75–43,31 |

Mediane: −68,9% espansioni, −16,7% parete. È un risultato su due campioni
di un nodo condiviso; non basta a raccomandare F sulla scala intera.
Le catene della prova restano a 160,208 M in tutte e quattro le corse, con
151 M di prefissi riusati. Le alternative restano a 888–914 M. Il risparmio
viene dagli anticipi scartati, non da una diversa attribuzione della prova.
P18_4W non parte: carico persistente 51→37. Nessun suo tempo acquisito.
Tabella e ritardi in `manager/bench/gestore5_36908.md`.

Ricontrollato il messaggio «changed fixed sequence or certificate» di 36903:
F1 e F2 hanno 152 decisioni contro 153 del riferimento, nessuna divergenza
nel prefisso comune e nessuna chiusura. Il controllo cumulativo falliva per
la corsa incompleta, non per un certificato differente prodotto dalla ricerca.
Le CONFIG di B in 36903 e 36908 sono identiche; le loro 153 decisioni e il
certificato coincidono anche col riferimento 36896. La correzione di F non
ha cambiato la sequenza a F spenta. Il «lav 144» del mini-pilota conta i
lavori completati, non tutte le decisioni.

Revisione avversaria alla ripresa: il contatore è lo stesso `Stats`, pubblicato
fuori dalla ricerca. Nessuna lettura o segnale del gancio a opzione spenta;
aggiunto controllo esplicito di questa proprietà. Le sole uscite sono eventi
di traccia, mai stime, budget, fatti o scelte del gestore. Il processo fermato
deve essere figlio del gestore o del suo server; cookie di avvio e pidfd
proteggono dal riuso del PID. I relatori sono discendenti e copie dello stesso
indirizzo. Statistiche atomiche complete prevalgono se il relatore è morto.
Il confronto integrato acceso/spento controlla lista dei lavori e certificato.
Non emersa una perdita delle misure nelle corse acquisite. Rimane esplicita
l'incompletezza se un processo muore prima della lettura.

Ricontrollati anche pacchi ed ESITO: il descrittore può finire fra i file
diagnostici di un pacco, ma il gestore non lo legge per pianificare o validare.
Non entra in CONFIG o in `configurazione.txt`. La sola identità del binario
cambia, come per ogni ricompilazione. La tabella che cresce e la continuazione
non leggono il contatore pubblicato. Le prove locali aggiunte danno 20 unità
verdi e due prove integrate verdi; catena unica con F verde.

### Eredità: perché non partire da lì

PUNTA_MOTORE 4.3/4.5: passa record NON_PERDE chiusi e indizi, non tabella,
attivazioni o posizioni aperte. Beneficio storico piccolo (parete da −13%
a +2%) con costo di disco e registro. La tabella crescente conserva meglio
le catene sullo stesso nodo: elimina occasioni di eredità, non trasforma
l'archivio in stato aperto riusabile dai figli. Quattro bersagli non hanno
neppure una divisione dopo lavoro; su P14 l'eredità può aiutare i figli,
ma non recupera il tempo già speso nel padre. Non c'è una misura che
sostenga un nuovo trasferimento di stato nel worker. Prima si misura
la categoria da 197–3004 M degli anticipi scartati.

PUNTA_MOTORE 4.6 ha già misurato e tolto la limitazione alle K alternative di
X: CPU minore, parete peggiore su tre bersagli su quattro e una chiusura persa.
La categoria grande delle alternative, da sola, non giustifica ripetere quella
regola. F riduce invece gli anticipi attualmente inutili senza limitare il
fronte utile o cambiare le alternative decise.

### Metro completo delle chiusure: 36952

cpu04 da NODO.txt, zero altri job, carico iniziale 0,15. Primo campione di ogni
corsa tra 2,78 e 12,34: tutti i tempi utilizzabili. B–F–F–B, 28 lavoratori.
Tutti i 24 esiti NON_PERDE, certificati VALIDO nella sola chiusura. Stesse
liste complete e stesso certificato per ogni bersaglio. Nessuna misura assente.
Riepilogo, categorie e dispersione in `manager/bench/gestore5_36952.md`.

| Bersaglio | B secondi, due corse | F secondi, due corse | B espansioni fisiche M | F espansioni fisiche M | Variazione mediana esp. | Variazione mediana s |
|---|---:|---:|---:|---:|---:|---:|
| L20_4_B | 130,67–131,48 | 130,66–132,04 | 1424,89–1425,47 | 1416,47–1430,29 | −0,13% | +0,21% |
| P14_0W | 444,40–448,09 | 440,90–449,51 | 4376,22–4384,28 | 1407,94–1411,46 | −67,82% | −0,23% |
| P16_0W | 175,00–176,05 | 163,78–165,70 | 973,63–974,59 | 452,82–454,85 | −53,41% | −6,15% |
| P16_1B | 128,81–132,95 | 122,88–125,30 | 622,18–632,43 | 433,05–435,69 | −30,76% | −5,19% |
| P18_4W | 159,84–162,85 | 149,08–149,55 | 1120,53–1133,75 | 610,26–622,56 | −45,31% | −7,45% |
| P18_0W | 84,22–88,40 | 86,93–86,94 | 933,93–954,43 | 869,43–874,35 | −7,66% | +0,72% |

Il −16,7% di parete su P14 nel nodo condiviso non si ripete sul nodo libero.
Il risparmio di espansioni è reale, ma il cammino critico resta lo stesso.
Su P16_0/P16_1/P18_4 anche la parete migliora del 5–7%. Su L20 e P18_0 non
è misurato un miglioramento di tempo. Due campioni non danno un intervallo
di confidenza. Nel metro alto 36955 l'utile resta nella dispersione.

P14: gli anticipi scartati passano da 3033–3040 M a 38,5–40,4 M. Il ritardo
mediano di stop passa da 96–104 s a 0,076–0,138 s; massimo da 427–431 s a
0,918–1,033 s. Su P16_0 la mediana passa da 79 s a 0,13–0,16 s. Le catene
della prova conservano esattamente gli stessi contatori; il risparmio non
è uno spostamento tra categorie. Restano attivi i lavori già decisi che
l'ordine fisso deve consumare. I ritardi per ogni categoria sono nel riepilogo.

L20 B1, milioni di espansioni disgiunte: produttori 12,958; prefissi IGNOTO
sulla prova 56,000, tutti riusati; prima divisione 0; chiuso da altro lavoro 0;
alternative X **1320,262**; anticipi scartati 35,670; altro 0. Totale 1424,890.
Sette catene fisiche su 51 forniscono la prova, 68,958 M: **95,16% fuori
dalle catene della prova**. Sono 240 lavori decisi. Zero relatori non riusati,
zero prefissi della prova gettati. Il confronto con le 106 catene storiche
va letto con la nuova configurazione (catena 0 e tabella crescente).

L'ipotesi dei tentativi persi prima di divisione non spiega questo L20:
qui non ce ne sono. Non dominano neppure nodi coperti da un lavoro antenato.
Dominano alternative di X ancora rilevanti al momento del consumo. Nessun
consumo di alternativa avviene dopo la sua irrilevanza. Sette alternative
sono ancora attive allo stop: ritardo 11,78–12,02 s dalla chiusura logica
della radice, durante la composizione/verifica finale. Non è misurato quante
delle loro espansioni cadano in quel solo intervallo: non attribuirle tutte
al ritardo. Fermarle non recupererebbe il lavoro già fatto prima.

L'ultimo produttore della prova finisce a 76,670 s; il suo consumo a 118,654 s
rende subito la radice chiusa logicamente (118,655 s). Un altro produttore
finisce a 18,175 s e viene consumato a 80,598 s. Il vincolo della sequenza
fissa pesa sulla parete. Non si possono adottare risultati in ordine di arrivo
senza perdere la proprietà richiesta.

È stata eseguita una sola prova di configurazione su L20: finestra 28 contro 168,
con F, anticipi, riserva, tetto e tabella invariati. Nessuna opzione nuova.
La finestra 56 era negativa sul fronte pieno in GESTORE_PER_IL_PILOTA 9.3;
qui la prova riguarda solo il bersaglio chiuso e il ritardo appena osservato.
Non ripete K alternative, radice unica o le tre regole di anticipo scartate.
Limite di quattro minuti; se S1 non chiude non si ripete S2. A–S–S–A; A è
finestra 168 con F, S è finestra 28 con F. Se
i campioni risparmiano in mediana almeno 5% di tempo e 10% di espansioni,
controllo aggiuntivo da capo senza sessioni, stessa lista e certificato.
Nessuna promozione della finestra corta sul fronte pieno. Risultato in 36965.
Script `gestore5_11_finestra_l20.sh`, 28/30/190; validazione positiva
senza sessioni etichettata Z0, separata dalla dispersione delle corse veloci.
La rete finale resta dopo tutte le misure. Nessun prodotto nuovo da conservare
se questa sola configurazione non migliora il bersaglio.

### Verifica della metrica e correzione dei soli slot

Il metro alto usa la metrica precedente: espansioni completate meno rifatte
e anticipi completati scartati. Il limite dei tentativi incompleti è un campo
separato: non viene né sommato né sottratto nell'utile G/h. F non ottiene un
guadagno fittizio togliendo quei limiti. Le espansioni fisiche restano il
totale completo, compresi i segmenti fermati, nel nuovo rendiconto.

Trovato invece un errore di integrazione di F nell'analisi degli slot.
`anticipo_annullato` non toglieva il lavoro dall'insieme degli attivi.
Riproduttore: due slot da 0 a 4 s, A annullato a 1, B finito a 3. Prima
risultavano 7 slot-secondi occupati invece di 4. Asserzione fallita sul codice
non revisionato e sull'archivio iniziale; passa dopo la correzione. I tre
eventi di stop dello stesso segmento non raddoppiano il conteggio.
Ora 22 unità e le due prove di contabilità verdi. Log prima/dopo nel percorso
build, `spreco_slots_before.log` e `spreco_slots_initial.log`.

Le percentuali di slot liberi in `riassunto.json/programmazione` delle corse
F precedenti alla correzione sono errate. Non sono usate nel confronto.
Espansioni, tempo, utile G/h e la partizione fisica sono invariati. I dati
primari nelle tracce restano disponibili. Nessun cambiamento al gestore o
al worker; 36955, già in corso con l'analisi precedente, resta utilizzabile
per il metro richiesto. La nuova prova è aggiunta ai negativi/positivi finali.

### Metro sul fronte pieno: 36955

cpu04, zero altri job all'invio, carico iniziale 0,18. Primi campioni da
2,99 a 22,76, tutti sotto 28. P20_0W e P22_3B, 13 minuti, B–F–F–B.
CONFRONTO VERDE: prefissi comuni uguali, otto contabilità complete.
Tutte le corse restano aperte; nessun nuovo certificato di chiusura.

| Bersaglio | B: fisiche G, intervallo | F: fisiche G, intervallo | B: utile G/h, intervallo | F: utile G/h, intervallo |
|---|---:|---:|---:|---:|
| P20_0W | 9,671–9,688 | 9,641–9,652 | 35,675–35,713 | 35,638–36,298 |
| P22_3B | 11,325–11,332 | 11,348–11,375 | 45,113–46,307 | 45,095–45,707 |

Mediane dell'utile: P20 +0,77%, P22 −0,68%. Le fasce si sovrappongono.
Non è misurato un guadagno sul fronte pieno. F non ferma il lavoro deciso
e non introduce uno stallo osservabile in queste finestre. Non dimostrano
l'assenza di regressioni su corse più lunghe. Tempi osservati 783–787 s:
780 s di limite più arresto e raccolta. Dati in `gestore5_36955.md`.

Qui 6,108 G su P20 e 6,283–6,539 G su P22 precedono divisioni. Sono segmenti
attribuiti esattamente una volta, ma senza chiusura non sappiamo quali nodi
entreranno nella prova finale. Non chiamare tutto questo lavoro perso della
prova. Nessuna attribuzione fittizia a una prova ancora assente.

### Finestra corta su L20: risultato negativo, 36965

cpu04, carico iniziale 1,71; carichi delle corse 2,72–12,92. A–S–S–A,
sempre F accesa: A finestra 168, S finestra 28. Quattro NON_PERDE e certificati
VALIDO nella sola chiusura, contabilità completa, stesse sequenze entro ogni
CONFIG. S non supera le soglie prefissate, quindi Z0 non viene eseguita.
Non è una configurazione da raccomandare e non c'è nuovo codice operativo.

| L20 | s, due corse | Fisiche M, due corse | Alternative X M | Anticipi scartati M |
|---|---:|---:|---:|---:|
| A, finestra 168 | 129,75–133,34 | 1415,23–1426,96 | 1317,50–1319,54 | 26,73–40,49 |
| S, finestra 28 | 129,52–131,42 | 1420,13–1432,94 | 995,61–997,31 | 355,56–366,67 |

Mediane: −0,82% tempo, +0,38% espansioni. Le fasce si sovrappongono. I 69 M
delle catene della prova non cambiano. Quasi tutto il calo di 322 M delle
alternative riappare negli anticipi scartati. È proprio lo spostamento tra
categorie che il metro deve rifiutare. Nessun controllo da capo Z0 attestato:
era subordinato a un guadagno di almeno 5% tempo e 10% espansioni, assente.
Dati e ritardi in `manager/bench/gestore5_36965.md`.

## Registro dei job e prove

| Job | Esito acquisito |
|---|---|
| 36893 | Diagnosi catena, due semi, 1/3 processi; carico 12,02 su 4 core: nessun tempo usato |
| 36894 | Stop prima delle misure: negativo della memoria troppo debole; corretto per controllare il costo della copia |
| 36895 | Sei negativi gestore corretti; negativo cache worker sbagliava preparazione, usando due figli nuovi; ora continua la stessa sessione |
| 36896 | Otto negativi al posto previsto, positivi verdi, cinque chiusure e partizioni complete |
| 36902 | Stop prima dei benchmark: cancellazione prima della pubblicazione del contatore; hook ora attende, non conta zero |
| 36903 | Prima F: regressione P14, risparmio P18; trovata confusione sessione/lavoro al tetto |
| 36907 | Nessun benchmark: `load` riservato nell'awk del nodo; corretto in `task_load`; positivi verdi |
| 36908 | P14 B–F–F–B verde; stop prima di P18_4W per carico persistente >28 |
| 36915 | Completato, rete rossa per `due` temporizzato in pn_eredita e avvio ASan del libro senza setarch. Modo 11 F, riproduttori e contabilità verdi. Precede l'ultima gestione d'errore della copia |
| 36928 | Rete principale e revisione verdi, 21 unità e modo F verdi. Solo ASan libro aggiuntivo scade a 3600 s. L20 non parte |
| 36952 | cpu04, carico 0,15: sei bersagli B–F–F–B, 24 chiusure valide, sequenze/certificati uguali, partizioni complete |
| 36955 | cpu04, metro alto verde: P20/P22 aperti dopo 13 minuti B–F–F–B, partizioni complete, prefissi comuni uguali |
| 36965 | cpu04: finestra 28 su L20 negativa, quattro chiusure valide; −0,82% tempo e +0,38% espansioni, nessun guadagno |
| 36966 | Rete/revisione/libro, 22 unità, contabilità, modo F e due worker ASan verdi. PBS ferma a 120 minuti la suite libro ASan: incompleta |
| 36979 | cpu04, carico 758,25: tutti i 216 lavori ASan libro, modo F, unità e contabilità verdi; PBS interrompe la rete originale successiva |

### Verifiche e correzioni delle prove

Locale: compilazione e prove rapide senza database verdi. Dopo il controllo
avversario della ripresa: 22 unità e due prove di contabilità verdi. Catena
unica, continuazione, grafi, invarianti e interruzioni con F verdi. Log in
`~/dama-build/sol-gestore2-tests/*_spreco.log`. Negativi nuovi della copia
malformata e degli slot anche contro l'archivio iniziale: `AssertionError`,
non un errore di preparazione (`spreco_copy_initial.log`, `spreco_slots_initial.log`).

36915 non era verde. Solo `ablazione_A` ai conteggi ammessi 16/13/13 e 229/229;
ASan+UBSan obbligatori cinque su cinque verdi. Decimo e undicesimo modo,
riproduttori e contabilità verdi. Due problemi nelle prove:

1. `test_due` in pn_eredita lasciava A libero tra `stato` e l'avvio di B: A
   poteva chiudere con 0 prima dell'acquisizione della nuova generazione.
   Ora A resta alla pausa già esistente `lavoro:1` fino alla nuova generazione
   di B. Restano tutte le asserzioni: secondo rifiutato con 5, stato attivo,
   primo escluso con 5, B uguale al riferimento. Nessun 0 accettato. Restano
   le 30 corse casuali e gli altri cinque punti di pausa. Pulizia dei processi
   anche su errore. Tre ripetizioni locali con eredità e invarianti F verdi.
2. L'ulteriore ASan libro non usava `setarch -R`, diversamente dalla rete.
   Nove avvii fallivano per sovrapposizione della memoria shadow. Aggiunto lo
   stesso avvio della rete; nessun test o sanitizzatore rimosso.

36928, cpu02, carico 0,03, inizio 17:03:46: **RETE VERDE, REVISIONE VERDE,
`test_libro rc=0`**, nove modi più decimo e undicesimo verdi. Cinque ASan+UBSan
obbligatori verdi. Negativi al posto previsto, 21 unità e contabilità verdi.
SPRECO ROSSO solo per timeout a 3600 s dell'ulteriore CTest libro sotto ASan.
Nessun rapporto di errore del sanitizzatore. Release della stessa suite verde
in 725,73 s. L20 non parte: il controllo iniziale lo impedisce. Il ritiro
avviene alle 19:40; il ritardo non dimostra una permanenza in coda.

### Rete finale sul codice conservato

**36966 acquisito**: `gestore5_04_rete.sh`, 28/120/190, cpu04, carico 0,88,
nessun altro job all'invio. RETE VERDE, REVISIONE VERDE, libro verde. Soglie
dell'ablazione 16/20, 13/20, 13/20, 229/229; cinque ASan+UBSan verdi. Tutti i
negativi al posto previsto, 22 unità e due prove di contabilità verdi, modo
11 F verde, due nuovi riproduttori worker ASan verdi. Compilazione senza avvisi.

La fase aggiuntiva parte soltanto alle 00:59:13, dopo 99 minuti. PBS ferma il
job alle 01:20:26 con SIGTERM: mancavano quasi due terzi dei lavori ASan libro.
Le quattro parti sono a circa 18 lavori completati su 54, nessun manifesto
completo. Nessun errore ASan osservato; non basta per un verde della suite.
Il timeout interno di 2400 s non è ancora scaduto: è il limite PBS complessivo.
Non è un guasto del wrapper: i risultati sono rientrati regolarmente.
Nessuna rete complessiva finale ancora attestata. Si riordina il banco senza
toccare il prodotto: libro ASan e modo F prima della rete originale, in
parallelo tra loro, con più parti disgiunte a copertura identica.

**36979 acquisito**, inizio 01:30:29 su cpu04, carico **758,25**. NODO.txt
indicava ancora questo nodo: il wrapper mostrava un altro job, ma quel numero
non descriveva il carico. Nessun tempo di benchmark usato. La fase aggiuntiva
parte alle 01:33:33, termina alle 02:09:50. Dodici parti verdi: 216 lavori
originali a budget 2 M, B1 in ogni parte, tutti i controlli dei certificati.
Controllati anche i JSON: 18 nomi esatti per parte, nessuna sovrapposizione,
SHA del test originale, rc originale e aggregato zero, nessun errore, 72
ricerche cambiate. Nessuna asserzione globale differita serve in questa corsa.
Modo F verde; 22 unità, due contabilità, due riproduttori worker ASan verdi;
due negativi worker falliscono per asserzione come atteso.

La rete originale successiva non finisce prima del limite PBS. CTest Release
completo con la sola ablazione ammessa (229 risolti per modo); la coda del
gestore e i sanitizzatori originali restano incompleti. Non combinarli in un
falso SPRECO VERDE. Le impronte attestano che tutte le sorgenti di 36979 sono
quelle locali e che il codice operativo è identico a 36966, dove la rete
originale era verde. I due risultati restano distinti.

Il collo di bottiglia residuo della verifica è ora il nodo carico, non la
copertura ASan. Chiesto al coordinatore un aggiornamento di NODO.txt con un
nodo libero e DB completo. Nessun altro invio sul cpu04 noto a carico 758.
Appena il file è aggiornato, eseguire **la stessa rete 04**, 28/120/190;
non modificare il prodotto né ripetere i benchmark acquisiti per questo.

Il banco riordinato prepara i binari privati, poi esegue il libro ASan in
**dodici parti da 18 lavori**, insieme al modo 11 F. Dopo la raccolta di tutti
quei processi richiama la rete originale invariata. Nessun lavoro, budget o
asserzione per caso è tolto. Il file `solver/tests/test_libro.py` è invariato.
Ogni parte enumera le stesse 12 posizioni, conservando indici e semi; esegue
tutti i nove lavori dei due obiettivi assegnati, budget 2 M e verifiche dei
certificati. B1 è ripetuta in ogni parte. Il manifesto controlla SHA del test,
budget e unione esatta di 216 nomi distinti senza sovrapposizioni.

La sola asserzione globale B4 «almeno una ricerca cambiata» viene valutata
sull'unione, come nella suite originale. Una parte senza cambiamenti conserva
nel manifesto il fallimento originale e il contatore zero. Si differisce
soltanto quel preciso errore, se è l'unico; qualsiasi errore per caso resta
fatale. Il supervisore richiede almeno un cambiamento nell'intera suite.
Non si chiede a ogni singola posizione di soddisfare una proprietà globale.
Le soglie dei sanitizzatori e le altre asserzioni sono invariate.

Le parti e il modo F hanno gruppi propri. I leader conclusi sono osservati
con WNOWAIT, senza raccoglierli fino alla pulizia: PID e gruppo non possono
essere riciclati. Il supervisore termina i gruppi e raccoglie i leader anche
su timeout o SIGTERM. Il limite resta 2400 s per tutta la fase aggiuntiva.
La rete originale comincia solo dopo il suo successo. I due riproduttori
worker restano provati sia contro il binario iniziale sia sotto ASan+UBSan.
Nessuna modifica al codice operativo dopo 36966; nessun nuovo metro necessario.

Locale: sintassi shell/Python verde. Smoke sintetico in
`~/dama-build/sol-gestore2-asan-smoke2`: piano 12×18=216; copertura esatta con
un solo cambiamento globale accettata; lavoro omesso, zero cambiamenti globali,
errore per caso, errore del modo indipendente e timeout rifiutati. Processo
del modo indipendente raccolto anche al timeout. Questo non è un verde ASan
reale: resta da acquisire nel prossimo job completo.

## Riproduzione e configurazione consigliata

Riepiloghi con carico reale, categorie, riuso, ritardi e intervalli osservati:

```sh
python3 -I -B manager/bench/riassunto_spreco.py _cluster/gestore5/36952
python3 -I -B manager/bench/riassunto_spreco.py _cluster/gestore5/36955
python3 -I -B manager/bench/riassunto_spreco.py _cluster/gestore5/36965
```

Gli stessi risultati sono in `manager/bench/gestore5_<id>.md`, anche per
36896, 36903 e 36908. La metrica «utile G/h» è quella precedente: espansioni
completate meno rifatte e anticipi scartati. Non significa lavoro della futura
prova finale. I riepiloghi separano i nodi; carico effettivo >28 esclude i tempi.
Su nodo libero gli script attendono carico ≤27, lasciando margine al primo
campione effettivo. Un solo campione non misura la dispersione.

Configurazione di riferimento per il pilota ampio: CATENA_UNICA §5,
`--catena 0`, tabella crescente 500000, tetto 4096 MiB, 28 lavoratori,
`--memoria-gb 160`, sessioni 400, anticipo sì, gestione costo, finestra 168,
resoconto leggero, divisione utile; libro, eredità e catena unica spenti.
Le opzioni complete sono in `gestore5_03_scarti.sh`.

F è conservata come opzione misurata, spenta per difetto. Per ridurre il lavoro
fisico sulla scala 14–18 si può aggiungere `crea --ferma-anticipi si`: −8–68%
espansioni, −5–7% tempo su tre bersagli, nessun guadagno di tempo misurato
sugli altri due. Il pilota ampio mantiene F spenta: su L20 e sul fronte pieno
non è misurato un guadagno. Non raccomandata la finestra 28. Nessun nuovo
trasferimento di archivio, limitatore di alternative o regola di anticipo
conservato senza misure favorevoli.

Invio della rete; leggere NODO.txt ogni volta. Un solo job alla volta:

```powershell
$env:SOL_FULLDB="1"
$env:SOL_HOST=if (Test-Path _cluster/NODO.txt) { (Get-Content -Raw _cluster/NODO.txt).Trim() } else { "cpu05" }
& "C:\Program Files\Git\usr\bin\bash.exe" scripts/cluster/sol_job.sh gestore5 28 120 190 manager/bench/cluster/gestore5_04_rete.sh solver manager core egdb egdb_raw verify ref corpus scripts docs tools
```

Per riprodurre il metro: stessa invocazione con `gestore5_08_metro_completa.sh`
(28/120/190, sei chiusure), poi `gestore5_06_metro_alti.sh` (28/115/190,
P20/P22, 13 minuti per corsa). La lista L20 è sotto `_privati`, esclusa da git,
e deve esistere prima di 08. La prova negativa 11 richiede 28/30/190. Nessun
altro invio finché il job precedente non ha riportato il proprio `job.log`.
`GESTORE5_CONDIVISO=1` consente i soli contatori su cpu05 condiviso: i tempi
con carico >28 sono esclusi. I tempi raccomandati qui vengono da cpu04 libero.

Locale, solo compilazione e prove senza database:

```sh
wsl -e bash -lc "nice -n 19 bash manager/bench/cluster/gestore5_local_build.sh"
wsl -e bash -lc "nice -n 19 bash manager/tests/quick_review.sh onde spreco_review spreco_contabilita"
wsl -e bash -lc "nice -n 19 bash manager/tests/quick_review.sh spreco grafi invarianti interruzioni continuazione catena_unica"
```

Restano limiti concreti. La memoria fuori modello è campionata e richiede
margine; 160 GiB non è un limite superiore del processo. La contabilità
richiede una storia completa prima della compattazione; una misura mancante
la invalida. I contatori misurano segmenti, non il costo minimo del certificato.
Due ripetizioni e tredici minuti sul fronte pieno non coprono ogni regressione
possibile di F o ogni futura rientrata per trasposizione. Il 95% esterno alla
prova di L20 resta prevalentemente sulle alternative decise, vincolate
all'ordine fisso. Nessuna nuova chiusura di P20/P22 attestata.
