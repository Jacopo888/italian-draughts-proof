/* egdb_finto.c -- FAKE egdb64.dll for the tests of kr_ospite.c (see kr_finto.c). */
__declspec(dllexport) int egdb_finto(void) { return 42; }
