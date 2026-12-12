# Kingsrow sul cluster, sotto Wine

**Stato: tutto preparato, nulla scaricato, nulla lanciato.** Questo documento descrive come far
girare Kingsrow Italian sul cluster come oracolo per l'ordine delle mosse
(`docs/ORDINE_DELLE_MOSSE.md`, sezione 8). I download partono solo dopo il sì dell'utente
sull'elenco della sezione 2. Il lancio lo fa la sessione principale, nell'ordine della sezione 7.

**Le risposte del motore restano indizi.** Ordinano le mosse da provare; nessun certificato,
nessun fatto e nessuna verifica della catena della prova dipende da esse.

## 1. In breve

- Kingsrow è una DLL per Windows (`kr_italian64.dll`). Sul cluster la carica un **nostro piccolo
  programma Windows**, `tools/ordine_mosse/wine/kr_ospite.c`, che gira sotto **Wine** dentro un
  contenitore **Apptainer**. In Wine girano solo l'ospite e la DLL non modificata.
- L'ospite parla con Python su stdin/stdout, **una richiesta per riga, una risposta per riga**.
  Lo stesso canale servirà poi al gestore.
- Il programma che guida il motore è lo stesso del PC, `tools/ordine_mosse/kingsrow_guida.py`,
  con un secondo modo: `--motore ospite --comando "<comando che avvia l'ospite>"`. Sonda,
  validazione, lotto, ripresa, motori in parallelo e salvaguardie restano quelli di prima.
- Due comandi nuovi: `confronta` (stesse posizioni del PC, stessa mossa? stesso segno? stesso
  ordine?) e `velocita` (migliaia di nodi al secondo con 1, 7, 14, 21, 28 motori insieme).
- Prove: tutte verdi su Windows e su Linux (WSL), con un ospite finto in Python e con l'ospite C
  vero compilato e provato contro **DLL finte**. Il motore vero non è mai stato eseguito.

## 2. Che cosa si scarica, da dove, quanto (stime)

Tutto sul **nodo di login** del cluster, l'unico di cui si sa che raggiunge Docker Hub e
archive.ubuntu.com. Sul PC non si scarica nulla.

Le dimensioni sono **stime dichiarate**, non misure. Il passo 0 della sezione 7 le misura
davvero prima di installare qualunque pacchetto.

| # | Che cosa | Da dove | Stima |
|---|---|---|---:|
| 1 | Immagine base `ubuntu:24.04` (amd64) | Docker Hub (`registry-1.docker.io`) | ~30 MB compressi, ~80 MB estratti |
| 2 | Indici dei pacchetti (`apt-get update`: noble, noble-updates, noble-security, noble-backports) | `archive.ubuntu.com`, `security.ubuntu.com` | 30–50 MB |
| 3 | Wine 9.0 di Ubuntu: `wine`, `wine64`, `libwine` | `archive.ubuntu.com` (universe) | 60–95 MB |
| 4 | Dipendenze obbligatorie di `libwine` (librerie X11, audio, GStreamer, Mesa/OSMesa con LLVM, SANE, gphoto, Vulkan, GnuTLS, Kerberos, ODBC, SDL2…) | `archive.ubuntu.com` | 100–200 MB |
| 5 | `gcc-mingw-w64-x86-64-win32` con `binutils-mingw-w64-x86-64`, `mingw-w64-x86-64-dev`, `mingw-w64-common`, `gcc-mingw-w64-base` e piccole librerie (mpc, mpfr, isl) | `archive.ubuntu.com` (universe) | 40–60 MB |
| | **Totale** | | **~260–440 MB scaricati** |

Sul disco del cluster:

- installato nell'immagine: 1,2–2 GB (stima);
- file `kingsrow_wine.sif` in `/work`: 400–700 MB (stima). `/work` ha 21 GB liberi su 50;
- la cache di Apptainer si svuota a fine costruzione (`apptainer cache clean`).

Nessun altro sorgente: niente PPA, niente pacchetti di WineHQ, niente Python per Windows, niente
Mono o Gecko (Wine li chiederebbe; sono esclusi con `WINEDLLOVERRIDES`).

**Una deviazione da decidere.** Al posto del pacchetto `gcc-mingw-w64-x86-64` installo
`gcc-mingw-w64-x86-64-win32`. Il primo è un metapacchetto che porta due compilatori
(varianti `posix` e `win32`); all'ospite ne basta uno. Risparmio stimato: circa 30 MB.

**Come si misura davvero (passo 0).** `0_misura_download.sh` scarica solo le voci 1 e 2. In una
copia scrivibile dell'immagine base esegue
`apt-get install --no-install-recommends --print-uris wine wine64 gcc-mingw-w64-x86-64-win32`.
Il comando non installa nulla: elenca ogni file `.deb` con URL e byte esatti, il totale da
scaricare e lo spazio installato. Il riassunto arriva in `_cluster/wine_misura/riassunto.txt`,
con l'elenco degli host contattati. È l'elenco preciso su cui l'utente dà il sì alla
costruzione.

## 3. Che cosa gira

```
kingsrow_guida.py  (Python del nodo, fuori dal contenitore)
  └─ figlio Python, uno per motore: gruppo di processi suo, legato alla sua CPU
       └─ apptainer exec --contain --no-home --cleanenv --pid --net --network none ... kingsrow_wine.sif
            └─ kr_avvia.sh: copia il prefisso Wine modello, poi
                 └─ wine64 kr_ospite.exe Z:\kr\app
                      └─ kr_italian64.dll (+ egdb64.dll), non modificate
```

**L'ospite (`kr_ospite.c`).** Programma C per console, compilato nel contenitore con
`x86_64-w64-mingw32-gcc`. All'avvio:

1. controlla le impronte SHA-256 di `egdb64.dll` e `engines\kr_italian64.dll`. Sono compilate
   dentro l'eseguibile; se non coincidono rifiuta e non carica nulla;
2. entra nella cartella `engines` (il motore trova i suoi pesi solo da lì);
3. fa `SetDllDirectory(<app>)`, perché `kr_italian64.dll` importa `egdb64.dll` dalla cartella
   superiore, poi `LoadLibraryEx`;
4. cerca `getmove` ed `enginecommand`, con le stesse firme della guida su ctypes:
   - `int getmove(int board[8][8], int color, double maxtime, char str[1024], int *playnow, int info, int moreinfo, CBmove *move)`
   - `int enginecommand(char str[256], char reply[1024])`

   In x64 c'è una sola convenzione di chiamata.

**Il protocollo.** Ogni risposta comincia con `@kr ` ed è un oggetto JSON su una riga. Le righe
senza prefisso, per esempio messaggi di Wine, si ignorano.

| Richiesta | Risposta |
|---|---|
| (avvio) | `{"stato":"pronto","versione":1,"pid":…,"cwd":"…"}`, oppure `{"stato":"errore","motivo":"…"}` e codice di uscita 2 |
| `PING` | `{"ok":true,"pong":true,"versione":1}` |
| `ENGINECOMMAND <testo>` | `{"ok":true,"ritorno":R,"risposta":"…"}` (testo troncato a 255 byte, come prima) |
| `GETMOVE <colore> <maxtime> <info> <moreinfo> <64 interi>` | `{"ok":true,"ritorno":R,"str":"…","board":[[…]…],"mossa":{jumps,newpiece,oldpiece,from,to,path,del,delpiece},"secondi_ospite":S}` |
| `ESCI` | `{"ok":true,"addio":true}` e codice di uscita 0 |
| richiesta non valida | `{"ok":false,"errore":"…"}`; l'ospite resta in ascolto |
| eccezione (anche dentro la DLL) | `{"ok":false,"fatale":true,"errore":"eccezione","codice":"0xc0000005",…}` e codice di uscita 3 |
| fine dell'ingresso | codice di uscita 0 |

- Le stringhe del motore sono scritte come latin-1, con `\u00XX` per i byte alti e i caratteri
  di controllo. Python le legge identiche a ctypes.
- Ogni riga viene scritta subito (flush). Un crash della DLL non è mai muto.

**Il lato Linux.** `tools/ordine_mosse/kingsrow_ospite.py` contiene:

- `MotoreOspite`, il cliente del protocollo, con gli stessi metodi del motore ctypes;
- l'ospite finto per le prove.

Ogni guasto dell'ospite (uscita, canale chiuso, riga fatale, risposta illeggibile) diventa
`OspiteMorto`. Il figlio lo registra e la guida segna la chiamata come `crash`, con il dettaglio.

**Perché non Python per Windows dentro Wine.** Leggendo il codice non ho trovato motivi seri per
preferirlo:

- servirebbe un download in più da python.org (fuori dall'archivio Ubuntu);
- dentro Wine girerebbe un interprete intero invece di poche centinaia di righe;
- ctypes sotto Wine non dà nulla che l'ospite C non dia già.

## 4. Salvaguardie

- **Rifiuto senza `--eseguo-kingsrow`**, come prima.
- **Impronte controllate tre volte:**
  - nella guida, prima di tutto;
  - nel figlio, prima di avviare l'ospite;
  - nell'ospite, prima di caricare. Sono compilate dentro l'eseguibile: un eseguibile vero non
    accetta altre DLL.

  Impronte attese:
  - `kr_italian64.dll` `91fbbd16…05de3`;
  - `egdb64.dll` `eb3dadda…7d772f3`.

  `copia_sul_cluster.sh` le ricontrolla anche sul cluster, dopo la copia.
- **Solo `getmove` ed `enginecommand`.** Niente disassemblaggio, niente modifiche alla DLL.
- **Contenimento.** Ogni motore è un figlio con un limite di tempo per chiamata. Su Linux il
  figlio è capo di un gruppo di processi suo:
  - se una chiamata supera il limite, la guida uccide tutto il gruppo (figlio, contenitore,
    Wine, ospite);
  - se muore la guida, il figlio riceve SIGTERM (`PR_SET_PDEATHSIG`) e uccide il suo gruppo;
  - con `--pid`, la morte del contenitore uccide tutto ciò che c'è dentro, `wineserver`
    compreso.

  Su Windows c'è ora un job object per figlio, non più uno solo per la guida, così l'uccisione
  di un figlio prende anche l'ospite. Le prove uccidono la guida a metà lavoro e controllano che
  nessun figlio e nessun ospite sopravviva, su Windows e su Linux.
- **Ripresa.** La chiave è la stessa di prima (posizione, tempo, mappatura, scopo): un lotto
  interrotto riparte da ciò che manca, anche con un altro numero di motori.
- **CPU.** Su Linux ogni motore è legato a una CPU logica (`os.sched_setaffinity`, ereditata
  dall'ospite). L'ordine è prima un thread per core fisico, letto da `/sys`, poi i fratelli.
  Si usano solo le CPU concesse al lavoro PBS. Il tetto di `--paralleli` è il numero di queste
  CPU; su Windows resta "una per core fisico".
- **Nessun file del motore, del libro o derivato in git.** `.gitignore` copre ora anche `*.dll`
  e `*.sif`.

## 5. Isolamento

| Misura | Come | Stato |
|---|---|---|
| Niente rete | `--net --network none`; ripiego `KR_RETE=host` | **da provare al primo lancio.** In più, la DLL non importa librerie di rete: la sua tabella di importazione elenca solo `egdb64.dll`, `SHLWAPI`, `KERNEL32`, `USER32`, `ADVAPI32`, `SHELL32` (letta dall'intestazione PE, senza disassemblare) |
| Home non montata | `--contain --no-home`; `/tmp` privato per contenitore | da provare (comportamento documentato) |
| Ambiente pulito | `--cleanenv`; le variabili di Wine vengono da `%environment` | da provare |
| Processi | `--pid` (spazio dei processi proprio) | da provare; ripiego `KR_PID=0` (resta l'uccisione del gruppo) |
| Motore in sola lettura | cartella `kr/app` montata `:ro` e senza permessi di scrittura | **da provare.** Sul PC il motore non ha creato file nelle sue cartelle. Il libro `kr_italian.odb` è spento ma forse il motore lo apre comunque: la sonda (passo 4) elenca i file prima e dopo; se il motore protestasse, ripiego con una copia scrivibile sul disco locale |
| Database in sola lettura | `db_2_10` montato `:ro` | da provare (il motore lo legge soltanto) |
| Scritture | solo il prefisso Wine del motore (disco locale del nodo, cancellato a fine lavoro). Lì finisce anche il registro `Documenti\Ed Gilbert\kr_italian.log`, se il motore lo scrive | — |
| Montaggi | solo `/kr/app` (ro), `/kr/db` (ro), `/kr/bin` (ro), `/kr/script` (ro), `/kr/lavoro` (rw) | — |

## 6. Wine: prefisso e display

**Un prefisso per motore, copiato da un modello.**

- Il modello si crea una volta per lavoro sul disco locale del nodo (`kr_prefisso.sh`:
  `wineboot --init`).
- `kr_avvia.sh` ne fa una copia per ogni motore e la cancella all'uscita.

Perché:

- **contenimento.** Con `--contain` ogni contenitore ha il suo `/tmp`, quindi il suo
  `wineserver`. Due `wineserver` sullo stesso prefisso rischierebbero di guastare i registri;
  un `wineserver` condiviso (con `/tmp` condiviso fra i contenitori) farebbe di un solo processo
  il punto di rottura di tutti i motori;
- **costo.** Un motore resta vivo per molte chiamate, quindi la copia conta poco.

Le misure del primo lancio (dimensione del modello, tempo di avvio di un ospite) decidono se
basta la copia. Il ripiego è `KR_PREFISSO=collegamenti` (`cp -al`): niente spazio e niente
tempo. Funziona perché Wine riscrive i registri con un file nuovo seguito da un rename, quindi il
modello non cambia. È da provare.

**Senza display.**

- `DISPLAY` è vuoto: Wine non carica il driver X11. Mono e Gecko sono esclusi, quindi
  `wineboot --init` non apre finestre.
- Il motore importa `USER32` ma non dovrebbe creare finestre.
- Se Wine cercasse comunque un display, il ripiego è `KR_GRAFICA_NULLA=1` (driver grafico
  "null" nel registro del prefisso). È da provare.
- Un `MessageBox` del motore senza display (per esempio un errore sul database) potrebbe
  bloccare la chiamata: la ferma il limite di tempo per chiamata e il registro lo segna come
  timeout.

## 7. Passi di lancio, in ordine

Dal PC, Git Bash, radice della copia di lavoro. Ogni passo ha un criterio di uscita. Al primo
passo che non passa ci si ferma.

| Passo | Comando | Dove gira | Scarica | Criterio di uscita |
|---|---|---|---|---|
| A. copia | `tools/ordine_mosse/wine/cluster/copia_sul_cluster.sh` | PC → `/work` | no | le due impronte lette **sul cluster** sono quelle attese; `ingressi/` contiene `lotto_pc.jsonl`, `convenzioni_pc.json` e, se c'è il libro decodificato, `libro_campione.tsv` (solo le circa 100 righe del controllo 4, non il file da 155 MB) |
| 0. misura | `tools/ordine_mosse/wine/cluster/0_misura_download.sh` | login | **sì, dopo il sì dell'utente**: voci 1 e 2 | `_cluster/wine_misura/riassunto.txt` con numero dei pacchetti, byte esatti, spazio installato, host contattati (solo `*.ubuntu.com`) |
| — | **sì dell'utente sull'elenco misurato** | | | |
| 1. immagine | `tools/ordine_mosse/wine/cluster/1_costruisci_immagine.sh` | login, `nice 19`, `ionice` idle, mksquashfs su 2 processori se possibile | **sì**: voci 1–5 (la base dalla cache) | `kingsrow_wine.sif` presente; `%test` superato (versione di Wine e compilatore); `pacchetti.tsv` registrato |
| 2. compila (facoltativo) | `tools/ordine_mosse/wine/cluster/2_compila_ospite.sh` | login, pochi secondi | no | `/work/<user>/dama/wine/bin/impronte.txt` con quattro righe |
| 3. validazione | `SOL_FULLDB=1 scripts/cluster/sol_job.sh krwine 28 120 96 tools/ordine_mosse/wine/cluster/lavoro_valida.sh tools ref` | nodo con il DB 2–10 (cpu02–cpu05), lavoro PBS | no | i passi 0–9 di `lavoro_valida.sh` (tabella sotto) |

Perché la costruzione si fa sul login e non in un lavoro:

- non si sa se i nodi di calcolo raggiungono la rete;
- la costruzione è breve e la si tiene leggera.

Se i nodi avessero la rete, lo stesso comando può girare in un lavoro.

I passi del lavoro di validazione (`lavoro_valida.sh`). Con `KR_PASSI="0 1 2 3"` si fanno solo i
primi, senza il motore vero:

| Passo | Che cosa | Criterio di uscita |
|---|---|---|
| 0 ambiente | CPU, istruzioni (`avx2`, `bmi2`, `popcnt`…), memoria, versioni, DB, impronte | nodo con il DB 2–10, impronte giuste |
| 1 compila | ospite vero e variante di prova, compilati dai sorgenti del lavoro | codice 0, impronte registrate |
| 2 prefisso | `wineboot --init` senza display | codice 0, `z: -> /` |
| 3 ospite | `verifica_ospite.py` con le **DLL finte** sotto Wine: canale, stringhe, getmove, eccezione, impronte, uscita pulita; poi tempo di avvio di un ospite | `VERIFICA OSPITE: PASSA` |
| 4 sonda | motore vero, `max_dbpieces 8` | `get gametype` = 22, `set dbpath` accettato, nessun arresto, file nuovi elencati |
| 5 valida | i quattro controlli delle convenzioni (tipo di gioco, damiera, segno, libro se c'è il campione) | VERDETTO 0, 1-2, 3 PASSA; mappatura e segno uguali al PC (`t4n`, `nero`) |
| 6 confronta db8 | 100 posizioni del lotto del PC a 1 s più i 10 nodi allscores, `max_dbpieces 8` | soglie proposte: segno concorde ≥ 90% dove \|PC\| ≥ 30, Spearman ≥ 0,8, stessa mossa ≥ 60% |
| 7 confronta db10 | le stesse posizioni, `max_dbpieces 10` | nessuna soglia: si guarda dove cambiano le risposte (fascia ≤ 10 pezzi) |
| 8 velocita | kN/s con 1, 7, 14, 21, 28 motori (`max_dbpieces 8`), poi 1 e 14 con 10; memoria campionata ogni 15 s | tabella prodotta; confronto con 2108 kN/s del PC a un motore |
| 9 pulizia | processi rimasti | nessun `kr_ospite`, `wineserver`, `kr_avvia` vivo |

Le soglie del passo 6 sono una mia proposta. Il comando le stampa con i numeri; decide l'utente.

## 8. Che cosa ci si aspetta dal confronto con il PC

- **Database diverso.** Sul PC il motore aveva il DB 2–8 con `max_dbpieces 8`; sul cluster legge
  la cartella 2–10. Con `--max-pezzi 8` (`set max_dbpieces 8`, il comando che la guida già
  mandava) il confronto è pulito: stesso database usato, stesse impostazioni. Con
  `--max-pezzi 10` le risposte possono cambiare dove la ricerca arriva a 9–10 pezzi:
  - valori esatti di database al posto delle stime;
  - patte (`value=0` o "patta di database") dove il PC dava un piccolo vantaggio.

  `confronta` riporta tutto per fascia di pezzi (≤ 10, 11–14, ≥ 15) e conta a parte i casi
  "nuovo = 0".
- **Tempo, non profondità.** A 1 s la profondità dipende dalla velocità del nodo e la ricerca non
  è deterministica. Si confrontano quindi la mossa scelta, il segno e l'ordine (Spearman), non il
  valore esatto. Anche sul PC 1 s e 10 s davano la stessa prima mossa in 61 nodi su 74.
- **Velocità.** Wine esegue il codice x86-64 della DLL direttamente, senza emulazione: il costo
  sta solo nelle chiamate di sistema, poche durante una ricerca. Conta di più la CPU del nodo.
  Il riferimento è 2108 migliaia di nodi al secondo a un motore sul PC; con quattro motori il PC
  scendeva a circa metà. `velocita` dice per ogni livello:
  - i kN/s mediani per motore e i kN/s totali;
  - il rapporto con il PC sulle stesse posizioni.

  Il livello oltre il quale i kN/s totali smettono di crescere dice quanti motori reggono i 28
  core.

## 9. Percorsi

| Che cosa | Sul nodo (Linux) | Nel contenitore | Per il motore (Windows) |
|---|---|---|---|
| motore | `/work/<user>/dama/wine/kr/app` | `/kr/app` | `Z:\kr\app` (cartella di lavoro `Z:\kr\app\engines`) |
| database 2–10 | `/scratch_local/<user>/dama/db_2_10` | `/kr/db` | `Z:\kr\db` (`set dbpath Z:\kr\db`) |
| ospite | `$SCRATCH/wine/bin` (lavoro) o `/work/…/wine/bin` | `/kr/bin` | `/kr/bin/kr_ospite.exe` (Wine accetta il percorso Linux dell'eseguibile) |
| prefissi Wine | `$SCRATCH/wine/lavoro` | `/kr/lavoro` | `C:` del prefisso |
| registri della guida | `$OUT/kingsrow` → `_cluster/krwine/<id>/kingsrow` | — | — |

`Z:` è la lettera che ogni prefisso Wine nuovo dà alla radice `/`, qui la radice del
contenitore. Sul PC la guida mandava `set dbpath <percorso Windows della cartella 2–8>`; sul
cluster `--db 'Z:\kr\db'`. Sul nodo sono definiti due percorsi del database:

- `DAMA_EGDB_FULL` = `/scratch_local/<user>/dama/db_2_10`, montato da questo lavoro;
- `DAMA_EGDB_DIR`, il 2–8 in `/work`, che qui non serve.

## 10. Rischi noti

- **Wine senza display.** `wineboot` e il caricamento della DLL dovrebbero andare senza X; un
  eventuale `MessageBox` del motore no. Passi 2–4.
- **Prefisso in parallelo.** Scelto un prefisso per motore (sezione 6). Restano da misurare
  dimensione e tempo della copia.
- **Istruzioni della CPU.** Non so quali istruzioni usi la DLL: per saperlo bisognerebbe
  disassemblarla, ed è escluso. Sul PC gira. Se un nodo non avesse un'istruzione usata (per
  esempio AVX2 o BMI2), la prima ricerca darebbe un'eccezione `0xc000001d`. L'ospite la riporta
  come riga fatale e la guida la registra come crash con il codice. Il passo 0 registra le
  istruzioni del nodo; i passi 4–5 mostrano subito il problema.
- **Memoria.** Ogni motore ha l'hash (256 MB), la cache del database (`--dbmb`, 256 MB), i pesi
  (22 MB) e Wine (stima ~150 MB). Con `max_dbpieces 10` il motore carica anche gli indici del
  database 9–10 pezzi. Per il 2–8 sono 20 MB su 4,7 GB; in proporzione, per il 2–10 (118 GB)
  potrebbero essere circa 0,5 GB **per motore**. A 28 motori servirebbero 15–35 GB; il lavoro
  chiede 96 GB e campiona la memoria.
- **Avvio.** Contenitore, copia del prefisso, Wine e caricamento del database a ogni nuovo
  figlio. Il passo 3 misura l'avvio di un ospite. Il limite di caricamento della guida resta
  240 s.
- **`PR_SET_PDEATHSIG` e binari setuid.** Il segnale alla morte del padre non passa a un
  programma setuid, come lo starter di Apptainer. Per questo la chiusura si affida all'uccisione
  del gruppo di processi (il figlio Python riceve il segnale e uccide il gruppo) e a `--pid`. Il
  passo 9 controlla che non resti nulla.
- **Costruzione.** `--fakeroot` su un file system di rete può fallire: i temporanei vanno in
  `/tmp` del login se ci sono 6 GB liberi, altrimenti in `/work`. L'opzione `--mksquashfs-args`
  si usa solo se Apptainer la offre.
- **Wine di Ubuntu 24.04 (9.0).** Non è l'ultima versione, ma è dell'archivio ufficiale.
  Vecchie DLL CheckerBoard girano sotto Wine da anni. Il primo lancio lo conferma o lo smentisce.
- **Licenza.** I file del motore stanno in `/work/<user>/dama/wine/kr` con permessi 700 (solo
  l'utente) e mai in git.

## 11. Come l'oracolo si collegherebbe al gestore (solo descrizione)

- **Il punto.** `manager/gestore/continuo.py`, metodo `dividi(n)`: quando il gestore divide un
  nodo ne elenca i figli, e oggi li ordina con `libro_guida.Guida.ordina`, i suggerimenti del
  libro (`docs/LIBRO_COME_GUIDA.md`). L'oracolo darebbe lo stesso tipo di dato: per ogni figlio
  di un nodo di X, il punteggio di Kingsrow della posizione dopo la mossa (avversario al tratto,
  positivo = buono per il Nero, la stessa convenzione del libro). La mossa migliore per X va
  prima. Per le posizioni note in anticipo, cioè lo scheletro e le uscite, basta un file di
  suggerimenti nello stesso formato, calcolato prima sul cluster: nessuna modifica al codice
  del gestore.
- **Il costo.** Circa 1 s di un core per mossa, cioè 7–8 s per nodo diviso. Lo dice 8.4: più
  tempo non migliora l'ordine.
- **La cache.** Il gestore è deterministico e lo deve restare anche se riparte. La ricerca a
  tempo di Kingsrow no: la stessa posizione può avere punteggi leggermente diversi in due
  chiamate. Ogni risposta va quindi scritta una volta sola in una cache su disco, con chiave la
  posizione (FEN canonica) più budget, impostazioni (`imposta`) e impronte del motore, e da lì
  riletta sempre. L'ordine di un nodo dipende così solo dalla cache, e una ripartenza rifà le
  stesse scelte. La cache si scrive come i registri della guida: righe JSON intere, aggiunte in
  coda; una riga troncata dopo un'uccisione si scarta.
- **Il canale.** Per le posizioni nuove create durante la corsa, un processo servitore tiene
  vivi alcuni ospiti (`MotoreOspite`) e risponde alle richieste del gestore. Usa le stesse
  salvaguardie e lo stesso protocollo, e prima di chiedere al motore guarda la cache.

## 12. File

| File | Che cosa |
|---|---|
| `tools/ordine_mosse/wine/kr_ospite.c` | l'ospite Windows (protocollo nella testata) |
| `tools/ordine_mosse/wine/kingsrow_wine.def` | definizione Apptainer |
| `tools/ordine_mosse/wine/kr_prefisso.sh`, `kr_avvia.sh`, `compila.sh` | nel contenitore: prefisso modello, avvio di un ospite, compilazione |
| `tools/ordine_mosse/wine/prova/` | DLL finte (`kr_finto.c`, `egdb_finto.c`) e `verifica_ospite.py` |
| `tools/ordine_mosse/wine/cluster/` | `comune.sh`, `copia_sul_cluster.sh`, `0_misura_download.sh`, `1_costruisci_immagine.sh`, `2_compila_ospite.sh`, `lavoro_valida.sh` (tutti LF) |
| `tools/ordine_mosse/kingsrow_ospite.py` | cliente del protocollo e ospite finto |
| `tools/ordine_mosse/kingsrow_guida.py` | `--motore ospite`, `--comando`, `--max-pezzi`, `confronta`, `velocita`; contenimento per gruppo di processi su Linux, job object per figlio su Windows |
| `tools/ordine_mosse/kingsrow_lettura.py` | `velocita_kns`, `posizioni_di_meta`, `campione_riferimento`, `confronto` |
| `tools/ordine_mosse/test_kingsrow.py` | prove (sotto) |

## 13. Prove

```sh
python -I -B tools/ordine_mosse/test_kingsrow.py
```

| Classe | Che cosa | Dove gira |
|---|---|---|
| `Lettura` | lettura delle risposte, campioni, confronto, kN/s | ovunque |
| `Guida`, `Paralleli` | backend ctypes con il motore finto (come prima) | ovunque, l'uccisione richiede gli estratti |
| `Protocollo` | cliente contro l'ospite finto: dialogo, rumore di Wine, rifiuti, morte all'avvio, morte in una chiamata, riga fatale | ovunque |
| `GuidaOspite` | backend ospite per intero: contenimento (blocco, crash, riga fatale, ripartenze, nessun ospite sopravvissuto), rifiuto dell'ospite, paralleli = un motore, rifiuti della riga di comando, impronte prima dell'ospite, `sonda` e `valida`, `confronta` ucciso a metà e ripreso con tre motori (niente fatto due volte, nessun figlio né ospite vivo), `velocita` | ovunque |
| `OspiteC` | `kr_ospite.c` compilato con mingw contro le DLL finte: dialogo, stringhe, troncamento, getmove, richieste malformate, eccezione, fine dell'ingresso, impronte, `verifica_ospite.py`, `sonda` con la guida | Windows nativo (mingw di WSL); su Linux solo con Wine; altrimenti saltata |

Le prove non eseguono mai il motore vero.

## 14. Da provare al primo lancio

1. `--net --network none` da utente non privilegiato (ripiego `KR_RETE=host`).
2. `--pid` e `--cleanenv` con lo starter setuid; che dopo un'uccisione non resti nulla (passo 9).
3. `wineboot --init` senza display (passo 2); il ripiego `KR_GRAFICA_NULLA=1`.
4. Dimensione del prefisso modello e tempo di avvio di un ospite; se servono, i collegamenti
   fisici (`KR_PREFISSO=collegamenti`).
5. Motore con la cartella in sola lettura: nessun errore all'avvio, nessuna scrittura tentata
   (passo 4).
6. Lettura del database attraverso `Z:\kr\db`; che la cartella 2–10 sul nodo contenga anche i
   file 2–8 (la nota di verifica dice di sì, 192 file).
7. Istruzioni della CPU del nodo contro quelle che la DLL usa (eccezione `0xc000001d` se ne manca
   una).
8. Memoria per motore con `max_dbpieces 10`.
9. `apptainer build --fakeroot` sul login: temporanei in `/tmp`, opzione `--mksquashfs-args`.
10. Nomi dei pacchetti e degli eseguibili di Wine in Ubuntu 24.04 (`wine64` contro `wine`, e
    `wineserver`): gli script provano tutte le varianti; `%test` lo conferma alla costruzione.
11. `x86_64-w64-mingw32-gcc` installato con la sola variante `win32` (gli script ripiegano su
    `x86_64-w64-mingw32-gcc-win32`).
