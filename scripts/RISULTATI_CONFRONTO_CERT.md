# Risultati del confronto dei controllori dei certificati (2026-11-12)

Strumento: `scripts/confronta_cert.py`. Ogni caso passa per i due controllori scritti indipendentemente da `docs/CERTIFICATI.md`: `verify/` (`dama_verify cert`, C++, base fidata) e `ref/` (`dama_ref.py cert`, Python). Si confrontano codice d'uscita, prima riga (verdetto; per `NON_VALIDO` codice, certificato e nodo), righe `PREMESSA` e righe `AVVISO`. Inoltre: risultato atteso dove il caso ne ha uno; oracolo a punto fisso (6.5) su ogni caso accettato; conversione in binario dei casi dama. Macchina: portatile i5-8350U, WSL2, 8 lavoratori, `verify` compilato in Release.

**Esito: nessun disaccordo semantico e nessun disaccordo di presentazione** dopo l'applicazione delle decisioni di CERTIFICATI.md 9.4 ai due controllori. Nessun certificato accettato per un nodo che l'oracolo dice non certificabile; nessun certificato corretto per costruzione rifiutato; nessun disaccordo con le condizioni locali calcolate in modo indipendente (8.4 punto 2); nessuna differenza tra testo e binario.

## Campagne

| Campagna | Comando | Casi | Di cui dama | Tempo |
|---|---|---:|---:|---:|
| 1 | `confronta_cert.py --seme campagna-1 --grafi 600 --dama 80 --jobs 8` | 162.288 | 77.400 | 1.010 s |
| 2 | `confronta_cert.py --seme campagna-2 --grafi 300 --dama 30 --jobs 8` | 73.420 (631 certificati di 6.6) | 30.468 | 426 s |
| test_all | `confronta_cert.py --seme 1 --grafi 40 --dama 4` (predefinito di `test_all.sh`) | 9.209 | | 68 s |

La campagna 1 è stata eseguita prima dell'aggiunta dei casi `oracolo-6.6` (certificato di 6.6 costruito da `oracolo.certificato`); la campagna 2 li contiene. Le campagne si riproducono con lo stesso seme (ogni unità di lavoro ha un generatore derivato da seme, sorgente e indice, quindi il risultato non dipende da `--jobs`).

Sorgenti della campagna 1: corpus di 8.2–8.3 (123 casi, `corpus/certificati/MANIFEST.tsv`), casi extra di `verify/tests/cert/CASI_EXTRA.txt` (38), 600 grafi astratti casuali (84.757 casi), 80 unità di posizioni reali (77.370 casi: l'universo chiuso delle posizioni con al più un pezzo per parte, circa 7.400 posizioni, o il grafo completo raggiungibile da una piccola posizione casuale, con una tabella finta casuale).

## Copertura della campagna 1 (contata sulle uscite concordi)

Esiti della prima riga (testo, i due controllori):

| esito | casi | esito | casi |
|---|---:|---|---:|
| `VALIDO` | 23.323 | `E_RIF_MANCANTE` | 4.069 |
| `E_TIPO_NODO` | 20.774 | `E_RADICE_ASSENTE` | 4.873 |
| `E_FOGLIA_SENZA_DATABASE` | 34.486 | `E_RANGO_NON_DECRESCENTE` | 3.577 |
| `E_TESTIMONE_ILLEGALE` | 10.719 | `E_FOGLIA_FUORI_DOMINIO` | 3.367 |
| `E_FORMATO` | 8.305 | `E_OBIETTIVO_ERRATO` | 3.089 |
| `E_RISPOSTA_MANCANTE` | 7.577 | `E_RECORD_MALFORMATO` | 2.679 |
| `E_TESTIMONE_FUORI` | 7.323 | `E_RIF_INCOMPATIBILE` | 2.650 |
| `E_DUPLICATO` | 6.113 | `E_RADICE_ERRATA` | 2.625 |
| `E_NODO_NON_VALIDO` | 2.334 | `E_TIPO_ERRATO` | 2.207 |
| `E_VERSIONE` | 2.029 | errore d'uso (codice 2) | 2.035 |
| `E_USCITA_NON_COPERTA` | 1.673 | `E_CICLO_PERDE` | 1.233 |
| `E_X_SENZA_MOSSE` | 1.212 | `E_AVVERSARIO_SENZA_MOSSE` | 967 |
| `E_FOGLIA_FALSA` | 907 | `E_DATABASE` | 840 |
| `E_REGOLE` | 609 | `E_GRAFO_MALFORMATO` | 369 |
| `E_SCONFITTA_NON_CERTIFICATA` | 324 | | |

Codici mai prodotti nel testo: `E_CHECKSUM` e `E_ORDINE` (esistono solo nel binario, provati sotto), `E_RIF_NON_VERIFICATO` (modalità incrementale non realizzata in nessuno dei due controllori), `E_INTERNO` (mai, come deve essere).

| | casi |
|---|---:|
| richiesta NON_PERDE / PERDE | 120.144 / 42.144 |
| validi NON_PERDE / PERDE | 15.852 / 7.471 |
| pacchetti con chiusura di 2 o più certificati | 25.031 (validi 12.456) |
| chiusure con un ciclo di riferimenti | 13.602 |
| di cui cicli PERDE (`E_CICLO_PERDE`) | 1.295 |
| cicli NON_PERDE accettati | 6.315 |
| casi dama (istanza reale) | 77.400 |
| righe `PREMESSA COERENZA` / `PREMESSA RANGHI` confrontate | 4.257 / 2.550 |
| righe `AVVISO riferimento-non-usato` / `uscita-non-usata` | 2.346 / 1.752 |
| casi dama convertiti in binario e riverificati (stessa validità, stesse premesse) | 66.913 (10.242 non convertibili: file malformati o riferimenti ciclici per nome) |
| mutazioni binarie (solo `verify`): byte cambiato, record scambiati / ripetuti con impronte ricalcolate, versione 2 | 78.338: `E_VERSIONE` 20.138, `E_DUPLICATO` 18.583, `E_ORDINE` 18.583, `E_CHECKSUM` 18.023, altri codici 3.011 (`E_FORMATO` per byte della magia o dei campi, codici di fase 0 quando il principale aveva già un errore di fase 0); mai `VALIDO` |
| un quarto dei binari riverificato anche con `--memoria 1` | identico |

Generi di caso (astratti / dama): certificati corretti di tutti i modi del generatore (1.741 / 465), ogni mutazione di `generatore.mutazioni` con il codice atteso (circa 25 tipi), mutazioni casuali giudicate dalle condizioni locali (5.223 / 1.395), candidati naturali per radici non certificabili (2.636 / 34), enumerazione esaustiva su grafi di 1–2 nodi (139), divisioni in 2–4 certificati per nome (1.970 / 608) e per impronta (558 / 160), riferimenti all'indietro (cicli NON_PERDE ammessi, cicli PERDE rifiutati), un record tolto dietro un'uscita, lemmi tra obiettivi (848 / 167), nomi ripetuti, file mancanti, stesso contenuto due volte, stesso riferito per nome e per impronta, file estranei con altro database o rotti nella cartella, riferito con altre regole, certificati senza `nome`, versioni e prime righe alterate, alterazioni casuali del testo del principale (5.223 / 1.395) e di un riferito (1.736 / 608), del grafo (600) e della tabella (80), errori d'uso (radice assente o non valida, principale dell'altra istanza, `--db` con `--grafo`), radice richiesta o dichiarata non canonica, tabella non passata, database `kingsrow2` o d'altra impronta o `grafo` in un certificato dama.

## Verifica dello strumento

Con un finto `dama_verify` che sostituisce un codice con un altro, ogni caso interessato è riportato come divergenza e minimizzato (cancellazione di righe); con uno che accetta i certificati rifiutati per `E_TESTIMONE_FUORI`, `E_TIPO_NODO`, `E_RISPOSTA_MANCANTE` o `E_FOGLIA_FALSA`, il controllo dell'oracolo segnala i record accettati fuori da NPc/PEc.

## Disaccordi trovati e risolti prima delle campagne

Tutti di presentazione, nessuno semantico; risolti con le decisioni N1–N23 di CERTIFICATI.md 9.4, applicate a entrambi i controllori: ordine dei controlli dell'intestazione (versione prima degli altri campi), codice per righe di record malformate (`E_RECORD_MALFORMATO` invece di `E_FORMATO` in `verify`), errore d'uso per un principale dell'altra istanza (prima `E_RIF_INCOMPATIBILE` in `verify`, `E_FORMATO` in `ref`), certificato riportato per una `nome` ripetuta (la `nome`, non chi cita, in `ref`), grammatica di `<etichetta>` (`ref` accettava qualsiasi simbolo), ricerca per nome di un file con intestazione rotta (`ref` dava `E_RIF_MANCANTE`), byte non ASCII nei commenti (`ref` li rifiutava) e momento in cui si riporta un byte non ammesso (`ref` lo riportava in fase 0 per tutto il file), forma e completezza delle righe `AVVISO` (`ref` non dava `uscita-non-usata` e citava l'indice del riferimento), radice richiesta in forma non canonica (`verify` la rifiutava), `copertura` della tabella finta oltre 99 (`verify` la rifiutava).

Limite noto, non confrontato: `ref` non legge il formato binario; un file di testo che comincia con `DAMACERT` è trattato come binario da `verify` e come testo da `ref`.
