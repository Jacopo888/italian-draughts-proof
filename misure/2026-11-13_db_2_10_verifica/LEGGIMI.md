# Database Kingsrow italiano completo (2–10 pezzi) sul cluster — verifica di integrità (13 novembre 2026)

- Origine: cartelle pubbliche Mega di Ed Gilbert "Kingsrow Italian 9 pieces WLD db v2" (7 file, 10,08 GiB) e "Kingsrow Italian 10 pieces WLD db part1/part2 v2" (25 + 19 file, 45,50 + 33,72 GiB), scaricate sul nodo cpu01 con `mega_dl.py` in 33 minuti, senza limiti di quota.
- Estrazione: `innoextract 1.9` compilato dal sorgente ufficiale (SHA-256 dell'archivio `6344a69f…f88126`, identico dal sito del progetto e da GitHub); codice di uscita 0 per le tre parti. Gli installatori non sono mai stati eseguiti; archivi cancellati dopo la verifica.
- Posizione: `/scratch_local/<user>/dama/db_2_10` sul nodo cpu01 (`/scratch_cpu01/<user>/dama/db_2_10` dagli altri nodi), insieme a una copia dei file 2–8 pezzi già verificati. 192 file, 118 GB.
- Verifica (`egdb_tool verifica`, lavoro PBS 36468, uscita integrale in `verifica.txt`): **CRC 192/192 uguali** alla tabella compilata nella DLL; decodifica completa di 3.346 sotto-database compressi (più 56 a valore unico); **6.701.431.043.441 posizioni**, 126.138.249.158 byte di codice. Durata 18 min 44 s, memoria residente massima 123 GB (file mappati).
- Manifesto `egdb_raw` del database completo: `98caf23fc3224f3e815593ab780fd7c07622353634b728fc1555f9a42a09c985` (quello dei soli 2–8 pezzi è `7a46c08f…d946d`).
- Lettore fidato su questo database, un thread, nodo condiviso con due scansioni: 328.000 letture casuali al secondo a caldo (970.000 sui soli 2–8 pezzi su nodo libero). Il lettore veloce va rimisurato a questa scala.
