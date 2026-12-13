# The original Italian texts

The project was developed in Italian and this repository is in English. This folder holds the two Italian texts whose
exact bytes matter, for anyone who wants to check the digest recorded in the certificates.

| file | why its exact text matters | English version |
|---|---|---|
| [`REGOLE.md`](REGOLE.md) | the normative rules of the game: the SHA-256 digest of this file is written in every certificate | [`../RULES.md`](../RULES.md) |
| [`CERTIFICATI.md`](CERTIFICATI.md) | the original specification of the certificates: the test corpus in `corpus/certificati/` was extracted from its section 8 | [`../CERTIFICATE_SPEC.md`](../CERTIFICATE_SPEC.md) |

## Check the digest of the rules

```sh
sha256sum docs/italian/REGOLE.md
# 8bfb2ad7694d4a3da4609365c09ba0e59f81e6d33446441995b07724da88d73f
```

It must equal the value on the line `regole` at the top of the two principal certificates (and the one printed by
`dama_verify impronta-regole`). The digest is taken on the file with LF line endings, as git stores it here.

## The copies in `docs/`

`docs/REGOLE.md` and `docs/CERTIFICATI.md` are the same two files, byte for byte. They have to exist there too, because
parts of the project that are frozen read them from that place: the checker (`verify/`) the first, when it is compiled;
the reference implementation (`ref/`) the second, in its self-test. The automatic tests of this repository check that the
copies are identical.

## Check the test corpus

```sh
python3 ref/estrai_corpus.py --controlla
```

It repeats the extraction of the corpus from `CERTIFICATI.md` and compares the result with `corpus/certificati/`.
