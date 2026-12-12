# La dama italiana è patta: guida ai certificati finali

> **Si vuole verificare in modo indipendente, partendo da zero?** Leggere prima
> `docs/verification/VERIFICATION_GUIDE.md` (nella cartella dei dati: `verification/VERIFICATION_GUIDE.md`, in
> inglese): è scritta per chi verifica dall'esterno e accompagna il kit della sezione 2. Questa guida resta la
> documentazione operativa di come sono stati eseguiti i controlli finali.

Questa guida è per chi ha ricevuto la cartella dei dati e il repository del progetto e vuole sapere esattamente che
cosa si afferma, sotto quali premesse, e come rifare la verifica sulla propria macchina. La versione inglese è
`docs/en/GUIDE.md`; le due hanno lo stesso contenuto.

In tutta la guida `<data>` è la radice della cartella dei dati (quella che contiene `verification/`, `bianco/`,
`nero/`, `database/`), `<db>` è una cartella con i 192 file del database dei finali (la copia del titolare è
`<data>/database/db_2_10/`; chiunque altro scarica i file dal loro autore, `VERIFICATION_GUIDE.md` 3.3) e `<repo>` è
il clone del repository (oppure l'istantanea dei sorgenti `verification/source/dama-italiana-src.tar.gz` scompattata,
sezione 4.1). Le parole chiave in `codice` (`VALIDO`, `NON_PERDE`, `--richiesta`, …) fanno
parte dei formati dei file e dell'uscita dei programmi. La sezione 8 è un glossario italiano → inglese.

---

## 1. Che cos'è

**L'affermazione.** Nella dama italiana, definita come sotto, la posizione iniziale è **patta**: il Bianco ha una
strategia che non perde mai, e il Nero ha una strategia che non perde mai.

**Il gioco.** Le regole sono quelle del file `docs/REGOLE.md` del repository (la trascrizione del progetto del
Regolamento tecnico FID 2025, capitolo 1.1; SHA-256 `8bfb2ad7…d88d73f` dopo aver sostituito CR LF con LF). Una
posizione è la disposizione dei pezzi e il tratto, senza storia e senza contatori. Chi ha il tratto e non ha mosse
legali perde. Non c'è limite di mosse; una partita infinita è patta (`docs/DESIGN.md` 2.1).

**I due teoremi**, ciascuno stabilito da un certificato controllato dal verificatore indipendente del progetto:

| | enunciato | certificato principale |
|---|---|---|
| G_Bianco | dalla posizione iniziale, tratto al Bianco, il Bianco ha una strategia che evita la sconfitta contro ogni risposta | `ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt` |
| G_Nero | dalla stessa posizione, il Nero ha una strategia che evita la sconfitta contro ogni risposta | `b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234.txt` |

Valgono entrambi, quindi il valore della posizione iniziale è patta (`docs/DESIGN.md` 2.2).

**Le premesse.** Il verificatore ha accettato entrambi i certificati (`VALIDO`) e ha stampato una premessa per
ciascuno:

```
PREMESSA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo W
PREMESSA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo B
```

I certificati si fermano su posizioni del database dei finali di Kingsrow per la dama italiana, di Ed Gilbert (2–10
pezzi), usandone l'etichetta «X non perde» (X = il giocatore di cui si dimostra il teorema). La premessa dice che
queste etichette sono **coerenti**: le posizioni etichettate «X non perde» formano un insieme in cui X può restare per
sempre (la sezione 6 dà il significato esatto). La premessa è stata **verificata** per ogni posizione con al più 8
pezzi da una scansione completa del database (304 fette, 0 violazioni). Per 9 e 10 pezzi è **dichiarata, non
verificata**. Oltre a questa premessa, il risultato poggia sulla correttezza della base fidata (sezione 7.2): il file
delle regole, il generatore di mosse e il controllore dei certificati in `verify/`, il lettore del database in
`egdb_raw/`, e il compilatore e la macchina che li hanno eseguiti.

**Che cosa c'è nella cartella dei dati.** Il kit di verifica `verification/`, l'unica parte destinata a chi verifica
dall'esterno: le due chiusure di certificati (il certificato principale di ciascun teorema e ogni certificato a cui
rimanda, direttamente o indirettamente), un'istantanea pulita dei sorgenti, l'elenco degli SHA-256 dei file del
database e i documenti e gli script del kit. Accanto, la copia di riserva privata e la provenienza del titolare: una
copia del database, il repository con la sua storia come bundle di git, e gli stati e i log delle campagne. La sezione
2 li elenca.

---

## 2. Struttura della cartella

```
<data>/
  verification/                    il kit di verifica: l'unica parte da consegnare a chi verifica dall'esterno
    README.md, VERIFICATION_GUIDE.md, CERTIFICATE_FORMAT.md
                                   i documenti del kit, in inglese (docs/verification/ nel repository)
    source/dama-italiana-src.tar.gz
                                   istantanea pulita dei sorgenti (verificatore, lettore del
                                   database, documenti, audit), senza la storia di git
    white/                         chiusura di G_Bianco: 2 098 file, 134 805 448 012 byte
                                   (era bianco/finale/)
    black/                         chiusura di G_Nero: 3 913 file, 269 136 660 700 byte
                                   (era nero/finale/)
    SHA256SUMS.database            SHA-256 di ciascuno dei 192 file del database (sezione 4.3)
    example/                       piccole chiusure vere e varianti rotte (nessun file del database)
    tools/                         check_integrity.sh, build.sh, run_verifier.sh,
                                   run_second_checker.sh, database.manifest
                                   (tools/verification/ nel repository)
  database/db_2_10/                copia privata del titolare del database WLD di Kingsrow per la
                                   dama italiana, 2-10 pezzi, 192 file, circa 118 GB; non si
                                   ridistribuisce                                           [privato]
  dama-italiana.bundle             il repository con la sua storia, come un unico bundle di git [privato]
  bianco/W/                        stato della campagna del Bianco: registro, configurazione,
                                   scheletri, pozzo delle prove, cartelle dei lavori paralleli,
                                   log del controllo finale                                [provenienza]
  bianco/stato/                    provenienza della campagna                              [provenienza]
  bianco/indice-db/                immagine dell'indice del database (indice.img) letta dal
                                   risolutore (--indice-db), non dal verificatore          [provenienza]
  bianco/C028-par-37174/           archivio della prova sul cluster 37174: composizione del
                                   ventaglio C028 con il secondo stadio parallelo
                                   (docs/CAMPAGNA.md 21.3)                                 [provenienza]
  nero/B_cpu05/, nero/B_cpu04/, nero/indice-db/
                                   stati della campagna del Nero sui suoi due nodi (dello
                                   stesso tipo di bianco/W/), e l'immagine dell'indice del
                                   database del risolutore                                 [provenienza]
  cluster_work_2026-11-23.tar      la cartella di lavoro del cluster: sorgenti come
                                   distribuiti, log dei lavori, i 304 rapporti della
                                   scansione di coerenza 2-8                               [provenienza]
  GUIDE.md, GUIDA.md               questa guida (inglese, italiano)
  README.md, LEGGIMI.md            breve descrizione della cartella (inglese, italiano)
```

**Serve per verificare:** `verification/` (le chiusure `white/` e `black/`, l'istantanea dei sorgenti per compilare il
verificatore, l'elenco del database e gli script) e i 192 file del database in una cartella `<db>`. Il database dei
finali **non** fa parte di `verification/`: chi verifica lo scarica dal suo autore (`VERIFICATION_GUIDE.md` 3.3) e lo
controlla contro `SHA256SUMS.database`. Tutto ciò che sta fuori da `verification/` è copia di riserva privata e
provenienza del titolare; la copia del database e il bundle con la storia non vanno condivisi.

Ciascuna delle cartelle `verification/white/` e `verification/black/` contiene esattamente la chiusura di un
certificato principale e nient'altro:

- un certificato **testuale**, il principale, di nome `<impronta del contenuto>.txt`;
- i certificati **binari** a cui si rimanda, ciascuno di nome `<impronta del contenuto>.bin` (Bianco 2 097, Nero
  3 912).

L'impronta del contenuto è definita in `docs/CERTIFICATI.md` 5.1: per un file testuale, lo SHA-256 dei suoi byte dopo
aver sostituito CR LF con LF; per un file binario, gli ultimi 32 byte del file, che sono lo SHA-256 di tutti i byte
che li precedono. Quindi il nome di un file `.txt` coincide con il suo `sha256sum`; il nome di un file `.bin` **non**
coincide con il suo `sha256sum` (coincide con l'impronta del file senza gli ultimi 32 byte). La sezione 4.3 mostra
come controllare entrambi.

**Provenienza, non serve per verificare.** Gli stati delle campagne contengono il registro di ogni campagna
(`registro.log`, una riga per evento), la sua configurazione, i file degli scheletri (`scheletri/<SHA-256>.txt`, la
parte alta della prova da cui è stato composto il principale), `verifica_finale.log` (il log del controllo finale,
citato in 4.6) e le tracce dei singoli tentativi. La riga del registro che annota ciascun controllo finale è:

```
11484 COMPOSIZIONE ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139 W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12 799ed7e32c0d01d38f106484b51de1245b2e0f9477ef93c62d0235bc992505a0 VALIDO 134805448012 b561e031
13302 COMPOSIZIONE b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234 W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12 b74dd7e7a1b6f7c041e532112c95f574cdd932335a02373203126c51e0d2f068 VALIDO 269136660700 3a6cc72c
```

Campi: numero progressivo, `COMPOSIZIONE`, impronta del contenuto del principale, radice, SHA-256 del file dello
scheletro, verdetto, byte della chiusura, CRC-32 della riga (`campagna/libcampagna/registro.py`). Niente nella
verifica dipende da questi file: documentano come sono stati prodotti i certificati.

---

## 3. Requisiti

- **Sistema operativo:** Linux su x86-64. Il verificatore legge il proprio eseguibile da `/proc/self/exe` e il
  lettore del database usa `mmap`/`openat` POSIX. Usati: Ubuntu 24.04 sui nodi del cluster del progetto; per questa
  guida la compilazione e le prove piccole sono state fatte anche con Ubuntu 26.04 in WSL 2. Altri sistemi non sono
  stati provati.
- **Strumenti:** `git`; CMake 3.21 o successivo (`egdb_raw/` chiede 3.21); un compilatore C++20; Ninja; `sh`, `sed`,
  `sha256sum`, `find`, `awk`. Versioni usate: sul cluster g++ 13.3.0 (Ubuntu 13.3.0-6ubuntu2~24.04.1) e CMake 3.28.3;
  per questa guida g++ 15.2.0, CMake 4.2.3, Ninja 1.13.2. Nessuna libreria esterna.
- **Disco:** i dati che servono alla verifica sono circa 522 GB (database circa 118 GB, chiusura del Bianco 134,8 GB,
  chiusura del Nero 269,1 GB). I due controlli si possono fare uno alla volta, ciascuno con il database e la propria
  chiusura. La compilazione occupa molto meno di 100 MB.
- **Memoria e tempo** (misurati sui nodi del cluster del progetto, un core, dati sul disco locale del nodo):

  | controllo finale | tempo di parete | memoria residente massima |
  |---|---|---|
  | G_Bianco | 4 h 04 min (una ripetizione del controllo); 16 045 s per il controllo dentro il lavoro di composizione | 32,2 GB |
  | G_Nero | 31 740,7 s (8 h 49 min) per il controllo; 8 h 58 min 33 s per l'intero lavoro di composizione | 37 359 624 KiB come registrato ≈ 35,6 GiB (38,3 GB) (`/usr/bin/time -v`, intero lavoro di composizione) |

  Fonti: `docs/CAMPAGNA.md` 32.3 e 34.5 per il Bianco (lo stesso documento, in 31.7 e 32.3, riporta anche «circa
  145 GB di picco» per il lavoro di composizione e lascia aperto che cosa misurasse quel numero); il log del lavoro
  del controllo del Nero per il Nero (riga `Maximum resident set size (kbytes): 37359624` di `/usr/bin/time -v`,
  riportata come «37,359,624 kB» in `docs/CAMPAGNA.md` 43; i «kbytes» di `time` sono KiB, quindi 37 359 624 KiB =
  38 256 254 976 byte). Il verificatore usa un solo thread. La sua cache di blocchi è di 256 MiB in modo
  predefinito (`--memoria`); la memoria residente comprende anche l'indice di ogni certificato e le pagine dei file del
  database mappati in memoria. I lavori avevano fino a 200 GB a disposizione; la memoria minima sufficiente non è stata
  misurata.

---

## 4. Passo per passo

### 4.1 Controlli di integrità che non richiedono la compilazione

Repository. Il bundle è la copia privata del titolare del repository con la sua storia; chi verifica dall'esterno ha
invece l'istantanea dei sorgenti `verification/source/dama-italiana-src.tar.gz`, scompattata come `<repo>` e
controllata come in `VERIFICATION_GUIDE.md` 3.3 («Source»), e salta i comandi git qui sotto. Con il bundle,
controllarlo e clonarlo:

```sh
sha256sum <data>/dama-italiana.bundle
git bundle list-heads <data>/dama-italiana.bundle
git clone <data>/dama-italiana.bundle <repo>        # aggiungere -b <ramo> se il bundle non ha HEAD
git -C <repo> fsck
git -C <repo> rev-parse HEAD:verify HEAD:egdb_raw HEAD:docs/REGOLE.md
```

Lo SHA-256 del file del bundle è scritto in `LEGGIMI.md` nella radice della cartella dei dati (il bundle contiene
questa guida, quindi la sua impronta non può essere scritta qui). L'ultimo comando stampa gli identificatori git
delle tre parti dei sorgenti che compongono il verificatore; devono essere

```
b48d83d2797493b4bff50c01999884dfb4ee4084     verify/
def6d7e25fb252b0ce84cc90558f6f395c9da9a1     egdb_raw/
ba06e20c200eb13dcd54722623e57485e879c6c6     docs/REGOLE.md
```

Questi identificatori sono gli stessi in ogni commit da `0d8bb7b` (14 novembre 2026, l'ultima modifica a questi
percorsi) alla fine della campagna, quindi qualunque commit di quell'intervallo dà i sorgenti del verificatore usato
(sezione 5.2).

Chiusure. I certificati principali sono file testuali senza CR, quindi il loro nome è il loro `sha256sum`:

```sh
sha256sum <data>/verification/white/ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt
sha256sum <data>/verification/black/b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234.txt
for d in white black; do
  find <data>/verification/$d -maxdepth 1 -type f -printf '%s\n' | awk '{n++; s+=$1} END {print n, s}'
done
```

Atteso: le due impronte uguali ai nomi dei file, poi `2098 134805448012` e `3913 269136660700`. Lo script del kit
`tools/verification/check_integrity.sh` (nella cartella dei dati `verification/tools/`) fa questi controlli e quelli
di 4.3 sui nomi di ogni file, solo con `sha256sum` (`VERIFICATION_GUIDE.md` 3.3).

**Perché basta l'impronta del principale.** Il principale elenca ogni certificato su cui si appoggia come `rif <i>
sha256:<impronta del contenuto> …`, e ogni certificato binario fa lo stesso per i propri riferimenti. Il verificatore
risolve un riferimento calcolando l'impronta del contenuto dei file della cartella del pacchetto, non dai loro nomi;
poi rilegge per intero ogni certificato della chiusura e controlla lo SHA-256 dell'intestazione, di ogni blocco di
65 536 record e dell'intero file (`E_CHECKSUM` a ogni differenza). Un file mancante dà `E_RIF_MANCANTE`, uno alterato
`E_CHECKSUM`; entrambi i casi sono mostrati su un piccolo esempio in 4.4. Quindi se il principale ha l'impronta
pubblicata e il verificatore dice `VALIDO`, la chiusura controllata è quella pubblicata, byte per byte.

### 4.2 Compilare il verificatore e lo strumento del database

I lavori sul cluster hanno compilato il verificatore esattamente con questi comandi
(`campagna/cluster/componi_nero.sh`):

```sh
cmake -S <repo>/verify -B <build> -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build <build> --target dama_verify
```

L'eseguibile è `<build>/dama_verify`. La compilazione incorpora lo SHA-256 di `<repo>/docs/REGOLE.md` (calcolato da
uno strumento compilato nello stesso passo; `verify/CMakeLists.txt`). Lasciare `DAMA_ARCH` non impostato: i controlli
finali hanno usato il bersaglio predefinito del compilatore. Lo strumento del database si compila allo stesso modo:

```sh
cmake -S <repo>/egdb_raw -B <build-egdb> -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build <build-egdb> --target egdb_tool
```

Prove facoltative del verificatore (senza il database):

```sh
<build>/dama_verify selftest                     # stampa "cert selftest: OK" e "selftest: OK", codice di uscita 0
cmake --build <build> --target verify_cert_corpus verify_perft_check verify_kingsrow2_adapter
ctest --test-dir <build> -R "selftest|cert|perft_table|impronta|kingsrow2"
```

Per questa guida questi comandi sono stati eseguiti su un clone del repository preso da un bundle di git (WSL 2,
g++ 15.2): `selftest` è passato; delle 12 prove selezionate 11 sono passate e `kingsrow2_database` è stata segnalata
come saltata, perché richiede il database (`DAMA_EGDB_DIR`). `cmake --build <build>` senza `--target` compila tutti i
programmi di prova; `ctest` senza `-R` esegue allora l'intera suite, comprese prove lunghe che per questa guida non
sono state eseguite.

### 4.3 Controlli di integrità con gli strumenti compilati

File delle regole. L'impronta incorporata nella propria compilazione e l'impronta del file devono essere entrambe
quella dei certificati:

```sh
<build>/dama_verify impronta-regole
sed 's/\r$//' <repo>/docs/REGOLE.md | sha256sum
head -7 <data>/verification/white/ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt
```

Atteso: `8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f` due volte, poi l'intestazione del
principale:

```
CERTIFICATO 1
istanza dama
tipo NON_PERDE
obiettivo W
radice W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12
regole 8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f
database kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985
```

(il principale del Nero è uguale con `obiettivo B`). Ogni certificato binario porta un'impronta delle regole e
un'identità del database nella sua intestazione (posizioni 32 e 96, `docs/CERTIFICATI.md` 5.5.3). Per ogni
certificato della chiusura il verificatore confronta l'impronta delle regole con quella incorporata in sé
(`E_REGOLE`) e, se un database è dichiarato, il database dichiarato con quello caricato (`E_DATABASE`). È così che il
file delle regole è legato ai certificati: un verificatore compilato da un `docs/REGOLE.md` diverso li rifiuta.

Ogni nome di file di una chiusura (facoltativo; legge ogni byte, e il verificatore fa comunque gli stessi controlli):

```sh
cd <data>/verification/white       # poi lo stesso in <data>/verification/black
for f in *; do [ "$(<build>/dama_verify impronta "$f")" = "${f%.*}" ] || echo "DIVERSO $f"; done
```

`dama_verify impronta` stampa l'impronta del contenuto; per un file binario prima ricalcola l'impronta dell'intero
file e fallisce se gli ultimi 32 byte non corrispondono. Nessuna uscita significa che ogni nome è l'impronta del
contenuto del suo file. (Per questa guida, nome contro impronta è stato controllato sulle copie del cluster per i due
principali e per un file binario di ciascuna chiusura; il ciclo è stato eseguito solo sull'esempio di 4.4, non sui
400 GB delle chiusure.)

Database. Controllare i file contro la tabella dei CRC-32 della libreria di Kingsrow compilata in `egdb_raw/`,
decodificare ogni blocco compresso e stampare l'identità:

```sh
<build-egdb>/egdb_tool verifica <db>
```

Atteso (`misure/2026-11-13_db_2_10_verifica/verifica.txt` nel repository contiene l'uscita integrale dell'esecuzione
del progetto): `pezzi caricati fino a 10, file 192`, `manifesto sha256
98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985`, una riga `OK` per file, `CRC: 192/192 uguali`,
`decodifica: sotto-database compressi 3346, a valore unico 56, posizioni 6701431043441, byte di codice 126138249158`,
`VERIFICA OK`, codice di uscita 0. Sul cluster ha richiesto 18 min 44 s con 123 GB di memoria residente massima, per
lo più pagine di file mappati.

Che cos'è l'identità del database `98caf23f…`. È lo SHA-256 di un breve testo, il **manifesto**, che `egdb_raw`
costruisce quando apre la cartella (`egdb_raw/README.md`, «Manifest»; `egdb_raw/src/database.cpp`,
`build_manifest`):

```
egdb_raw-manifest 1
kind kingsrow2
files 192
<nome del file> <dimensione in byte> <CRC-32 atteso, 8 cifre esadecimali>   una riga per file, nell'ordine della tabella della DLL
```

Copre i nomi, le dimensioni e i CRC-32 **attesi** (quelli della libreria di Kingsrow), non i byte dei file. Per
stamparlo: `<build-egdb>/egdb_tool --pigra manifesto <db>` (l'ultima riga è `sha256 <identità>`). Conseguenze per
chi legge: il verificatore, che apre il database allo stesso modo, controlla solo che la cartella abbia l'insieme di
file e le dimensioni attese; `egdb_tool verifica` sopra controlla il contenuto contro valori CRC-32, che rilevano la
corruzione ma non sono un'impronta crittografica.

Il contenuto è fissato da un elenco degli SHA-256 dei singoli file: `SHA256SUMS.database` nel kit (cartella dei dati:
`verification/SHA256SUMS.database`), 192 righe nel formato di `sha256sum`, una per file del database. È l'elenco che
l'audit 3 ha calcolato sulle copie usate dalla scansione e dai controllori (`docs/audit/AUDIT_3_database.md`, H2:
identico sui due nodi); lo SHA-256 del file dell'elenco è
`66b4d75eac2d5e19deedcf4abf5c4dbcc68db8a25e7ee4e86623357354ac2196`. Per controllare una copia del database contro
l'elenco, e il testo del manifesto contro l'identità `98caf23f…`, si usa lo script del kit
`tools/verification/check_integrity.sh`:

```sh
KIT=<data>/verification DB=<db> sh <data>/verification/tools/check_integrity.sh database
```

che deve finire con `INTEGRITY: PASS` (`VERIFICATION_GUIDE.md` 3.3). (Nota: `docs/CERTIFICATI.md` 5.1 descrive un manifesto fatto degli SHA-256 dei
singoli file; l'implementazione, che ha prodotto `98caf23f…`, è quella descritta qui.)

### 4.4 Prima un esempio piccolo

Prima delle esecuzioni lunghe è utile vedere il verificatore accettare e rifiutare qualcosa. La raccolta di prova
del repository contiene certificati con un segnaposto per l'impronta delle regole; dalla cartella che contiene
`<repo>` (qui chiamato `dama-italiana`) e `build`:

```sh
V=$PWD/build/dama_verify
mkdir -p esempio/pacchetto && cd esempio
R=$("$V" impronta-regole)
sed "s/@REGOLE@/$R/" ../dama-italiana/verify/tests/cert/dama/r3c2.txt > r3c2.txt
"$V" cert --richiesta NON_PERDE W W:WK14:B13 r3c2.txt; echo "exit code $?"
"$V" cert --richiesta NON_PERDE B W:WK14:B13 r3c2.txt; echo "exit code $?"
```

Uscita reale (la riga `INFO verificatore` è lo SHA-256 del proprio eseguibile e sarà diversa):

```
VALIDO
INFO verificatore 47ac2442c27d977768ce569e8d3dc948c7f4c06b7810804c448e46dbfa82f26b
exit code 0
NON_VALIDO E_OBIETTIVO_ERRATO r3c2 - dichiarato W
exit code 1
```

La stessa prova divisa in un certificato principale testuale e un certificato binario in una cartella pacchetto, come
le chiusure vere:

```sh
cat > sotto.txt <<EOF
CERTIFICATO 1
istanza dama
tipo NON_PERDE
obiettivo W
radice B:WK18:B13
regole $R
database nessuno
tutte B:WK18:B13
scelta W:WK18:B17 B:WK21:B17
tutte B:WK21:B17
fine
EOF
H=$("$V" converti sotto.txt sotto.bin); mv sotto.bin "pacchetto/$H.bin"
cat > principale.txt <<EOF
CERTIFICATO 1
istanza dama
tipo NON_PERDE
obiettivo W
radice W:WK14:B13
regole $R
database nessuno
rif 1 sha256:$H NON_PERDE W B:WK18:B13
uscita B:WK18:B13 1
scelta W:WK14:B13 B:WK18:B13
fine
EOF
P=$("$V" impronta principale.txt); mv principale.txt "pacchetto/$P.txt"
"$V" cert --richiesta NON_PERDE W W:WK14:B13 --pacchetto pacchetto "pacchetto/$P.txt"; echo "exit code $?"
cp "pacchetto/$H.bin" copia.bin
printf '\001' | dd of="pacchetto/$H.bin" bs=1 seek=300 conv=notrunc status=none     # altera un byte
"$V" cert --richiesta NON_PERDE W W:WK14:B13 --pacchetto pacchetto "pacchetto/$P.txt"; echo "exit code $?"
mv copia.bin "pacchetto/$H.bin"; mv "pacchetto/$H.bin" .                            # ripristina, poi toglie
"$V" cert --richiesta NON_PERDE W W:WK14:B13 --pacchetto pacchetto "pacchetto/$P.txt"; echo "exit code $?"
mv "$H.bin" pacchetto/
```

Uscita reale (`$H` = `cca9db83d479a6d3d48dd06fcca661ccafbb15e1cb3b906d3ba6733ddbe7b799`, `$P` =
`f2ff68a07d3a8ef8e9d28702710695c5bf5349c8ed4e2ab95fe11428deee46af`; entrambe dipendono solo dal testo qui sopra e
dall'impronta delle regole):

```
VALIDO
INFO verificatore 47ac2442c27d977768ce569e8d3dc948c7f4c06b7810804c448e46dbfa82f26b
exit code 0
NON_VALIDO E_CHECKSUM cca9db83d479a6d3d48dd06fcca661ccafbb15e1cb3b906d3ba6733ddbe7b799 - blocco 0 della sezione nodi
exit code 1
NON_VALIDO E_RIF_MANCANTE f2ff68a07d3a8ef8e9d28702710695c5bf5349c8ed4e2ab95fe11428deee46af - sha256:cca9db83d479a6d3d48dd06fcca661ccafbb15e1cb3b906d3ba6733ddbe7b799
exit code 1
```

Rinominare `pacchetto/$H.bin` con qualsiasi altro nome dà ancora `VALIDO`: i nomi non sono usati.

### 4.5 Verificare G_Bianco e G_Nero

Queste sono le righe di comando dei due controlli finali (da `verifica_finale.log`) con i percorsi del cluster
sostituiti da `<build>`, `<db>` e `<data>/verification/…`:

```sh
ROOT='W:W21,22,23,24,25,26,27,28,29,30,31,32:B1,2,3,4,5,6,7,8,9,10,11,12'

<build>/dama_verify cert --richiesta NON_PERDE W "$ROOT" \
    --db kingsrow2 <db> \
    --pacchetto <data>/verification/white \
    <data>/verification/white/ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139.txt
echo "exit code $?"

<build>/dama_verify cert --richiesta NON_PERDE B "$ROOT" \
    --db kingsrow2 <db> \
    --pacchetto <data>/verification/black \
    <data>/verification/black/b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234.txt
echo "exit code $?"
```

I due sono indipendenti e si possono eseguire uno dopo l'altro o su due macchine.

Che cosa significa ogni parte (`verify/src/cert_cli.cpp`, `docs/CERTIFICATI.md` 7.3):

| parte | significato |
|---|---|
| `cert` | il sottocomando di `dama_verify` che controlla i certificati |
| `--richiesta NON_PERDE W <radice>` | la richiesta: che cosa va dimostrato. `NON_PERDE` = «non perde» (l'altro tipo, `PERDE`, qui non si usa); `W` o `B` = l'obiettivo X, il giocatore che non perde; `<radice>` = la posizione. Il verificatore controlla che il principale dichiari esattamente questo tipo, obiettivo e radice (`E_TIPO_ERRATO`, `E_OBIETTIVO_ERRATO`, `E_RADICE_ERRATA`), quindi `VALIDO` è un'affermazione su questa richiesta e su nient'altro |
| `W:W21,…,32:B1,…,12` | la posizione iniziale nel FEN di `docs/INTERFACCIA_CLI.md` 1: tratto `W` (Bianco), pezzi bianchi sulle case 21–32, pezzi neri su 1–12, tutte pedine (una dama avrebbe una `K` davanti alla casa). In un FEN `B` è il Nero. Le virgolette sono solo per prudenza: non contiene caratteri speciali per la shell |
| `--db kingsrow2 <cartella>` | apre la cartella come database WLD di Kingsrow (tipo `kingsrow2`) con il lettore fidato `egdb_raw/`, livelli fino a 10 pezzi, file indice letti al primo uso. La sua identità (l'impronta del manifesto di 4.3) deve essere uguale alla riga `database` di ogni certificato |
| `--pacchetto <cartella>` | il pacchetto: la cartella i cui file regolari servono a risolvere i riferimenti `sha256:`. I file della cartella che il principale non raggiunge non sono controllati |
| ultimo argomento | il certificato principale |
| `--memoria <MiB>` (non usata) | dimensione della cache dei blocchi dei certificati; predefinita 256 MiB. I controlli finali hanno usato il valore predefinito. Cambia l'uso di memoria, non il risultato |

`--registro`, `--aperti` e `--fusione` esistono nella specifica ma non sono realizzate in questo verificatore (escono
con codice 2, «non implementato»). L'unica modalità è il controllo completo: ogni record di ogni certificato della
chiusura è controllato da capo, e ogni successore è rigenerato dal generatore di mosse di `verify/`.

### 4.6 Uscita attesa

L'uscita registrata dei due controlli finali (`verifica_finale.log` negli stati delle campagne; la riga `codice` è il
codice di uscita, aggiunto dalla guida della campagna; la prima riga del log, la riga di comando, è omessa):

```
VALIDO
PREMESSA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo W
INFO verificatore 289fd71aeacfee28015e74904407eea81b74cb226ce534b547346680ea306326
INFO generatore-produttore 119a72b0e579d8ae93ebce040879e5e946dff85ff3ee7f0b92f14c945f55232a
INFO generatore-produttore 1fe58014c3a000232a8d36b4139da66900af177828ccb7f8994c0aa1a31f0cce
INFO generatore-produttore 66a69172a7922f2dcac5d5f549e754945784a46ca5028c47f0bda2844c24cefa
INFO generatore-produttore 83aa763bbf7e80036f839816518e7299dc9a01e190b3e7579f1c985160cecdb5
INFO generatore-produttore 90c450712fc751b70e28ca4414d3e97b3ff416a1b6a19950f9ad46625acad944
INFO generatore-produttore b3d33459fade1297b5b60ddb0d59bcfb33c5be8b1e3d5ae6df547339c0466f04
INFO generatore-produttore bbe861fb5240e683f719b57aa104e22d8797a00cc1e8c810f356fd6758b6eb5b
codice 0
```

```
VALIDO
PREMESSA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo B
INFO verificatore 289fd71aeacfee28015e74904407eea81b74cb226ce534b547346680ea306326
INFO generatore-produttore 27c698bc6faa05e19935e3acda2ec1b269e758d04cce15d804f65ee5e1c0e8f4
INFO generatore-produttore 2a40874bef9764e68e96a9c80015f52c809f1f1d0a92c892d02cd764861788d3
INFO generatore-produttore 40584232ae5272dfc751b051c2d2eeb0aa42f28bf493cae07d513029080f01cf
INFO generatore-produttore 8dd13d3c43eec9dee3f79a9751b415f75efcb66102c76508c3a504dce8e7f1f3
INFO generatore-produttore 91dba20bcda4c1966c306257b45aaf11157eebdcbb43d6113255506c48e81705
INFO generatore-produttore cc65f86ab0804c7325c08257dc4e30d11a0134c5d1da850a55c87a14a1231259
INFO generatore-produttore d51f39cef86e5db74cd0de1c318898a3bb10dfb8f6f41ee51ad0744207d0aeb6
codice 0
```

La propria esecuzione deve stampare le stesse righe, tranne `INFO verificatore`, che è lo SHA-256 del proprio
eseguibile.

| uscita | significato |
|---|---|
| `VALIDO` (prima riga) e codice di uscita 0 | successo: la chiusura è congiuntamente valida per la richiesta (`docs/CERTIFICATI.md` 4.3, J1–J5) |
| `PREMESSA COERENZA kingsrow2 <manifesto> obiettivo <X>` | il risultato poggia sulla coerenza del database con questa identità per l'obiettivo X, perché almeno un record della chiusura è una foglia del database (`foglia`). Una riga, senza ripetizioni, quante che siano le foglie (sezione 6) |
| `INFO verificatore <esadecimale>` | SHA-256 dell'eseguibile in esecuzione (letto da `/proc/self/exe`). Identifica il binario; non è confrontato con niente |
| `INFO generatore-produttore <esadecimale>` | gli identificatori dei produttori trovati nelle intestazioni dei certificati (una riga per valore distinto). Solo informativi: il verificatore usa il proprio generatore di mosse e non si fida del produttore |
| `AVVISO …` | un avviso (riferimento o uscita non usati). Nei controlli finali non ne è stato stampato nessuno |
| `NON_VALIDO <codice> <certificato> <nodo> [<dettaglio>]`, codice di uscita 1 | la chiusura non è valida; la prima violazione nell'ordine di `docs/CERTIFICATI.md` 7.1. Codici in 7.2 |
| messaggio `errore: …` sullo standard error, codice di uscita 2 | uso sbagliato, oppure file o database illeggibile (per esempio una cartella `--db` sbagliata) |
| `NON_VALIDO E_INTERNO …`, codice di uscita 3 | errore interno (memoria, errore di lettura); mai accompagnato da `VALIDO` |

Un verdetto c'è solo con codice di uscita 0 e prima riga `VALIDO`, o con codice 1 e prima riga `NON_VALIDO` (diversa
da `E_INTERNO`). Tutto il resto (processo ucciso, codice 2 o 3, uscita vuota) è un'esecuzione interrotta, non un
verdetto.

---

## 5. Impronte da confrontare

### 5.1 Tabella

| oggetto | valore | da dove viene |
|---|---|---|
| G_Bianco: impronta del contenuto del principale | `ae19e3200c2dd0ede30ce88f89992bcd6854307f721d271074f3e9ed29629139` | riga `COMPOSIZIONE … VALIDO` del registro e riga di comando in `verifica_finale.log` (stato del Bianco); uguale allo `sha256sum` del file (controllato sulla copia del cluster) |
| G_Nero: impronta del contenuto del principale | `b5f14a941acc266ece2fdcd582c773cce293e630c2b33e43ade2e5f4056e0234` | come sopra, stato del Nero |
| chiusura di G_Bianco | 2 098 file (1 `.txt`, 2 097 `.bin`), 134 805 448 012 byte | riga del registro; numero di file e somma dei byte controllati sulla copia del cluster |
| chiusura di G_Nero | 3 913 file (1 `.txt`, 3 912 `.bin`), 269 136 660 700 byte | come sopra |
| scheletro di G_Bianco (provenienza) | `799ed7e32c0d01d38f106484b51de1245b2e0f9477ef93c62d0235bc992505a0` | riga del registro; `sha256sum` di `scheletri/<stesso>.txt` nello stato del Bianco |
| scheletro di G_Nero (provenienza) | `b74dd7e7a1b6f7c041e532112c95f574cdd932335a02373203126c51e0d2f068` | riga del registro; `sha256sum` di `scheletri/<stesso>.txt` nello stato del Nero |
| identità del database (manifesto) | `98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985` | riga `database` dei certificati; righe `PREMESSA`; `egdb_tool verifica` sulla copia del cluster (`misure/2026-11-13_db_2_10_verifica/`) |
| impronta delle regole (`docs/REGOLE.md`, CR LF → LF) | `8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f` | riga `regole` dei certificati; ricalcolata dal repository per questa guida |
| compilazione del verificatore usata per entrambi i controlli | `289fd71aeacfee28015e74904407eea81b74cb226ce534b547346680ea306326` | `INFO verificatore` in entrambi i log; `sha256sum` dell'eseguibile nel lavoro del controllo del Nero |
| bundle del repository | vedi `LEGGIMI.md` nella radice della cartella dei dati | `sha256sum` del bundle prima del caricamento |
| sorgenti del verificatore (identificatori git) | `verify/` `b48d83d2…`, `egdb_raw/` `def6d7e2…`, `docs/REGOLE.md` `ba06e20c…` (valori completi in 4.1) | `git rev-parse`; identici in ogni commit da `0d8bb7b` in poi |
| scansione 2–8: eseguibile | `a59287d470ce85ab95dbfa1b2f55d457eb8faafda7a3e6e479662861c69d06ec` | riga `eseguibile` dei 304 rapporti e del riepilogo |
| scansione 2–8: i 304 rapporti | `4b4e2e44fd17cd9ad3651f2cfc0c2490be61e113e221b43fc3fbdd64d3f80627` (SHA-256 della loro concatenazione in ordine di nome) | `misure/2026-11-14_scansione_2_8_completa/impronta_dei_304_rapporti.txt`; ricalcolata per questa guida sulla copia locale del progetto |

Gli identificatori dei produttori (`INFO generatore-produttore`) sono elencati in 4.6.

### 5.2 Quali sorgenti, e se l'impronta del verificatore si può riprodurre

Il verificatore si compila solo da `verify/`, `egdb_raw/` e `docs/REGOLE.md` (`verify/CMakeLists.txt`). L'ultimo
commit che ne ha modificato uno è `0d8bb7b` (14 novembre 2026); gli identificatori git di 4.1 identificano quei
sorgenti in ogni commit successivo, compreso quello del bundle (se il proprio clone li stampa, si hanno i sorgenti
usati). L'eseguibile del Bianco è stato compilato nella cartella di compilazione della campagna e quello del Nero da
capo nel lavoro che ha eseguito il controllo del Nero (`componi_nero.sh`, comandi di 4.2), entrambi con g++ 13.3.0
(Ubuntu 13.3.0-6ubuntu2~24.04.1), CMake 3.28.3, Ninja, Release, senza `DAMA_ARCH`; le due compilazioni hanno lo stesso
SHA-256, `289fd71a…`.

L'impronta è stata riprodotta bit per bit da questi sorgenti, sui nodi del cluster del progetto (Ubuntu 24.04), con i
comandi di 4.2 (CMake, `-DCMAKE_BUILD_TYPE=Release`, senza `DAMA_ARCH`, quindi con il bersaglio predefinito del
compilatore; le sole opzioni aggiunte da `verify/CMakeLists.txt` sono C++20 e gli avvisi) e g++ 13.3.0:

- dall'audit 2, che ha ricompilato l'eseguibile da `verify/`, `egdb_raw/` e `docs/` «with the same commands as
  `componi_nero.sh` (g++ 13.3.0, Ninja, Release)» e ha ottenuto `289fd71aeacfee28…`, identico
  (`docs/audit/AUDIT_2_verificatore.md` 3);
- dallo script del kit `tools/verification/build.sh`, che esegue gli stessi due comandi CMake (con Ninja quando è
  installato), nei lavori del cluster 37795 e 37801 (g++ 13.3.0-6ubuntu2~24.04.1, CMake 3.28.3, Ninja;
  `VERIFICATION_GUIDE.md` 3.4 e 3.9).

La stessa impronta ci si può aspettare solo con lo stesso compilatore, la stessa libreria standard, lo stesso linker
e le stesse opzioni; altre catene di compilazione non sono state provate a questo scopo. Un compilatore diverso dà un
eseguibile diverso: la compilazione fatta per questa guida con g++ 15.2 ha SHA-256 `47ac2442…`. Quello che chi legge
può riprodurre con qualunque catena di compilazione è il **comportamento**: lo stesso verdetto e le
stesse righe `PREMESSA` e `INFO generatore-produttore`. Come controllo di questo comportamento su dati veri, la
compilazione con g++ 15.2 ha riprodotto esattamente il riepilogo della scansione 2–8 (sezione 6.2).

---

## 6. La premessa sul database e la scansione 2–8

### 6.1 Che cosa dice la premessa

Un certificato per l'obiettivo X (`NON_PERDE`) può chiudere una linea di gioco su una **foglia del database**: un
record `foglia q` in cui chi ha il tratto ha mosse, nessuno dei due ha una presa (anche passando il tratto all'altro),
entrambi hanno pezzi, il materiale è memorizzato (al più 5 pezzi per parte) e il valore memorizzato è noto
(`docs/CERTIFICATI.md` 3.3). Su una tale foglia il verificatore accetta l'etichetta «X non perde» (tratto a X:
vittoria o patta; tratto all'altro: patta o sconfitta) e registra la premessa.

`PREMESSA COERENZA kingsrow2 98caf23f… obiettivo X` significa: l'insieme delle foglie del database etichettate «X non
perde» è chiuso nel senso di `docs/DESIGN.md` 2.2 e 2.5 — da ciascuna, se il tratto è a X, X ha una mossa verso
un'altra di queste foglie o verso una posizione esclusa da cui X può raggiungere queste foglie; se il tratto è
all'altro, ogni mossa porta a queste foglie o a posizioni escluse trattate allo stesso modo. Se vale, X può restare per
sempre nell'unione del certificato e di queste foglie, quindi X non perde mai. **Non** richiede che le etichette di
Kingsrow siano valori veri, solo che siano coerenti (DESIGN 2.5).

### 6.2 Che cosa è stato verificato: da 2 a 8 pezzi

La scansione di coerenza (`dama_verify scansione`, specifica `docs/SCANSIONE.md`, motore veloce
`docs/SCANSIONE_VELOCE.md`) controlla ogni foglia valida di un insieme di fette. Il suo motore di riferimento usa il predicato
di foglia del controllore dei certificati; l'esecuzione qui sotto ha usato il motore veloce, che legge il database con
un percorso proprio (`FastReader`, di una versione precedente di `egdb_raw`) e controlla prese e mosse semplici sulle
maschere di bit. Le sue letture sono state confrontate in modo esaustivo con quelle del controllore (lo stesso valore
su tutte le 322 393 146 161 posizioni memorizzate da 2 a 8 pezzi), i suoi controlli di prese e mosse solo dai test
del progetto (ogni posizione da 1 a 5 pezzi e 50 milioni a caso); si veda `docs/verification/VERIFICATION_GUIDE.md`
3.8 e l'audit 3, B2. È stata eseguita sul database completo (identità
`98caf23f…`) per ogni fetta da 2 a 8 pezzi: 304 fette, 644 786 292 322 posizioni, 0 violazioni, 0 discordanze, per
entrambi gli obiettivi (`docs/RISULTATI_SCANSIONE.md`, ultima sezione). Poiché le prese tolgono soltanto pezzi, i
successori di una posizione con al più 8 pezzi hanno al più 8 pezzi, quindi questa parte è chiusa da sola.

Il riepilogo che scarica la premessa fino a 8 pezzi è `misure/2026-11-14_scansione_2_8_completa/riepilogo.txt`; le sue
ultime righe sono

```
esito COMPLETA_FINO_A 8
SCARICATA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo W pezzi_max 8
SCARICATA COERENZA kingsrow2 98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985 obiettivo B pezzi_max 8
```

**Ricalcolare il riepilogo dai 304 rapporti conservati.** I rapporti (`fetta_<pezzi>_<wm wk bm bk>.txt`, 1,4 MB in
tutto) sono in `cluster_work_2026-11-23.tar` (provenienza del titolare nella radice della cartella dei dati, non fa
parte di `verification/`), nella cartella della scansione del database completo (sul cluster era
`scan/campagna/db10`; il percorso interno al tar non è stato ispezionato per questa guida: `tar -tf
cluster_work_2026-11-23.tar | grep 'fetta_2_0101'` lo trova). Estrarli in una cartella `<rapporti>` che contenga solo
questi 304 file, poi:

```sh
(cd <rapporti> && LC_ALL=C ls | LC_ALL=C sort | xargs cat | sha256sum)       # 4b4e2e44…0627
<build>/dama_verify scansione riepilogo --uscita <rapporti> --pezzi 8 > riepilogo.txt; echo "exit code $?"
diff riepilogo.txt <repo>/misure/2026-11-14_scansione_2_8_completa/riepilogo.txt
```

Fatto per questa guida sulla copia locale del progetto dei 304 rapporti con la compilazione g++ 15.2: impronta
`4b4e2e44…0627`, codice di uscita 0, uscita identica al riepilogo conservato. Il riepilogo controlla che ogni fetta
2–8 sia presente, completa, integra e fatta con lo stesso strumento, le stesse regole, lo stesso database e lo stesso
eseguibile, e somma i conteggi; **non** ricalcola i rapporti.

**Rifare la scansione.** Ricalcola i rapporti dal database. L'esecuzione del progetto ha usato il motore veloce (il
predefinito), la modalità completa (senza `--simmetria`), senza la diagnostica R4 (il predefinito), 28 thread, sul
cluster; la riga di comando esatta non è nel repository. Un comando dello stesso tipo (`docs/SCANSIONE_VELOCE.md` 12):

```sh
<build>/dama_verify scansione esegui --db kingsrow2 <db> --uscita <nuovi> \
    --pezzi 2-8 --thread <t> --unita --memoria-tabelle <MiB>
<build>/dama_verify scansione riepilogo --uscita <nuovi> --pezzi 8
```

La memoria cresce con la fetta: la fetta da 8 pezzi più grande (`2222`) ha avuto un picco di 52 GiB con il motore
veloce sul cluster (`docs/SCANSIONE_VELOCE.md` 11); `--unita` con `--memoria-tabelle` divide una fetta in finestre che
stanno in un dato budget di tabelle (`docs/SCANSIONE_VELOCE.md` 5 e 12). I rapporti conservati vengono
dall'eseguibile `a59287d4…` (sorgenti del commit `0cc0683`, g++ 13.3, `-DDAMA_ARCH=x86-64-v2`); i nuovi rapporti
porteranno il proprio eseguibile nella riga `eseguibile`, quindi vanno confrontati con quelli conservati su ogni riga
tranne `eseguibile`, `database_ridotto`, `thread`, `secondi`, `espansioni_*` e `impronta`. Per questa guida sono state
rifatte solo le fette da 2 a 4 pezzi (sulla copia locale del progetto dei file 2–8, 4 thread): 41 rapporti, identici a
quelli conservati su tutte quelle righe, `esito COMPLETA_FINO_A 4`.

### 6.3 Che cosa resta dichiarato: 9 e 10 pezzi

A 9 e 10 pezzi la scansione non è stata eseguita: lì le zone di posizioni con prese pendenti formano grafi di
espansione di milioni di nodi e la velocità misurata (circa 11 000 posizioni al secondo per thread) fa di una
scansione completa una questione di mesi di cluster (`docs/SCANSIONE_VELOCE.md` 11.1, 12; `docs/DESIGN.md` 8 quater).
Il responsabile del progetto ha deciso di non verificare le etichette a 9–10 pezzi; la premessa resta dichiarata, e
il risultato si enuncia come «patta, con la coerenza del database verificata fino a 8 pezzi e assunta a 9 e 10».

Quanto le prove vi si appoggiano, e gli indizi raccolti (`docs/FOGLIE_9_10.md`; niente di questo è una prova):

- La chiusura del Bianco usa 148 173 700 foglie distinte del database con 9 o 10 pezzi (81 967 905 con 9, 66 205 795
  con 10; 275 422 763 record). La chiusura del Nero usa 262 176 358 foglie distinte a 9/10 pezzi (numero dal
  conteggio del progetto sulla chiusura del Nero; `docs/FOGLIE_9_10.md` documenta in dettaglio il conteggio del
  Bianco).
- Su un campione uniforme di 400 foglie del Bianco (200 con 9 pezzi, 200 con 10), il risolutore del progetto con
  **solo il database 2–8** ne ha ridimostrate 396 («il Bianco non perde»), e ognuno dei 396 certificati è `VALIDO`
  con il database 2–8 e non contiene foglie del database sopra gli 8 pezzi. Le altre 4 (posizioni a 10 pezzi con dame
  da entrambe le parti, etichettate patta) non si sono chiuse entro 600 s. Nessun risultato ha contraddetto
  un'etichetta (0 `PERDE`).
- Un progetto per verificare esattamente le foglie a 9/10 pezzi usate è in `docs/PROGETTO_VERIFICA_DB_9_10.md`: non
  realizzato, non rivisto, accantonato.

---

## 7. Che cosa significa il risultato e che cosa no

### 7.1 Enunciato

Sia il gioco la dama italiana con le regole di `docs/REGOLE.md` (SHA-256 `8bfb2ad7…`), senza limite di mosse, con le
partite infinite patte. Si assuma:

- (P1) le etichette «il Bianco non perde» e «il Nero non perde» del database di Kingsrow con identità `98caf23f…`
  sono coerenti a 9 e 10 pezzi (a 2–8 pezzi è verificato, sezione 6.2);
- (P2) la base fidata elencata in 7.2 è corretta.

Allora dalla posizione iniziale il Bianco (che ha il tratto) ha una strategia che non perde mai, e il Nero ha una
strategia che non perde mai; la posizione iniziale è patta.

Ogni posizione che compare come record in un certificato `NON_PERDE` per l'obiettivo X è, sotto le stesse premesse,
una da cui X non perde (`docs/CERTIFICATI.md` 2.4): i certificati dimostrano più della radice, ma non sono una tabella
di valori.

### 7.2 Base fidata

Da `docs/DESIGN.md` 2.4, per quanto riguarda questo risultato:

1. `docs/REGOLE.md` — la definizione del gioco, e la sua fedeltà al regolamento FID;
2. il generatore di mosse di `verify/`, usato per ogni controllo semantico (i successori di ogni record, il predicato
   di foglia, la scansione di coerenza);
3. il lettore grezzo del database `egdb_raw/`: dalla posizione al valore memorizzato, copertura del materiale, tratto
   memorizzato; non contiene generazione di mosse; la sua tabella dei CRC-32 e la sua lettura del formato dei file di
   Kingsrow;
4. il controllore dei certificati in `verify/` (formati, chiusura, condizioni locali, SHA-256);
5. il codice della scansione di coerenza in `verify/` e il suo eseguibile `a59287d4…` (compilato dal commit
   `0cc0683`, un commit diverso da quello del verificatore: `egdb_raw/` è cambiato nel frattempo,
   `docs/REVISIONE_APERTURA_DATABASE.md` esamina la modifica);
6. i compilatori, le librerie standard, i sistemi operativi e l'hardware che hanno compilato ed eseguito questi
   programmi. Il controllo finale del Nero è stato eseguito una volta; quello del Bianco due volte
   (`docs/CAMPAGNA.md` 32.3), entrambe con lo stesso eseguibile.

Fuori dalla base fidata: i programmi di ricerca, la guida della campagna, il libro delle aperture, gli scheletri,
`core/`, e i produttori dei certificati. Un errore lì può far fallire la ricerca; non può far passare un certificato.

Che cosa sostiene la base fidata (`README.md`, `docs/CONFRONTO_PERFT_GILBERT.md`,
`docs/CONFRONTO_SORGENTI_GILBERT.md`): tre generatori di mosse scritti indipendentemente da `docs/REGOLE.md` (`core/`,
`verify/`, `ref/`) e confrontati su posizioni casuali; conteggi perft confrontati con il programma di Ed Gilbert, che
ha anche chiuso l'unico punto delle priorità di presa su cui le letture differiscono (`docs/RISULTATI_SCANSIONE.md`,
«R4»); un secondo controllore dei certificati scritto indipendentemente in Python (`ref/certificati.py`), confrontato
con `verify/` da `scripts/confronta_cert.py` sulla raccolta di prova, su grafi casuali e su posizioni vere
(`docs/CERTIFICATI.md` 8 e 9.4). Il controllore Python non è stato eseguito sulle chiusure finali.

### 7.3 Che cosa non si afferma

- **Non è una soluzione forte.** Niente si afferma sulle posizioni che non compaiono nei certificati.
- **Non che il database di Kingsrow sia corretto.** Si usa solo la coerenza delle etichette «non perde»; a 9 e 10
  pezzi anche questa è assunta, non verificata.
- **Non un'affermazione sotto premesse diverse da quelle stampate.** Se P1 fallisse per qualche foglia a 9/10 pezzi
  usata da un certificato, quel certificato non dimostrerebbe niente finché quella foglia non fosse sostenuta in altro
  modo.
- **Le regole federali di patta non fanno parte del modello.** `docs/DESIGN.md` 1 definisce il gioco «senza limiti di
  mosse, con le partite infinite considerate patte» e dice che questa «è una definizione, non un'affermazione che le
  regole federali su ripetizione e conteggio delle mosse siano irrilevanti». Poi argomenta che una patta dimostrata in
  questo modello vale anche con le regole federali complete, perché due strategie che non perdono restano tali se si
  aggiungono soltanto condizioni che interrompono la partita con la patta. `docs/REGOLE.md` 6.2 elenca queste
  condizioni (accordo, terza ripetizione di una posizione, conteggio di 40 mosse di dama per giocatore); ciascuna
  chiude la partita con la patta. Questo argomento sta nel documento di progetto; nessun programma lo controlla.
- **Non un'affermazione su altri regolamenti** (quello di Kingsrow, versioni FID precedenti, altre varianti di dama).
  Un verificatore compilato da un file delle regole diverso rifiuta i certificati (`E_REGOLE`).

---

## 8. Glossario (italiano → inglese)

Queste parole compaiono nei nomi dei file, nei formati, nei comandi e nell'uscita. Fanno parte dei formati e nei file
non sono tradotte.

| italiano | inglese | dove |
|---|---|---|
| `bianco`, `nero` | White, Black | nomi di cartelle |
| `W`, `B` | White, Black | tratto ed elenchi dei pezzi nel FEN, lettera dell'obiettivo (`B` è il Nero) |
| `pedina`, `dama` | man, king (`dama` è anche il gioco) | regole |
| `finale` | final (`verifica_finale.log`; negli stati delle campagne, la cartella con la chiusura, ora `verification/white/` e `verification/black/`) | cartelle, log |
| `cert` | check a certificate | sottocomando di `dama_verify` |
| `--richiesta <tipo> <obiettivo> <radice>` | request: type, goal, root | opzione di `cert` |
| `--pacchetto <cartella>` | package (folder) | opzione di `cert` |
| `--db kingsrow2 <cartella>` | database of type Kingsrow WLD v2 | opzione di `cert`, `scansione` |
| `--memoria <MiB>` | memory (block cache) | opzione di `cert` |
| `impronta`, `impronta-regole` | digest (content digest of a file), rules digest | sottocomandi di `dama_verify` |
| `converti` | convert (text ↔ binary) | sottocomando di `dama_verify` |
| `NON_PERDE`, `PERDE`, `IGNOTO` | does not lose, loses, unknown | tipo di certificato, uscita |
| `obiettivo` | goal (il giocatore X di cui si dimostra l'affermazione) | intestazione, `PREMESSA` |
| `VALIDO`, `NON_VALIDO` | valid, not valid | uscita |
| `PREMESSA COERENZA` | coherence premise | uscita |
| `SCARICATA COERENZA … pezzi_max N` | coherence (premise) discharged up to N pieces | riepilogo della scansione |
| `INFO verificatore` | information: checker (its build) | uscita |
| `INFO generatore-produttore` | information: producer's generator | uscita |
| `AVVISO` | warning | uscita |
| `errore` | error (errore d'uso, sullo standard error) | uscita |
| `codice` | (exit) code | `verifica_finale.log` |
| `E_CHECKSUM`, `E_RIF_MANCANTE`, `E_REGOLE`, `E_DATABASE`, `E_OBIETTIVO_ERRATO`, `E_FOGLIA_FALSA`, `E_RISPOSTA_MANCANTE`, `E_INTERNO`, … | checksum, missing reference, rules, database, wrong goal, false leaf, missing reply, internal, … | codici d'errore, `docs/CERTIFICATI.md` 7.2 |
| `CERTIFICATO 1` … `fine` | certificate (format version 1) … end | certificato testuale |
| `istanza dama` | instance: draughts | certificato testuale |
| `tipo`, `radice`, `regole`, `database nessuno`, `nome` | type, root, rules, database none, name | intestazione |
| `rif` | reference (a un altro certificato, per impronta `sha256:`) | certificato |
| `uscita` | exit: un nodo coperto da un certificato a cui si rimanda | certificato |
| `scelta` | choice: tratto a X, il record indica la mossa (testimone) | record |
| `tutte` | all: tratto all'altro, ogni mossa deve essere coperta | record |
| `foglia` | leaf: decide il database (o l'assenza di mosse) | record |
| `rango` | rank (solo nei certificati `PERDE`) | record |
| `DAMACERT`, `FINECERT` | magic all'inizio e nella coda di un certificato binario | formato binario |
| `chiusura` | closure: il principale e tutto ciò a cui rimanda | documenti, uscita |
| `COMPOSIZIONE` | composition: la riga del registro del controllo finale | `registro.log` |
| `scheletro`, `scheletri/` | skeleton(s): la parte alta della prova | stato della campagna |
| `registro.log`, `verifica_finale.log` | ledger, final check log | stato della campagna |
| `stato` | state (di una campagna) | cartelle |
| `scansione esegui`, `scansione riepilogo` | scan: run, summary | sottocomandi di `dama_verify` |
| `--uscita <cartella>` | output folder (della scansione; non c'entra con `uscita` nei certificati) | opzione di `scansione` |
| `--pezzi`, `--thread`, `--unita`, `--memoria-tabelle` | pieces, threads, units, table memory | opzioni di `scansione` |
| `fetta` | slice (un materiale: pedine bianche, dame bianche, pedine nere, dame nere) | rapporti della scansione |
| `esito COMPLETA_FINO_A N` | outcome: complete up to N pieces | riepilogo della scansione |
| `violazioni`, `discordanze`, `foglie`, `posizioni`, `etichette_non_perde` | violations, discrepancies, leaves, positions, "does not lose" labels | rapporti della scansione |
| `eseguibile`, `database_ridotto` | executable, restricted database | rapporti della scansione |
| `verifica`, `manifesto`, `--pigra` | check, manifest, lazy (apertura al primo uso) | `egdb_tool` |
| `CRC: 192/192 uguali`, `atteso`, `VERIFICA OK` / `VERIFICA FALLITA` | CRC equal, expected, check passed / failed | `egdb_tool verifica` |

---

## 9. Dove leggere di più

Tutti i percorsi sono nel repository. Gli originali italiani fanno fede; le traduzioni inglesi sono sotto `docs/en/`
(aggiunte il 23 novembre 2026, dopo la data del bundle: se il proprio clone non ha `docs/en/`, le traduzioni non ci
sono). Alcuni documenti sono scritti direttamente in inglese.

| documento | contenuto | in inglese |
|---|---|---|
| `docs/DESIGN.md` | scopo, definizione del gioco (2.1), che cosa si dimostra (2.2), base fidata (2.4), requisiti sul database (2.5), decisioni su 9–10 pezzi (8 quater) | `docs/en/DESIGN.md` |
| `docs/REGOLE.md` | le regole (normative; l'impronta nei certificati è di questo file) | `docs/en/REGOLE.md` (non normativa) |
| `docs/CERTIFICATI.md` | semantica dei certificati, composizione, formati, codici d'errore, riga di comando (7.3), raccolta di prova | `docs/en/CERTIFICATI.md` |
| `docs/INTERFACCIA_CLI.md` | FEN e riga di comando dei generatori di mosse | `docs/en/INTERFACCIA_CLI.md` |
| `verify/README.md`, `egdb_raw/README.md` | il verificatore e il lettore del database: file, compilazione, prove, manifesto | scritti in inglese |
| `docs/SCANSIONE.md`, `docs/SCANSIONE_VELOCE.md`, `docs/RISULTATI_SCANSIONE.md` | la scansione di coerenza, il suo motore veloce, i suoi risultati | `docs/en/` |
| `docs/FORMATO_EGDB.md`, `docs/APERTURA_DATABASE.md`, `docs/REVISIONE_APERTURA_DATABASE.md`, `docs/EGDB_VELOCE.md` | il formato dei file di Kingsrow, l'apertura del database al primo uso e la sua revisione, il lettore veloce | `docs/en/` |
| `docs/CONFRONTO_PERFT_GILBERT.md`, `docs/CONFRONTO_SORGENTI_GILBERT.md` | confronti con il perft e i sorgenti di Ed Gilbert | `docs/en/` |
| `docs/FOGLIE_9_10.md` | le foglie a 9/10 pezzi usate dalle prove, il campione, il risolutore sul campione | scritto in inglese |
| `docs/PROGETTO_VERIFICA_DB_9_10.md` | un progetto (non realizzato) per verificare le foglie a 9/10 pezzi | scritto in inglese |
| `docs/CAMPAGNA.md` | la campagna che ha prodotto i certificati (le sezioni finali in inglese) | in parte |
| `misure/2026-11-13_db_2_10_verifica/`, `misure/2026-11-14_scansione_2_8_completa/` | uscita del controllo del database; riepilogo della scansione e impronta dei rapporti | `LEGGIMI.md` in italiano; file di dati |
| `README.md`, `scripts/test_all.sh`, `scripts/confronta.py` | panoramica del repository; tutte le prove; confronto dei tre generatori di mosse | `docs/en/README.md` |
