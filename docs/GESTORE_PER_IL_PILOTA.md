# Il gestore per il pilota

Registro del 14 novembre 2026. Codice cambiato: soltanto `manager/` (gestore,
test, strumenti di misura). Nessuna modifica a `solver/`, `verify/`, `core/`,
`egdb/`, `egdb_raw/`. Misure sul cluster con `scripts/cluster/sol_job.sh`,
etichetta `gestore2`, un job per volta, database completo 2–10 pezzi.

Il punto di partenza è il gestore minimo di RISOLUTORE §11, con le correzioni
di `docs/PROFILO_CATENA.md`. Il profilo lasciava, dalla parte del gestore,
quattro voci: (3) i tentativi ripartono da zero e la divisione è per
profondità, (4) la barriera fra le onde lascia slot liberi, (5) il disco, (8)
il costo della ripartenza a scala di campagna. Qui c'è un gestore nuovo che
affronta tutte e quattro, e in più conta le foglie a 9 e 10 pezzi della
prova. Il gestore minimo resta selezionabile (`crea --politica onde`, il
valore predefinito) ed è quello contro cui si misura.

## In breve

- **Politica nuova** (`crea --politica pn`): il nodo su cui lavorare si sceglie
  con i numeri di prova e di confutazione del grafo del gestore, stimati dai
  numeri che i lavori stessi restituiscono (`figli.txt`); i nodi con un lavoro
  in volo sono esclusi dalla discesa, così i lavori si distribuiscono sulle
  linee migliori invece di ammucchiarsi. Un nodo riceve tentativi sempre più
  lunghi finché arriva a `budget_max` e solo allora si divide (oltre, solo se
  converge); i figli partono con budget proporzionati al lavoro che il
  genitore ha già speso sotto di loro, e i tentativi successivi ricevono come
  lemmi i certificati dei figli già estratti. Nulla di ciò che si tiene da un
  lavoro non risolto entra in un certificato senza il verificatore (§3).
- **Niente onde**: risultati consumati e lavori lanciati man mano; il
  determinismo resta (stessi lavori e stesso certificato della radice con P = 1,
  2, 3 e dopo uccisioni casuali) grazie a una finestra di L lavori decisi in
  ordine fisso (§4). Con lavori lunghi la finestra deve essere larga: con
  L = 6P gli slot liberi sono l'8% (34% con 2P; 1% con la sequenza libera, che
  però rinuncia al certificato riproducibile).
- **Misure** (§9, opzioni di ricerca raccomandate, database 2–10, 28 slot):
  sugli obiettivi facili i due gestori fanno lo stesso; su quelli grandi pn
  chiude l3 in 18 s invece di 28 (metà delle espansioni, quota nei lavori
  `IGNOTO` dal 45% al 18%) e x1 in 39 s invece di 54–57, pari su x2, un po' peggio
  su l1; sull'obiettivo difficile l2 (non chiuso da nessuno in 15 minuti) fa
  2,15 volte le espansioni del gestore minimo nello stesso tempo. Ogni
  certificato della radice è `VALIDO` in una cartella che contiene solo ciò che
  cita.
- **Disco**: cartelle dei lavori impacchettate (un record compresso per lavoro),
  potatura finale alla chiusura della radice, copia della parte durevole:
  **÷10 i byte per espansione e ÷100 i file** (§5, §9).
- **Ripartenza**: istantanee dello stato e compattazione del registro, con
  impronte e ripiego sull'istantanea precedente (§6): con 200 000 lavori e
  100 000 certificati la ripartenza passa da 14,4 a 7,2 s (onde) e da 26,8 a
  11,2 s (pn); resta lineare nella dimensione dello stato.
- **Foglie a 9 e 10 pezzi** della prova contate in `rapporto.txt` e `stato` (§8):
  sugli obiettivi a 12–13 pezzi del mini-pilota sono da centinaia a ~15 000.
- **Test**: tutta la suite passa sul cluster in sei modi (gestore minimo e
  nuovo, con e senza servizio, sequenza libera, istantanee e potatura), più la
  suite nuova `test_continuo.py` (§11). Job: **36617** (build, insieme di base),
  **36619** (obiettivi grandi), **36621** (finestra e ordine), **36629** (test,
  ripartenza).
- **Impostazioni per il pilota** in §10; **richieste al lavoratore** in §12.

## 1. Che cosa c'è di nuovo, in una pagina

| Che cosa | Dove | Opzione |
|---|---|---|
| Scelta del nodo e del budget guidata dai numeri di prova sul grafo del gestore, con i numeri che i lavori stessi restituiscono | `gestore/politica.py`, `gestore/continuo.py` | `crea --politica pn` |
| Niente onde: i risultati si consumano e i lavori nuovi partono man mano che gli slot si liberano; determinismo garantito da una finestra fissa al posto della barriera | `gestore/continuo.py` | `crea --sequenza fissa` (predefinita) o `libera`, `--finestra L` |
| Il tentativo successivo di un nodo riceve come lemmi i certificati dei figli che i tentativi precedenti hanno già estratto | `continuo.py`, `principale.py` | `crea --lemmi si` (predefinita con `pn`) |
| Cartelle dei lavori finiti impacchettate (un record compresso per lavoro, un file ogni 64 MB) e tolte | `gestore/pacchi.py` | `esegui --pacchi si` (predefinita con `pn`) |
| Potatura finale: resta solo la chiusura del certificato della radice | `principale.py` (`compatta`) | `esegui --compatta si`, `dama_gestore compatta` |
| Istantanee dello stato e compattazione del registro: la ripartenza non rilegge tutto | `gestore/istantanea.py`, `registro.py` | `esegui --istantanea N` |
| Copia della parte durevole su un altro disco, anche a gestore acceso | `principale.py` (`esporta`) | `dama_gestore esporta` |
| Foglie della prova con 9 e 10 pezzi (DESIGN 8 quater) in `rapporto.txt` e in `stato` | `gestore/foglie.py` | sempre |
| Ammissione dei lavori per memoria stimata (proposta di `docs/LAVORATORE_PER_LAVORO.md` §6) | `principale.py` | `esegui --memoria-gb G` |

Tutto resta non fidato (DESIGN 2.4): l'unico prodotto che conta è un
certificato che `dama_verify cert` accetta. Gli invarianti M1–M7 valgono come
prima; dove una frase di RISOLUTORE §11 non vale più per la politica nuova, lo
dice la tabella dei chiarimenti C16–C23 in fondo a §11.

## 2. La politica: lavoro e budget scelti dai numeri di prova

### 2.1 I numeri del grafo del gestore

Il gestore tiene il suo grafo superiore G (nodi espansi, nodi aperti,
terminali, fatti), come prima. Per l'obiettivo G_X un nodo dove muove X è un
nodo OR (basta un successore buono), gli altri sono nodi AND. Sulla parte di G
non ancora decisa il gestore calcola numeri di prova e di confutazione nel
modo classico:

- OR: pn = minimo dei pn dei figli, dn = somma dei dn;
- AND: pn = somma dei pn, dn = minimo dei dn;
- un nodo deciso (nei punti fissi NON_PERDE o PERDE, calcolati come prima) vale
  (0, ∞) o (∞, 0);
- un nodo aperto (foglia di G) riceve una **stima dall'evidenza**:
  - se ha già avuto tentativi non risolti: i numeri della radice del suo ultimo
    lavoro, così come il lavoro li scrive in `figli.txt` (riga `radice ... pn
    ... dn ...`, RISOLUTORE 2.6): sono nelle unità della ricerca del lavoratore,
    cioè della sua inizializzazione;
  - se non ne ha avuti ma un suo genitore sì: i numeri che l'ultimo lavoro del
    genitore aveva per lui (righe `nodo ... pn ... dn ...` di `figli.txt`), nelle
    stesse unità;
  - altrimenti (1, 1);
  - un nodo indizio (foglia del database «probabilmente perso per X», o lavoro
    finito `PERDE_INDIZIO`): (∞, d), con d il dn dell'ultimo tentativo in modo
    `certo` o 1: non si cerca mai di dimostrarlo NON_PERDE, si lavora per
    certificarlo PERDE solo quando serve (sotto);
  - un nodo bloccato (lavoro fallito, certificato rifiutato) o esaurito
    (divisione oltre `max_nodi`): (∞, ∞).

I cicli del grafo del gestore: una visita in profondità dalla radice,
nell'ordine dei successori; un arco che torna a un nodo sul cammino corrente è
una ripetizione, cioè una patta, che per G_X è buona: vale (1, ∞), facile da
dimostrare (il resto del ciclo deve comunque reggere, e lo decidono i punti
fissi) e impossibile da confutare passando di lì. Una prima versione ignorava
questi archi: un nodo che aveva solo la mossa che ripete risultava (∞, ∞) e
rendeva indimostrabile il suo genitore AND; l'ha trovato il test della
politica su un grafo a mano. Le trasposizioni si contano una volta per
genitore (le somme possono sovrastimare, come sempre sui DAG).

Questi numeri **ordinano soltanto il lavoro**: non entrano in nessun
certificato, e la chiusura della radice resta quella dei punti fissi (11.3,
passi 4–5).

### 2.2 Quale nodo: il nodo più dimostrativo, con le bandierine

Dalla radice si scende scegliendo, a un nodo OR che si può ancora dimostrare
(pn < ∞), il figlio con pn minimo (a parità, dn minimo, poi l'ordine di G);
altrove il figlio con dn minimo. Si saltano i figli che non possono servire:
decisi, (∞, ∞), con pn = ∞ sotto un OR ancora dimostrabile, con dn = ∞ sotto un
nodo non più dimostrabile. Così un nodo indizio non viene mai scelto finché la
radice si può ancora chiudere NON_PERDE considerando buoni gli altri nodi
aperti: è la regola C9 del gestore minimo, ottenuta dai numeri invece che da
un punto fisso ottimistico.

**Bandierine** (l'«equivalenza virtuale con bandiera» della ricerca a numeri
di prova a livello di lavori, `research_notes/.../parallel_proof_search.md`):
un nodo aperto che ha un lavoro deciso e non ancora consumato è segnato; i suoi
numeri non cambiano, ma la discesa non lo sceglie e torna indietro al
prossimo candidato migliore. Con L lavori in volo questi occupano i L nodi
aperti migliori, invece di ammucchiarsi sulla stessa linea; un nodo non ha mai
due lavori in volo, perché il tentativo successivo dipende dal risultato del
precedente. Se la discesa non trova niente di libero e nessun lavoro è in volo,
si prende il primo nodo aperto rilevante con un numero finito (mai fermarsi
quando c'è ancora lavoro possibile); se non c'è, la corsa finisce `IGNOTO` come
prima.

### 2.3 Con quale budget, e quando dividere

Per il nodo scelto n:

- **primo tentativo**: se l'ultimo lavoro di un genitore di n ha speso E
  espansioni sotto n senza deciderlo (colonna `espansioni` di `figli.txt`), il
  budget è il più piccolo B0·g^k ≥ 2E (al massimo `budget_max`); altrimenti B0.
  Un lavoro che ricominciasse da n con meno di E espansioni rifarebbe lo stesso
  lavoro del genitore e fallirebbe;
- **tentativo successivo** dopo un `IGNOTO`: budget × g (`--crescita`, 2 di
  norma), fino a `budget_max`;
- **divisione** quando l'ultimo tentativo era già a `budget_max` e non ha
  deciso: n entra in G come nodo interno, i suoi figli diventano foglie con i
  numeri e le espansioni che quel tentativo aveva per loro (2.1), e quindi con
  il primo budget dato dalla regola sopra. Un nodo che ha assorbito budget
  grandi senza convergere si divide; quelli piccoli non si dividono mai prima
  di aver provato i budget lunghi;
- **indizi**: un nodo indizio scelto (2.2) riceve lavori in modo `certo`, a
  partire dal budget del tentativo che ha trovato l'indizio, poi come sopra;
- un lavoro `NON_PERDE`/`PERDE` il cui certificato è andato perso (M2) si
  ripete con lo stesso budget, come prima;
- **oltre `budget_max`**, al più due tentativi in più (fino a `budget_max`·g²),
  solo se il nodo **converge**: gli ultimi due tentativi sono finiti `IGNOTO` e
  il minore fra pn e dn della radice del lavoro è sceso dal penultimo
  all'ultimo, cioè con più lavoro l'albero di prova (o di confutazione) del
  lavoratore si sta chiudendo invece di allargarsi. Altrimenti si divide.

Senza `--budget-max` vale B0·2^(R−1): lo stesso ultimo tentativo del gestore
minimo, così che con le opzioni di sempre le due politiche siano confrontabili.
«Budget che crescono dove l'evidenza dice che il nodo è vicino»: un nodo riceve
il tentativo successivo, più lungo, solo quando la discesa lo sceglie, cioè
quando i suoi numeri sono i migliori per decidere la radice; i nodi lontani
restano al budget piccolo o non vengono toccati. «Speculazione» (`crea
--speculazione si`, spenta): se nessun nodo è libero e c'è posto nella
finestra, si divide il nodo migliore che ha un lavoro in volo, per dare lavoro
agli slot vuoti; costa espansioni (il lavoro in volo e quelli dei figli si
sovrappongono); è provata (`test_continuo.py`: esito dell'oracolo, stessi lavori
con P = 1 e 3) ma non misurata sul cluster, e resta spenta.

### 2.4 Perché così

- Il profilo (§8) ha misurato che **dividere presto costa molto più di un
  tentativo lungo che fallisce**: un obiettivo che un lavoro risolve in 12 s ne
  richiedeva 135 con B0 = 10^5. Qui la divisione avviene solo a `budget_max`, e
  i figli partono già con budget proporzionati al lavoro che il genitore ha
  speso sotto di loro.
- La scelta per numeri di prova mette il lavoro dove serve per decidere la
  radice: un nodo OR già vicino alla prova non riceve lavoro sui fratelli; un
  nodo AND riceve prima il figlio che più probabilmente lo confuta.
- I numeri vengono dalla ricerca del lavoratore stesso, che ha esplorato quel
  sottoalbero; nessuna euristica nuova nel gestore.

## 3. Che cosa si tiene dei tentativi non risolti, e perché è corretto

Nulla di ciò che il gestore tiene da un lavoro non risolto entra in un
certificato senza passare dal verificatore. Per ciascuna cosa:

| Che cosa | A che cosa serve | Perché non può rendere falsa una prova |
|---|---|---|
| numeri della radice e dei figli, espansioni per figlio (`figli.txt`) | ordinare il lavoro (2.2), dimensionare i budget (2.3) | sono stime (M1): decidono soltanto quale lavoro parte e con quale budget; il risultato del lavoro è un certificato che il verificatore controlla per intero, qualunque sia la scelta che l'ha prodotto |
| certificati dei figli risolti (6.9) | (a) fatti, se il figlio è o entra in G, come prima; (b) **lemmi** per i tentativi successivi dello stesso nodo | (a) diventano fatti solo dopo `VERIFICA VALIDO` (M1). (b) un lemma non è un fatto: è un dato in ingresso al lavoratore, che lo cita con una riga `rif` e un'uscita; il certificato del nuovo lavoro si controlla con il suo pacchetto, e il verificatore ricontrolla per intero ogni certificato della chiusura (CERTIFICATI 4.3, 4.5: «un'impronta non sostituisce un certificato»). Un lemma sbagliato produce un certificato rifiutato, mai un fatto falso |
| espansioni spese su un nodo | quando dividere | solo una soglia |

I lemmi passati a un tentativo sono esattamente i certificati dei figli dei
tentativi precedenti dello stesso nodo, uno per (figlio, tipo), quello con
l'impronta minore: un insieme che dipende solo dal registro. Il file dei lemmi
è indirizzato dal contenuto (`lemmi/<sha>.txt`) e la sua impronta entra
nell'`id` del lavoro: è la condizione che C6 poneva per usare i lemmi senza
perdere il determinismo. File e certificati citati diventano durevoli prima
della riga `LAVORO` che li nomina; alla ripresa M2 li controlla come ogni altro
certificato citato dal registro. Un lavoro il cui file dei lemmi manca o è
alterato finisce con `ALLARME lemmi_mancanti` e `ESITO ERRORE`.

Che cosa **non** si tiene: la tabella di trasposizione e l'archivio del
lavoratore. Un tentativo più lungo riparte comunque da zero dentro la sua
ricerca, salvo i lemmi; continuare la sessione del tentativo precedente
richiederebbe una modifica del lavoratore (richiesta in §12).

## 4. Niente onde: che cosa garantisce il gestore continuo

### 4.1 Due anelli

- **L'anello fisico** lancia i lavori già decisi (righe `LAVORO`) e le verifiche
  in coda appena uno slot si libera, raccoglie i lavori finiti (`ESITO`, copia
  del certificato, verifiche anticipate del certificato principale e dei
  certificati dei figli che sono in G), impacchetta le cartelle.
- **La macchina logica** consuma i risultati, valuta G, chiude la radice e
  decide il passo successivo, che scrive come un gruppo tutto-o-niente
  `PASSO <k> <c> <n>` (n righe: una `LAVORO`, oppure le `NODO` di una divisione).

```
c = 0 (risultati consumati), n = 0 (lavori decisi)
ripeti:
    aspetta che ogni certificato di cui lo stato logico ha bisogno abbia il suo verdetto
    se la radice è decisa in S_c: componi, verifica, fine
    se n − c < L e la politica trova un passo: scrivilo (PASSO k c ...)
    altrimenti se il lavoro numero c+1 (nell'ordine delle righe LAVORO) ha il suo ESITO: consumalo, c += 1
    altrimenti se c = n: fine IGNOTO
    altrimenti: aspetta
```

S_c, lo stato logico, è costruito **solo dai primi c lavori nell'ordine in cui
sono stati decisi**: i fatti sono i certificati verificati che sono il
certificato principale di uno di quei lavori, o il certificato di un figlio per
un nodo di G, o la composizione della radice; la storia di ogni nodo sono i suoi
tentativi fra quei c; in volo sono i lavori decisi e non consumati. Un lavoro
che finisce presto aspetta il suo turno per entrare in S_c; intanto il suo
slot è già passato al lavoro successivo, perché le decisioni sono fino a L
lavori avanti.

### 4.2 La garanzia (sequenza fissa)

**I lavori decisi, i fatti usati e il certificato della radice sono funzione
soltanto di CONFIG e dei risultati dei lavoratori** (deterministici con budget
in espansioni): non dipendono da P, dai tempi, dall'ordine in cui i lavori
finiscono, né dalle interruzioni. È la stessa garanzia delle onde, con una
finestra di L lavori al posto della barriera. L è in CONFIG; P è un'opzione di
`esegui` e si può cambiare da una ripresa all'altra senza cambiare nulla.
Ripresa: c riparte dal `c` dell'ultima riga `PASSO`, i primi c lavori si
consumano di nuovo dal registro e dai pacchi, e la macchina rifà esattamente i
passi che avrebbe fatto senza l'interruzione (i passi già scritti sono nel
registro, quelli non scritti si rifanno uguali). Lo stato raggiunto da un
registro è valido anche se il registro è stato troncato in qualsiasi punto: è
lo stato di una macchina che si è fermata lì.

Il prezzo è il «blocco in testa»: se il lavoro c+1 è lungo, gli altri finiti
dopo di lui aspettano, e con la finestra piena gli slot possono restare
liberi. Con L = 2P lo slot resta libero solo se P lavori decisi dopo il lavoro
c+1 sono già finiti tutti mentre lui gira ancora. Misura (§9.2, §9.3): con
lavori fino a 3,2·10^7 espansioni e L = 2P = 56 gli slot liberi erano il 34%,
quasi tutti con la finestra piena; con L = 6P = 168 l'8% (la sequenza libera
l'1%). Il valore predefinito di `crea` resta 2P; per il pilota si raccomanda
6P (§10). Una finestra più larga vuol dire decisioni prese su informazione un
po' più vecchia: su x1 L = 56 e L = 168 hanno deciso gli stessi lavori.

### 4.3 Sequenza libera

Con `--sequenza libera` i risultati si consumano appena arrivano (e i lavori in
volo su nodi diventati inutili si annullano: `ESITO <id> ANNULLATO`). Nessun
blocco in testa, informazione più fresca. Garanzia: **lo stesso esito** della
radice (NON_PERDE, PERDE; IGNOTO entro il budget dipende dalla strada), un
certificato della radice sempre controllato per intero, e una ripresa che
arriva a uno stato valido dal solo registro (lo stato logico dopo la ripresa è
quello di tutti i risultati registrati); il certificato e i lavori possono
cambiare da un'esecuzione all'altra. I test di interruzione che confrontano il
certificato byte per byte valgono per la sequenza fissa; per la libera un test
proprio confronta l'esito con l'oracolo sui grafi e con il riferimento sotto
uccisioni casuali del gestore, e controlla ogni certificato finale altrove.

### 4.4 Verifiche

Le verifiche girano nello stesso gruppo di P slot (precedenza sui lavori nuovi)
e partono appena un lavoro finisce (verifica anticipata del certificato
principale e dei figli già in G). La macchina logica aspetta solo i verdetti
dei certificati che lo stato logico usa: con la finestra, la latenza di 4 s
di una verifica (apertura del database del verificatore, PROFILO_CATENA 9.1) è
quasi sempre già passata quando il lavoro arriva al suo turno.

## 5. Disco

### 5.1 Disposizione

```
<stato>/                               disco locale del nodo (/scratch_local, fuori da $SCRATCH)
  CONFIG GENERAZIONE LOCK rapporto.txt              ┐
  registro/registro.<g>[.<k>].log                   │ parte durevole: si copia altrove
  registro/istantanea.<seq>.<g>.txt                 │ (dama_gestore esporta)
  certificati/<sha>.txt|.bin   composizione/        │
  lemmi/<sha>.txt                                   ┘
  pacchi/pacco.<g>.<k>.dat     cartelle dei lavori finiti, un record compresso per lavoro
  lavori/<id>.g<g>.tmp/        lavori in corso
```

- **Pacchi.** Dopo `ESITO`, la copia del certificato principale e le verifiche
  anticipate, la cartella del lavoro (≈10 file: `esito.txt`, `figli.txt`,
  `statistiche.txt`, `configurazione.txt`, certificato, `figli/`, …) diventa un
  record zlib in coda a un file di pacchi (64 MB al massimo), con intestazione
  `PACCO 1 <id> <lunghezza> <sha256>`; il record si sincronizza, poi la cartella
  si toglie. I pacchi servono a pianificare (`figli.txt`), a ritrovare i
  certificati dei figli quando un nodo entra in G o diventa lemma, e come copia
  di riserva per M2 (anche il certificato principale è nel pacco).
- **Potatura finale.** A radice risolta, `esegui --compatta si` o `dama_gestore
  compatta` tengono solo la chiusura del certificato della radice
  (DESIGN 4.7: si conservano tutti i certificati da cui dipende la prova,
  quelli esplorativi non più citati si possono togliere): ogni altro
  certificato citato dal registro riceve una riga `POTATURA <sha>`, poi si
  tolgono i file, i pacchi e i lemmi.

### 5.2 Perché è sicuro

- **M2/M4.** Una cartella si toglie solo dopo che il suo record è durevole e
  dopo che tutto ciò che il registro cita del lavoro (il certificato
  principale) è in `certificati/`. Nessuna riga del registro cita un pacco:
  perderne uno può cambiare la pianificazione successiva, mai la validità di un
  fatto. Un risultato di una generazione precedente (cartella in posto senza
  `ESITO`, M4) non si impacchetta prima del suo `ESITO`.
- **Interruzioni.** Uccisione a metà di un record: il record troncato non passa
  il controllo di lunghezza o di impronta e si ignora; la cartella è ancora lì
  e alla ripresa si impacchetta di nuovo (mai due record validi per lo stesso
  lavoro). Uccisione fra il record e la rimozione: la ripresa trova la cartella
  e il record, e toglie la cartella. Potatura: le righe `POTATURA` si scrivono
  e si sincronizzano **prima** di togliere un file; un'interruzione in mezzo
  lascia solo file in più, e M2 ignora i certificati potati; la potatura si
  può ripetere.
- **Nulla di citato manca mai.** La chiusura del certificato della radice non
  si tocca; i test (§11) controllano che dopo la potatura una ripresa dimostri
  la stessa radice senza allarmi e che il certificato della radice sia `VALIDO`
  in una cartella che contiene solo ciò che cita.
- **Due gestori (M6).** I nomi dei pacchi contengono la generazione; un gestore
  escluso controlla il possesso prima di aggiungere un record.

### 5.3 Quanto, dove, quando

Misure (§9.2, job 36619; l2 è l'unica corsa lunga, 10 minuti a pieno regime):

| | gestore minimo | gestore nuovo (pacchi) |
|---|---:|---:|
| byte scritti ogni 1 000 espansioni | 143 | **14,5** |
| byte all'ora, un job da 28 slot | ~2,0 GB | **~350 MB** |
| file all'ora, un job da 28 slot | ~137 000 | **~700–1 300** (certificati dei fatti e dei lemmi, file dei lemmi; un file di pacchi ogni 64 MB) |
| per lavoro nel pacco (compresso, figli compresi) | — | ~20 KB |
| `certificati/` (parte durevole) all'ora | ~580 MB | ~260 MB |
| dopo la potatura finale (obiettivi risolti, §9.2) | 1,7–8 MB, 16–22 file | uguale |

Un mese di quattro job da 28 slot (la capacità di un nodo) al ritmo di l2:
con il gestore nuovo **~1 TB e 2–4 milioni di file** in tutto (di cui ~0,75 TB
di `certificati/`), con il gestore minimo ~6 TB e ~400 milioni di file. Il ritmo
vero della campagna dipende da quanti lavori si risolvono e da quanto sono
grandi i loro certificati: sulle aperture, con lavori più lunghi e meno
risolti, i certificati per ora saranno meno; la stima va rifatta nel pilota con
`stato` e `du` ogni ora.

Dove:

- **Cartella di stato sul disco locale del nodo**, fuori da `$SCRATCH` del job
  (che il wrapper cancella alla fine): per esempio
  `/scratch_local/<user>/dama/stato/<obiettivo>/`. Il gestore deve girare sul
  nodo che la ospita (tutto il gestore è locale: `fsync` e `flock` su un file
  system di rete non sono stati provati).
- **Copia della parte durevole ogni ora** su `/beegfs` (14 TB, condiviso; la
  politica di conservazione è da accertare, DESIGN 3.1): `dama_gestore esporta
  <stato> <dest>` è sicura a gestore acceso (copia registro e istantanee prima
  dei certificati, e ogni certificato diventa durevole prima che una riga lo
  citi). Con `--pacchi`, a gestore fermo, la copia riparte esattamente dove era.
  Lo scratch del nodo non ha copie: è la copia operativa (DESIGN 4.7).
- **`/work` (50 GB per tutto il progetto)**: solo binari e, alla chiusura di
  ogni obiettivo, la chiusura del certificato della radice compressa (pochi MB
  per obiettivo a 12–13 pezzi; molto di più per l'apertura) e il registro.
  Non ci sta né lo stato né la sua copia oraria.
- **Quando**: `esporta` ogni ora (o a ogni istantanea) e alla fine di ogni job
  PBS (prima del limite di 48 ore); `compatta` + copia su `/work` alla chiusura
  di un obiettivo.

## 6. Ripartenza: istantanee e compattazione del registro

`esegui --istantanea N` scrive ogni N righe del registro (e alla fine della
corsa) un'istantanea `registro/istantanea.<seq>.<g>.txt`: lo stato riletto
(tutte le righe fino a `seq`) in una riga JSON, più due cache (la classe di ogni
nodo di G, che dipende solo da CONFIG; la firma — dimensione e data — di ogni
certificato la cui impronta il gestore ha controllato o scritto), più
l'impronta SHA-256 di tutto. Dopo l'istantanea il registro continua in un
segmento nuovo (`registro.<g>.<k>.log`) e si tolgono i file del registro e le
istantanee coperti dalla **penultima** istantanea valida.

- **Integrità.** Un'istantanea con impronta errata si scarta (e si dice in
  stderr); si usa la precedente, e le righe dopo di essa ci sono ancora. Si
  scarta anche un'istantanea che contiene righe di una generazione esclusa
  (C15): esiste un registro di generazione più alta che comincia a una
  sequenza ≤ `seq`. Se nessuna istantanea vale e il registro non comincia più
  da 1, il gestore si ferma (codice 6): la corruzione si rileva sempre, come
  una riga errata in mezzo al registro.
- **Interruzioni.** L'istantanea è una scrittura durevole (tmp, fsync,
  rinomina, fsync della cartella); la compattazione toglie solo file coperti da
  due istantanee durevoli; un'interruzione lascia file in più, mai in meno.
- **M2 alla ripresa.** Un certificato la cui firma coincide con quella
  dell'istantanea non si rilegge; `--controllo-completo` li rilegge tutti.
  Questa è l'unica garanzia che si allenta, e di poco: un'alterazione che
  conserva dimensione e data del file sfugge al controllo alla ripresa, ma non
  alla verifica completa della composizione (M7), che rilegge ogni certificato
  della chiusura.

Altre due cache, che dipendono solo dal contenuto e quindi non possono
invecchiare: i riferimenti di ogni certificato (sono nel contenuto, che
l'impronta nomina) e, per la politica `pn`, `figli.txt` già letto di ogni
lavoro finito (non si decomprimono di nuovo i pacchi). Alla ripresa i file del
registro interamente coperti dall'istantanea non si leggono (basta l'ultima
riga), e `certificati/` si scorre una volta sola.

Misura (`bench/riavvio.py`, job 36629, cpu05 quasi scarico: stato sintetico
con 200 000 lavori, 100 000 nodi superiori, un certificato di 5 KB ogni due
lavori — 100 000 file, 494 MB —, registro di 700 000 righe (92 MB) per le onde
e 900 000 (100 MB) per pn, radice già risolta, così `esegui` riparte e chiude
subito; secondi per tutta la ripartenza, fra parentesi la fase `avvio`:
rilettura, M2, servizio):

| | onde | pn |
|---|---:|---:|
| registro intero, ogni certificato rihashato (il gestore minimo) | 14,4 (10,6) | 26,8 (12,2, più 11,6 di rilettura dei pacchi) |
| dall'istantanea, M2 per firme | **7,2** (3,3) | **11,2** (4,5, più 3,0) |
| dall'istantanea, `--controllo-completo` | 9,0 (5,1) | 12,9 (6,3, più 3,0) |
| scrittura di un'istantanea | 4,2 | 6,7 |

La ripartenza costa la metà o meno, ma resta lineare nella dimensione dello
stato (caricare il JSON, un `stat` per certificato, per pn riconsumare i primi c
lavori): a 10^7 lavori sarebbero minuti, non ore. Per andare oltre servirebbe
uno stato su disco consultato senza caricarlo tutto (§14).

## 7. Più gestori su nodi diversi

Ogni obiettivo o sotto-obiettivo ha la sua cartella di stato (DESIGN 8 ter),
sul disco locale del nodo che lo lavora; nessun file è condiviso in scrittura
fra due cartelle. Un gestore usa solo: i propri file, gli eseguibili e il
database in sola lettura (`/work`, `/scratch_local`). Per spostare un obiettivo
su un altro nodo: `dama_gestore esporta <stato> <dest> --pacchi` a gestore
fermo, poi `esegui` sul nodo nuovo (gli eseguibili e il database devono stare
agli stessi percorsi, che CONFIG registra con le loro impronte). Per usare i
risultati di un altro obiettivo (per esempio un PERDE per G_Y come uscita di un
NON_PERDE per G_X, CERTIFICATI 4.2) basterebbe copiarne i certificati e passarli
come lemmi: non è implementato.

## 8. Le foglie a 9 e 10 pezzi

DESIGN 8 quater: ci si fida del database a 9 e 10 pezzi e si contano le foglie
della prova che vi poggiano. Il gestore conta le posizioni distinte dei record
`foglia` nella chiusura del certificato della radice (testo e binario), per
numero di pezzi, e lo scrive in `rapporto.txt` e in `stato`:

```
foglie_9_10 <n9> <n10> totale <n> per_pezzi <pezzi:n,...>
```

`stato --foglie` dà lo stesso conto sull'unione dei certificati di tutti i
fatti correnti (un limite superiore prima che la radice sia risolta).

## 9. Misure contro il gestore minimo

Tutte con i binari del commit d979b8d nel build di produzione (job 36617:
`g2-solver` cascadelake+lto+pgo, `g2-verify`, `g2-egdb_tool`), database 2–10,
28 slot, `--esecutore servizio`, tabella 4 GiB, **opzioni di ricerca
raccomandate** (LABORATORIO_1 §4: mobilità + valutazione, ε = 1/4, archivio
2 GiB). «onde» è il gestore minimo con le correzioni del profilo; «pn» il
gestore nuovo con `--sequenza fissa`, finestra 2P = 56, lemmi; «pn lungo»
aggiunge `--budget-max` = 32·B0 (il gestore minimo arriva a 2·B0). Ogni
certificato della radice è stato controllato da `dama_verify cert` in una
cartella vuota con la sola chiusura (colonna «verifica isolata»), poi la
cartella è stata potata (`dama_gestore compatta`) e fatta ripartire: sempre lo
stesso certificato, nessun allarme.

### 9.1 Insieme di base (job 36617, cpu05 libero)

Con le opzioni raccomandate gli obiettivi del mini-pilota del profilo sono
diventati facili: 7–32 lavori, 12–22 s, quasi tutto avvio (servizio, prima
classificazione) e coda; i due gestori fanno gli stessi lavori o quasi.

| Obiettivo | onde: s, lavori, espansioni | pn: s, lavori, espansioni | Certificato della radice (onde / pn) |
|---|---|---|---|
| s1 | 12, 9, 0,21 M | 12, 9, 0,21 M | stesso |
| s2 | 12, 9, 0,08 M | 12, 9, 0,08 M | stesso |
| m1 | 18, 30, 2,45 M | 22, 32, 2,82 M | 7 file 706 KB / 16 file 943 KB |
| m2 | 13, 26, 0,94 M | 13, 26, 0,94 M | stesso |
| m3 | 12, 8, 0,16 M | 12, 8, 0,16 M | stesso |
| m4 | 12, 7, 0,05 M | 13, 7, 0,05 M | stesso |

`pn lungo` e `pn libera` danno gli stessi numeri a ±2 s. Lettura: su obiettivi
che si chiudono in poche decine di lavori la politica non conta; conta il
costo fisso (avvio del servizio 3–4 s, verifiche da 4 s). Il confronto vero è
negli obiettivi grandi.

### 9.2 Obiettivi grandi (job 36619, cpu05 condiviso: carico 16–27 su 112)

B0 = 10^6, D = 2, limite 10 minuti. «IGNOTO» è la quota delle espansioni spese
in lavori finiti senza risultato (la cifra 89–96% del profilo).

| Obiettivo | Gestore | Esito | Tempo (s) | Lavori | Espansioni | in lavori IGNOTO | Slot liberi | Disco, picco | Disco dopo la potatura | Chiusura della radice | Foglie 9 / 10 pezzi |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| l1 | onde | NON_PERDE | 38 | 49 | 25,1 M | 84% | 68% | 15,9 MB / 466 file | 1,7 MB / 16 | 7 file, 1,65 MB | 1 084 / 580 |
| l1 | pn lungo | NON_PERDE | 41 | 55 | 46,8 M | 79% | 65% | 6,8 MB / 61 | 3,1 MB / 16 | 7 file, 3,00 MB | 2 633 / 1 807 |
| l3 | onde | NON_PERDE | 28 | 64 | 22,3 M | 45% | 48% | 48,1 MB / 688 | 3,3 MB / 19 | 10 file, 3,15 MB | 2 777 / 1 885 |
| l3 | pn lungo | NON_PERDE | **18** | 45 | **11,4 M** | **18%** | 46% | (sotto i 20 s del campionamento) | 3,3 MB / 19 | 10 file, 3,15 MB | 2 777 / 1 885 |
| x1 | onde | NON_PERDE | 57 | 74 | 60,5 M | 72% | 69% | 57,1 MB / 853 | 8,1 MB / 22 | 13 file, 8,0 MB | 8 489 / 6 640 |
| x1 | pn lungo | NON_PERDE | **40** | 63 | 53,7 M | 76% | 69% | 11,6 MB / 80 | 7,9 MB / 26 | 17 file, 7,8 MB | 8 295 / 6 988 |
| x2 | onde | NON_PERDE | 24 | 49 | 27,8 M | 63% | 57% | 54,8 MB / 662 | 4,5 MB / 17 | 8 file, 4,4 MB | 4 041 / 3 216 |
| x2 | pn lungo | NON_PERDE | 23 | 50 | 28,4 M | 61% | 47% | (sotto i 20 s) | 4,6 MB / 17 | 8 file, 4,4 MB | 4 041 / 3 216 |
| l2 | onde | non chiuso in 10 min | 609 | 3 053 decisi, 2 622 finiti | 2,30 G | 97% | 8% | 329 MB / 22 859 | — | — | — |
| l2 | pn lungo | non chiuso in 10 min | 609 | 727 decisi, 708 finiti | 3,99 G | 98% | 29% | **58 MB / 211** | — | — | — |

Che cosa si vede:

- **Tempo**: pn lungo chiude l3 in 18 s invece di 28 con metà delle espansioni
  e una quota `IGNOTO` del 18% invece del 45%; x1 in 40 s invece di 57; x2 pari;
  l1 un po' peggio (un tentativo lungo di troppo: 46,8 M espansioni contro
  25,1 M). Sugli obiettivi che un lavoro lungo risolve, «tentativo più lungo
  invece di dividere» paga.
- **Lavoro buttato**: la quota `IGNOTO` non scende sotto il 60–80% quando
  servono più tentativi: con il raddoppio, i tentativi falliti costano quanto
  l'ultimo, e il lavoratore ricomincia da zero (§12, richiesta 1).
- **l2** (il solo obiettivo davvero difficile): il gestore minimo l'ha diviso
  in largo (1 962 nodi del grafo superiore, 318 fatti, 3 053 lavori da 1–2 M),
  pn l'ha tenuto stretto (231 nodi, 41 fatti, lavori fino a 32 M: 87 da 8 M, 55
  da 16 M, 57 da 32 M); nessuno dei due ha deciso un figlio della radice in 10
  minuti. Con pn il nodo ha fatto il 74% di espansioni in più nello stesso
  tempo (lavori lunghi: meno avvii, meno verifiche) ma ha lasciato liberi il
  29% degli slot: per 4 395 slot-secondi su 5 100 la finestra era piena e il
  lavoro più vecchio non ancora consumato girava ancora (blocco in testa, 4.2).
  Da qui la misura del §9.3.
- **Disco**: a parità di tempo pn scrive 5,7 volte meno byte e 100 volte meno
  file (l2: 58 MB in 211 file contro 329 MB in 22 859), pur avendo fatto più
  lavoro: per espansione, **14,5 byte ogni 1 000 espansioni contro 143**.
- **Memoria** (PSS dell'albero del gestore, picco): l2 pn 131 GiB, onde 110 GiB;
  RSS massimo di un lavoratore 14,3 GB con i lavori da 32 M (7,2 GB con quelli
  da 2 M). Con lavori lunghi e tabella da 4 GiB, 28 lavoratori stanno nei 190 GB
  del job solo perché non arrivano tutti insieme al massimo (§10).
- **Certificato della radice**: di dimensione simile (stessa chiusura in l3 e
  x2); il conto delle foglie a 9–10 pezzi è nel rapporto: da qualche centinaio a
  ~15 000 posizioni per obiettivo, cioè la prova di un obiettivo a 12–13 pezzi
  poggia per gran parte sul database non verificato a 9–10 pezzi.

### 9.3 Finestra e ordine (job 36621, cpu05 condiviso: carico 11–25)

Codice finale salvo la regola degli archi all'indietro di 2.1 (trovata dopo:
cambia le stime solo sui grafi superiori con ripetizioni). l2 con 15 minuti, x1;
pn con `--budget-max` 32·B0 e finestra 2P = 56, 6P = 168, oppure sequenza libera.

| Obiettivo | Gestore | Esito | Tempo (s) | Lavori | Espansioni | in lavori IGNOTO | Slot liberi | Disco, picco | Chiusura della radice |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| x1 | onde | NON_PERDE | 54 | 74 | 60,5 M | 72% | 70% | 57,1 MB / 853 file | 13 file, 8,0 MB |
| x1 | pn, L = 56 | NON_PERDE | **39** | 63 | 53,7 M | 76% | 69% | 20,4 MB / 86 | 17 file, 7,8 MB |
| x1 | pn, L = 168 | NON_PERDE | **39** | 63 | 53,7 M | 76% | 69% | 11,6 MB / 80 | 17 file, 7,8 MB (lo stesso di L = 56) |
| x1 | pn, libera | NON_PERDE | 44 | 60 | 49,0 M | 75% | 75% | 13,5 MB / 67 | 14 file, 7,0 MB (un altro, `VALIDO`) |
| l2 | onde | non chiuso in 15 min | 906 | 9 185 decisi | 3,87 G | 98% | 7% | 552 MB / 56 699 | — |
| l2 | pn, L = 56 | non chiuso | 908 | 1 097 decisi | 5,90 G | 97% | **34%** | 116 MB / 237 | — |
| l2 | pn, L = 168 | non chiuso | 912 | 1 599 decisi | **8,34 G** | 97% | 8% | 136 MB / 400 | — |
| l2 | pn, libera | non chiuso | 910 | 1 680 decisi | **8,75 G** | 97% | **1%** | 133 MB / 324 | — |

- **La finestra 6P toglie quasi tutto il blocco in testa** (34% → 8% di slot
  liberi su l2) senza perdere la garanzia della sequenza fissa; la sequenza
  libera arriva all'1%. Nello stesso tempo pn con L = 168 fa **2,15 volte le
  espansioni** del gestore minimo, con un quarto dei byte e un centesimo dei
  file.
- Su l2 nessuna configurazione decide un figlio della radice in 15 minuti. Il
  gestore minimo ha 5 174 nodi superiori, 763 fatti e 9 185 lavori da 1–2 M; pn
  300–400 nodi, 52–63 fatti, lavori fino a 32 M (106 da 32 M con L = 168). La
  regola «oltre `budget_max` se converge» non è mai scattata.
- La quota di espansioni nei lavori `IGNOTO` resta 97–98% su un obiettivo non
  chiuso, com'è ovvio: finché la radice non si decide, quasi tutto il lavoro è
  in lavori che non hanno chiuso il proprio nodo (lo stesso nel gestore minimo).

## 10. Impostazioni raccomandate per il pilota

| Che cosa | Valore | Perché |
|---|---|---|
| politica | `crea --politica pn` | §9: meno tempo e meno espansioni dove un tentativo lungo basta, 2× il lavoro nello stesso tempo sull'obiettivo difficile, disco ÷4–10 |
| sequenza e finestra | `--sequenza fissa --finestra 168` (6P con P = 28) | §9.3: slot liberi dal 34% all'8% conservando lavori e certificato riproducibili; la libera (1%) solo se il certificato riproducibile non serve |
| budget iniziale B0 | 10^6 espansioni | il costo fisso per lavoro (avvio dal servizio ~0,2 s, una verifica da 4 s, ~20 KB) va diviso su qualche secondo di ricerca (PROFILO_CATENA §8) |
| `--budget-max` | 32·B0 = 3,2·10^7 | lavori fino a ~1 minuto; oltre, due tentativi in più solo se il nodo converge (2.3) |
| `--crescita` | 2 | il raddoppio è il compromesso classico fra tentativi persi e sforamento |
| profondità iniziale D | 1 o 2 | dà subito lavoro a tutti gli slot; la politica poi divide solo a `budget_max` |
| `--lemmi` | `si` | §3; costo nullo quando non ci sono figli risolti |
| `--speculazione` | `no` | non misurata utile |
| lavoratori per job | 28, uno per core del job | memoria: con lavori da 3,2·10^7 e tabella fissa da 4 GiB il picco PSS misurato con 28 è 131 GiB (§9.2): sta nei 190 GB con poco margine. Con il lavoratore nuovo di `docs/LAVORATORE_PER_LAVORO.md` (`--opzioni-lavoratore "--mib-tabella-max 4096 ..."`, tabella proporzionata al budget) un lavoratore da 10^7 sta in ~1,7 GB |
| ammissione per memoria | `esegui --memoria-gb 180` (job da 190 GB) | un lavoro parte solo se la memoria stimata dei lavori e delle verifiche in corso resta sotto il limite (modello M(B) di LAVORATORE_PER_LAVORO §6); cambia solo quando partono i lavori, non quali |
| esecuzione | `esegui --esecutore servizio --pacchi si --istantanea 20000` | |
| alla chiusura | `--compatta si` (o `dama_gestore compatta` dopo aver copiato ciò che serve) | |
| copia | `dama_gestore esporta` ogni ora su `/beegfs`; chiusure compresse su `/work` | §5.3 |

## 11. Test

`manager/tests/run_all.sh` ora comprende `test_continuo.py`, e tutte le suite
girano anche con la politica nuova (`DAMA_GESTORE_CREA="--politica pn
--finestra 4"`). Nessun test esistente è stato indebolito; tre sono stati
adattati a ciò che con i pacchi cambia posto, senza togliere controlli:

- `test_invarianti.py`, `precedente`: la `richiesta.txt` di un lavoro si legge
  dalla sua cartella **o dal suo pacco** (`comune.leggi_file_lavoro`);
- `test_invarianti.py`, `alterato`: «togliere ogni copia» di un certificato
  ora toglie anche le copie nei pacchi (`comune.rimuovi_copie_nei_pacchi`), così
  il test controlla ancora l'esclusione e la riesecuzione;
- `test_interruzioni.py`: i conteggi degli eventi e degli allarmi vengono dallo
  stato riletto (istantanea più registro) invece che dal testo del registro,
  che con la compattazione non comincia più da 1; senza istantanee i numeri sono
  gli stessi di prima, quindi anche le sequenze casuali dei punti armati. Con
  la politica `pn` si aggiungono i punti di crash `pacco` e, se attivi,
  `istantanea`, `compatta`, `potatura`.

Correzioni trovate dai test durante lo sviluppo: M5 (fatti opposti) guarda
ogni fatto verificato del registro, non solo quelli che lo stato logico usa
(`test_invarianti.py`, `conflitto`); le cartelle temporanee dei lavori ancora in
corso quando la radice si chiude si tolgono subito (`test_continuo.py`,
`pacchi`); il conto delle foglie usa la stessa chiave per testo e binario; gli
archi all'indietro valgono (1, ∞) (2.1).

**Risultati sul cluster** (job 36629, cpu05, 16 core; i sei modi in parallelo,
ognuno con al più 2 lavoratori; database 2–8 per `reali`):

| Modo (`DAMA_GESTORE_CREA` / `DAMA_GESTORE_ESEGUI`) | Suite | Esito |
|---|---|---|
| — / — (gestore minimo) | grafi, reali, iniezioni, invarianti, interruzioni, continuo | 6/6 OK |
| — / `--esecutore servizio` | grafi, reali, invarianti, interruzioni | 4/4 OK |
| `--politica pn --finestra 4` / — | grafi, reali, iniezioni, invarianti, interruzioni | 5/5 OK |
| `--politica pn --finestra 4` / `--esecutore servizio` | grafi, reali, invarianti, interruzioni | 4/4 OK |
| `--politica pn --sequenza libera --finestra 3` / — | grafi, reali, iniezioni (gli altri confrontano i certificati byte per byte) | 3/3 OK |
| `--politica pn --finestra 4` / `--istantanea 25 --compatta si` | grafi, reali, iniezioni, interruzioni | 4/4 OK |

Nelle interruzioni con pn: 90–100 esecuzioni con punti di crash armati per
scenario, fra cui 4–16 uccisioni a metà di un record di pacco, sempre lo stesso
esito e lo stesso certificato della radice del riferimento, `VALIDO` altrove,
nessun lavoratore orfano. `test_continuo.py` sul cluster: tutte le parti OK
(la parte `speculazione` è stata aggiunta dopo il job ed è passata in locale).
In locale (WSL, scala 0,25, 15 uccisioni) le stesse suite sono passate dopo
ogni modifica.

## 12. Richieste al lavoratore (`solver/`)

Il gestore funziona con il lavoratore di oggi (commit d979b8d: `risolvi`,
`servizio`, `--lemmi`, `figli.txt`). Due richieste piccole, nell'ordine:

1. **Riprendere un tentativo invece di ricominciarlo.** Opzioni
   `--salva-sessione <file>` (a fine lavoro, anche `IGNOTO`: l'archivio dei
   testimoni e, facoltativo, le voci della tabella) e `--riprendi-sessione
   <file>` (un lavoro sullo stesso nodo, obiettivo e modo parte da lì). Perché:
   con budget raddoppiati la somma dei tentativi falliti è circa quanto l'ultimo
   tentativo, e oggi è tutta lavoro ripetuto (§9); i lemmi recuperano solo i
   figli già certificati. Correttezza: l'archivio contiene solo risultati
   incondizionati da cui il lavoratore estrae certificati che il verificatore
   controlla per intero; le voci della tabella sono stime. Determinismo: il
   file è funzione deterministica del lavoro precedente; il gestore metterebbe
   la sua impronta nell'`id` (come per i lemmi, C18).
2. **Numeri dei nipoti per la divisione**: il gestore può già chiedere
   `--profondita-dati 2`, ma il costo per lavoro non è misurato; se è piccolo,
   una divisione potrebbe dare numeri e budget iniziali anche al livello
   successivo. Richiesta: misurarlo (è codice del lavoratore).

Dal lato del codice fidato resta la proposta di PROFILO_CATENA 9.1
(`dama_verify` in modo servizio): con la finestra la latenza di 4 s per
verifica non sta più sul percorso critico, ma la CPU sì.

## 13. Come riprodurre

Dalla radice della copia di lavoro, con Git Bash, un job per volta, etichetta
`gestore2`. I binari si costruiscono dal commit d979b8d (gli altri agenti
modificano `solver/`, `egdb*/` e `verify/` nella copia di lavoro):

```sh
git archive --format=tar -o manager/bench/cluster/head_gestore2.tar d979b8d solver core egdb egdb_raw verify docs/REGOLE.md
W="/c/Program Files/Git/usr/bin/bash.exe"
D="manager solver core egdb egdb_raw verify ref corpus scripts docs"
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh gestore2 28 110 190 manager/bench/cluster/gestore2_01_pilota.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh gestore2 28 115 190 manager/bench/cluster/gestore2_02_grandi.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh gestore2 16 110 64 manager/bench/cluster/gestore2_03_test.sh $D
SOL_FULLDB=1 "$W" scripts/cluster/sol_job.sh gestore2 28 85 190 manager/bench/cluster/gestore2_04_pn.sh $D
```

- `gestore2_04_pn.sh`: l2 e x1 (`bench/minipilota_pilota_l2.txt`) con finestra
  2P, 6P, sequenza libera e gestore minimo.

- `gestore2_01_pilota.sh`: costruisce `g2-solver` (cascadelake, lto, pgo),
  `g2-verify`, `g2-egdb_tool` in `$BUILD/bin`; insieme di base con le opzioni
  raccomandate (`bench/minipilota_pilota.txt`) in quattro configurazioni.
- `gestore2_02_grandi.sh`: obiettivi grandi (`bench/minipilota_pilota_grandi.txt`).
- `gestore2_03_test.sh`: `manager/tests/run_all.sh` in sei modi in parallelo
  (ognuno al più 2 lavoratori) e `bench/riavvio.py`.

Le tabelle di §9 si rigenerano con
`python3 -I -B manager/bench/confronto.py _cluster/gestore2/<job>/mp_*` (e `mpg_*`).
In locale (WSL, al più 2 lavoratori): `manager/tests/run_all.sh`, con
`DAMA_GESTORE_CREA="--politica pn --finestra 4"` per la politica nuova.

## 14. Limiti e problemi aperti

- **I tentativi ripartono ancora da zero** dentro il lavoratore: i lemmi tengono
  solo i figli già certificati. È la richiesta 1 di §12. Con budget che
  raddoppiano, la quota di espansioni nei lavori `IGNOTO` non può scendere molto
  sotto la metà sui nodi che richiedono più tentativi.
- **Numeri in unità del lavoratore.** Le stime vengono dai `pn`/`dn` dei lavori,
  che dipendono dall'inizializzazione (con le opzioni raccomandate, mobilità e
  valutazione): non sono espansioni. I nodi mai lavorati e senza dati del
  genitore valgono (1, 1) e quindi vengono scelti presto (esplorazione in
  ampiezza della frontiera iniziale). Funziona, ma non è tarato.
- **Blocco in testa** della sequenza fissa (4.2): con lavori di durata molto
  diversa gli slot possono restare liberi; la sequenza libera lo toglie al
  prezzo del certificato non riproducibile.
- **Memoria del gestore**: lo stato logico tiene in memoria `figli.txt` di ogni
  lavoro consumato (qualche centinaio di byte per lavoro); a 10^7 lavori sono
  GB. Per la campagna serve tenerne solo l'ultimo tentativo per nodo.
- **Costo per decisione**: numeri e selezione si ricalcolano su tutto G a ogni
  passo (O(|G|)); con G di 10^5 nodi e 10^6 passi servirà un aggiornamento
  incrementale lungo il cammino scelto.
- **Firma dei file in M2** (6): un'alterazione che conserva dimensione e data
  sfugge al controllo alla ripresa (non alla verifica finale).
- **Ripartenza lineare** (6): l'istantanea dimezza il tempo ma va caricata per
  intero; a 10^7 lavori servirebbe uno stato su disco consultato per pezzi
  (per esempio un indice per nodo), e un `stat` per certificato andrebbe
  sostituito da un controllo a campione con il controllo completo periodico.
- **Obiettivo difficile non chiuso**: su l2 nessuna configurazione ha deciso un
  figlio della radice in 15 minuti; il vantaggio di pn lì è misurato come lavoro
  fatto e disco, non come tempo di chiusura.
- **Nodo condiviso** nei job 36619 e 36621 (carico 11–27 di un altro utente):
  tempi assoluti pessimisti; i confronti sono stati fatti nello stesso job, uno
  dopo l'altro.
- **`esporta --pacchi` a gestore acceso** può copiare una cartella di un lavoro
  a metà dell'impacchettamento: farlo a gestore fermo.
- **Riuso fra obiettivi** (un PERDE per G_Y come uscita di un NON_PERDE per
  G_X) non implementato (§7).
