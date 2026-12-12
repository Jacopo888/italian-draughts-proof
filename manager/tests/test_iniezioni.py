"""Misbehaving workers (RISOLUTORE 11.5 second point; M1).

The worker is tests/lavoratore_iniettato.py around the real dama_solver; the
damage hits only the jobs of one node N, a child of the root.  The root (Black
to move, goal White) needs every child, so N cannot be bypassed.

  certificato_corrotto  well-formed outputs, certificate missing a record:
                        VERIFICA NON_VALIDO, ALLARME certificato_non_valido,
                        no fact, the node is blocked (no automatic retry), IGNOTO
  esito_errato          outcome line flipped (hash recomputed): the checker
                        refuses the request (E_TIPO_ERRATO), as above
  troncato              certificate cut: ALLARME esito_non_valido, ESITO ERRORE
  esito_troncato        esito.txt cut: as above
  file_parziali         esito.txt and figli.txt missing, a .tmp left: as above
  codice3               exit code 3: as above
  muori                 the worker is killed every time: max_interruzioni
                        ALLARME lavoro_interrotto, then ESITO ERRORE
  (none)                the same configuration without damage ends NON_PERDE
In every case: exit code 4 (IGNOTO) with N listed as `bloccato` in
rapporto.txt, or 0 for the undamaged run; no FATTO cites a refused certificate.
"""

import os
import shutil
import stat
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comune import (QUI, SOLVER, VERIFY, Cartella, Rapporto, crea, esegui_fino_alla_fine,  # noqa: E402
                    rapporto, stato_finale, verifica_altrove)

from gestore.registro import rileggi  # noqa: E402

R = Rapporto("iniezioni")
FEN = "B:W22,K14:B5,9"
OPZIONI = ["--fen", FEN, "--obiettivo", "W", "--modo", "certo", "--profondita", "1", "--budget", "100000",
           "--tentativi", "1"]
ATTESI = {
    "certificato_corrotto": ("certificato_non_valido", None),
    "esito_errato": ("certificato_non_valido", "E_TIPO_ERRATO"),
    "troncato": ("esito_non_valido", None),
    "esito_troncato": ("esito_non_valido", None),
    "file_parziali": ("esito_non_valido", None),
    "codice3": ("esito_non_valido", None),
    "muori": ("lavoro_interrotto", None),
}


def main():
    with Cartella("iniezioni") as base:
        lav = os.path.join(base, "lavoratore_iniettato.py")
        shutil.copy(os.path.join(QUI, "lavoratore_iniettato.py"), lav)
        os.chmod(lav, os.stat(lav).st_mode | stat.S_IXUSR)
        figli = subprocess.run([VERIFY, "succ", FEN], capture_output=True, text=True, check=True).stdout.split()
        bersaglio = figli[0]
        os.environ["DAMA_SOLVER_VERO"] = SOLVER  # also for `crea` (classifica through the wrapper)
        env0 = {"DAMA_SOLVER_VERO": SOLVER, "DAMA_INIEZIONE_NODO": bersaglio}
        # A valid certificate of a recycled by b, after a has already been
        # checked. The root requires both; b is actually lost for White.
        grafo = os.path.join(base, "riuso.grafo")
        with open(grafo, "w") as f:
            f.write("GRAFO 1\nnodo r B -> a b\nnodo a W -> t\nnodo b W -> f\n"
                    "nodo t B ->\nnodo f W ->\nfine\n")
        riferimento = os.path.join(base, "cert_a")
        p = subprocess.run([SOLVER, "risolvi", "--grafo", grafo, "--radice", "a", "--obiettivo", "W",
                            "--modo", "certo", "--max-espansioni", "100", "--uscita", riferimento],
                           capture_output=True, text=True)
        if p.returncode != 0:
            raise RuntimeError("certificato del riproduttore: " + p.stderr)
        stato = os.path.join(base, "riuso")
        crea(stato, "--grafo", grafo, "--radice", "r", "--obiettivo", "W", "--modo", "certo",
             "--profondita", "1", "--budget", "100", "--tentativi", "1", risolutore=lav)
        env = dict(env0, DAMA_INIEZIONE="certificato_riusato", DAMA_INIEZIONE_NODO="b",
                   DAMA_INIEZIONE_CERTIFICATO=os.path.join(riferimento, "certificato.txt"))
        rc, _, err = esegui_fino_alla_fine(stato, env=env, extra=("--processi", "1"))
        from gestore.principale import carica_stato
        st, _ = carica_stato(stato)
        R.controlla(rc == 4, "riuso: atteso IGNOTO, codice %s: %s" % (rc, err[-300:]))
        R.controlla(not any(n == "b" and t == "NON_PERDE" for n, t, _ in st.fatti),
                    "riuso: falso FATTO per b con il certificato di a")
        R.controlla(any(a.startswith("certificato_richiesta_errata b ") for a in st.allarmi),
                    "riuso: manca l'allarme sulla richiesta")
        R.conta("iniezioni certificato_riusato")
        for modo in [""] + sorted(ATTESI):
            tag = modo or "senza_danni"
            stato = os.path.join(base, "s_" + tag)
            crea(stato, *OPZIONI, risolutore=lav)
            env = dict(env0, DAMA_INIEZIONE=modo)
            rc, out, err = esegui_fino_alla_fine(stato, env=env)
            e, sha = stato_finale(stato)
            voci = rileggi(stato)
            allarmi = [v.campi for v in voci if v.tipo == "ALLARME"]
            if not modo:
                R.controlla(rc == 0 and e == "NON_PERDE", "%s: %d %s %s" % (tag, rc, e, err.strip()[-300:]))
                R.controlla(not allarmi, "%s: allarmi inattesi %s" % (tag, allarmi))
                if e == "NON_PERDE":
                    R.controlla(verifica_altrove(stato, e, sha, os.path.join(base, "altrove")) == "VALIDO",
                                "%s: certificato finale" % tag)
                continue
            codice, dettaglio = ATTESI[modo]
            R.controlla(rc == 4 and e == "IGNOTO", "%s: codice %d esito %s: %s" % (tag, rc, e, err.strip()[-300:]))
            trovati = [a for a in allarmi if a[0] == codice]
            R.controlla(bool(trovati), "%s: manca ALLARME %s (allarmi: %s)" % (tag, codice, allarmi))
            if dettaglio:
                R.controlla(any(dettaglio in a for a in trovati), "%s: manca %s in %s" % (tag, dettaglio, trovati))
            if modo == "muori":
                R.controlla(len(trovati) == 3, "%s: %d interruzioni, attese 3" % (tag, len(trovati)))
            rif = rapporto(stato) or {"aperti": []}
            R.controlla(any(a.startswith(bersaglio + " situazione bloccato") for a in rif["aperti"]),
                        "%s: %s non bloccato: %s" % (tag, bersaglio, rif["aperti"]))
            rifiutati = {v.campi[0] for v in voci if v.tipo == "VERIFICA" and v.campi[1] != "VALIDO"}
            R.controlla(not any(v.campi[2] in rifiutati for v in voci if v.tipo == "FATTO"),
                        "%s: FATTO con un certificato rifiutato" % tag)
            R.controlla(not any(v.campi[0] == bersaglio for v in voci if v.tipo == "FATTO"),
                        "%s: fatto per il nodo danneggiato" % tag)
            # a restart does not retry a failed job
            n_lavori = sum(1 for v in voci if v.tipo == "LAVORO")
            rc2, _, _ = esegui_fino_alla_fine(stato, env=env)
            R.controlla(rc2 == 4 and sum(1 for v in rileggi(stato) if v.tipo == "LAVORO") == n_lavori,
                        "%s: la ripartenza riprova il lavoro fallito" % tag)
            R.conta("iniezioni %s" % modo)
    return R.fine()


if __name__ == "__main__":
    sys.exit(main())
