# docs/worklog/BOOK_AS_GUIDE.md, part 4, second run: the targets that close (_libro_carico/bersagli2.txt),
# no pruning (so that jobs outside the final proof can be counted), four variants on L20_4_B
# (base, senzaseme = hints without seed lines, libro = seed lines 6, semplifica = seed lines and
# --libro-semplifica 40), three on the others.
export LIBRO_LISTA=_libro_carico/bersagli2.txt LIBRO_COMPATTA=
LIBRO_SOLO=L20_4_B LIBRO_VARIANTI="base senzaseme libro semplifica" source tools/libro/cluster/libro_02_gestore.sh
LIBRO_SOLO="L20_4_W L20_5_B L20_7_B" LIBRO_VARIANTI="base senzaseme libro" source tools/libro/cluster/libro_02_gestore.sh
