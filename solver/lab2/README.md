# solver/lab2: stime iniziali imparate (laboratorio 2)

Documento: `docs/LABORATORIO_2_STIME_IMPARATE.md`.

| File | Che cosa |
|---|---|
| `modello.txt` | il modello raccomandato (letto dal risolutore con `--lab2-modello`, da usare con `--lab2-tau 3/8`; = `candidati/c1l.txt`) |
| `candidati/` | i modelli provati sulla validazione (documento, sezione 7) |
| `addestramento.txt`, `validazione.txt` | le posizioni di addestramento e di validazione (mai le scale di prova) |
| `dati.py` | lettura delle righe di addestramento (`--lab2-dump`) e dei pacchi di `banco.py` |
| `modello.py` | valutazione esatta, a interi, di un file di modello (la stessa del risolutore) |
| `adatta.py` | adattamento del modello sulle righe (numpy, fuori dal risolutore) e diagnostica |
| `banco.py` | lavori singoli su un nodo del cluster, con o senza righe di addestramento, e tabelle per gradino |

## Opzioni del risolutore (tutte spente per definizione)

- `--lab2-modello <file>`: moltiplica i numeri iniziali del laboratorio 1 per i fattori del
  modello. Richiede `--lab-mobilita entrambi --lab-valutazione quiete`.
- `--lab2-tau a/b`: temperatura dei fattori (predefinita 1/1).
- `--lab2-dump <file>`, `--lab2-dump-gruppi G`: alla fine della ricerca scrive le righe di
  addestramento (non cambia la ricerca né i contatori).

## Formato del modello (`LAB2-MODELLO 1`)

Righe di testo, `#` per i commenti. Le caratteristiche sono quelle di `enum Lab2Feature`
(`solver/src/instance.hpp`), viste dal lato X dell'obiettivo. Per ogni tipo di nodo
(`1` = OR, X al tratto; `0` = AND) e per ogni uscita (`p`, `d`: log2 del fattore del numero
di prova e di confutazione, in 1/256; `z`: logit di «X non perde», in 1/256):

```
nf 27
lambda L                               # peso di -log2 P(X non perde) in 1/16 (0 = non usato)
sigmoide lo hi v_lo ... v_hi           # -log2 sigmoide(k/16) in 1/256, k = lo..hi
bias <nodo> <uscita> w
lineare <nodo> <uscita> <car.> w       # w * valore
tabella <nodo> <uscita> <car.> lo hi w_lo ... w_hi   # w[valore limitato a lo..hi]
coppia <nodo> <uscita> <a> lo hi <b> lo hi w...      # tabella a due indici (a esterno)
fine
```

Fattori applicati: `pn × 2^(τ·(c_p + λ·L(z))/256)`, `dn × 2^(τ·(c_d + λ·L(−z))/256)`, con
l'esponente arrotondato a 1/16 e una tabella di 16 valori a virgola fissa: solo aritmetica
intera, stesso risultato su ogni macchina.
