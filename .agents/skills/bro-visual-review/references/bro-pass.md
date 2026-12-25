# Protokół redakcyjny `bro-model` dla `unpolar-performance`

Celem tej strony jest **zrozumienie designu, architektury i fizyki wydajności**,
nie kopiowanie lakonicznych ADR-ów ani wrzucanie fragmentów kodu do prozy.

## 1. Jak stosować `bro-model` (bez utraty głębi inżynierskiej)

`bro-model` (`disable-model-invocation: false`) upraszcza język z żargonu na
zrozumiałą mowę ludzką. W `unpolar-performance` łączymy go z głębią techniczną
przez **odwrócenie kolejności**:

1. **Najpierw intuicja (0 żargonu):** wytłumacz w 2–4 krótkich zdaniach, jaki
   konkretny problem rozwiązujemy na telefonie albo Macu i jak mechanizm działa
   przyczynowo-skutkowo.
2. **Potem prawdziwa etykieta:** przypnij dokładny termin ML/systemowy
   (`KV cache`, `mmap`, `prefill`, `Statyczna Arena`, `TCB`, `Roofline`,
   `Jetsam`, `XPC`), bo właściciel uczy się tej dziedziny i chce znać prawdziwe
   nazwy — nie sztuczne analogie.
3. **Potem dowód i decyzja:** pokaż twardą liczbę (ograniczenie + pomiar +
   zapas `headroom`), najsilniejszą odrzuconą alternatywę i jej powód porażki,
   zachowanie po przekroczeniu (*fail-open* / bramka CI) oraz link do źródła
   blisko metalu w `unpolar-inference` lub `unpolar-architecture`.

## 2. Reguły poprawnej polszczyzny technicznej

- **Długość zdania:** cel 15–22 słowa; tnij wszystko powyżej ~28 słów.
- **Akapit:** jedna myśl, maks. 3–4 zdania.
- **Strona czynna:** „Silnik dzieli ocenę na dwa grafy” zamiast „Ocena jest
  dzielona przez silnik na dwa grafy”.
- **Naturalna odmiana zapożyczeń:** `cache'u`, `crate'a`, `handlerze`,
  `prefillu`, `threadpoolu`, `tokenizera`. Unikaj niezgrabnych kalek
  (np. „przepakowywacz”).
- **Liczby i jednostki:** polski przecinek dziesiętny (`107,89`), wąska spacja
  nierozdzielająca `&#8239;` w tysiącach i przed jednostką (`1&#8239;024`,
  `124&#8239;MiB`, `5&#8239;000&#8239;ms`), wyłącznie binarne `MiB` dla RAM i
  plików modelu (chyba że cytujesz historyczny rekord w `MB`).
- **Separacja stanu obecnego i historii:** sekcja opisuje, co obowiązuje *dziś*.
  Wycofane warianty i stare eksperymenty trafiają do osobnego bloku lub tabeli
  „Co odrzuciliśmy”, nigdy w podwójnych nawiasach z datami w środku definicji.
- **Zero zrzutów kodu w prozie:** nazwy pól YAML i symbole `snake_case`
  (`incremental_load_reservation_bytes`, `ggml_backend_sched_reserve`) należą do
  tabel kontraktów lub `<p class="sources">`, nie do głównego akapitu.

## 3. 5-punktowa checklista przed `make check`

1. **Test pierwszego zdania:** czy inżynier, który nie pamięta naszych numerów
   ADR, zrozumie pierwszy akapit bez klikania żadnego linku?
2. **Test nawiasów:** czy w prozie są podwójne nawiasy albo wtrącenia datowe?
   Jeśli tak — rozbij na osobne zdanie, tabelę albo `<p class="sources">`.
3. **Test `snake_case` i ID:** czy w narracyjnym zdaniu są `> 2` identyfikatory
   (`ADR-*`, `PERF-*`, karty) lub `> 2` surowe nazwy pól? Przenieś je do źródeł.
4. **Test wizualny:** czy akapit opisuje układ pamięci, granice procesów,
   kolejność kroków albo porównanie dwóch architektur? Jeśli tak — narysuj
   monochromatyczny diagram SVG.
5. **Test uczciwości:** czy każda liczba zachowała swój tag (`zmierzone` /
   `decyzja` / `założenie`) i 100% zgodność z `unpolar-inference` oraz
   `unpolar-architecture`?
