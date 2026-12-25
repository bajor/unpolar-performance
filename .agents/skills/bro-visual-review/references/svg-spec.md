# Specyfikacja monochromatycznych diagramów SVG (`unpolar-performance`)

Wszystkie diagramy koncepcyjne żyją jako osobne pliki `src/diagrams/<id>.svg`,
zarejestrowane w `data/diagrams.json` i wstawiane w `src/*.html` markerem
`<!-- diagram:<id> -->`. `scripts/build.py` wstrzykuje je inline (zero
zewnętrznych żądań sieciowych) i automatycznie prefiksuje wszystkie `id`
(`d-<id>-...`), więc wiele diagramów na jednej stronie nigdy nie koliduje.

## 1. Paleta *ink on paper* (100% monochromatyczna)

Dozwolone wyłącznie tokeny z `src/style.css` (identyczne w webie, druku B&W A4
i przy adnotacjach kolorowym Apple Pencilem):

| Token | Hex | Rola wizualna |
|---|---|---|
| `var(--ink)` | `#1c1b19` | główne obrysy, etykiety, strzałki, twarde ściany limitów (`3px`) |
| `var(--muted)` | `#6f6b64` | podpisy pomocnicze, etykiety krawędzi, legenda |
| `var(--faint)` | `#a9a49b` | osie, przerywane kontenery warstw, delikatne ramki |
| `var(--rule)` | `#e4e1da` | siatka, bloki usunięte / odrzucone (`.ghost`) |
| `var(--wash)` | `#f6f5f2` | procesy zewnętrzne, czyste strony `mmap` poza `phys_footprint` (`.wash`) |
| `var(--paper)` | `#ffffff` | tło strony i główne pudełka kontrolowanego kodu (`.box`) |

**Zakaz kolorów:** `scripts/check_site.py` odrzuca każdy atrybut `fill`/`stroke`
spoza tej palety (i `none` / `currentColor` / `url(#...)`).

## 2. Gramatyka wzorów i linii (znaczenie bez koloru)

- **Białe pudełko (`.box`):** nasz kontrolowany kod lub statyczna pamięć Areny.
- **Tło `wash` (`.wash`):** obszar izolowany, proces zewnętrzny lub czyste
  strony `mmap` (nie wliczane w `phys_footprint`).
- **Kreskowanie 45° (`url(#hatch)`):** pamięć wliczona w `phys_footprint` lub
  zmierzony koszt krytyczny.
- **Kropki (`url(#dots)`):** narzut zewnętrznego TCB (`ggml`/OS) lub szacunek.
- **Blok `.ghost` (`--rule` + obrys przerywany):** element usunięty w R2 albo
  odrzucona alternatywa.
- **Linia ciągła (`.edge`, `1.35px`):** obowiązkowy przepływ danych / ownership.
- **Linia przerywana (`.edge.dashed`):** ścieżka awaryjna, fallback, *fail-open*
  lub opcjonalna ścieżka R3.
- **Linia graniczna (`.boundary`):** granica procesu, sandboxa lub C ABI.
- **Ściana limitu (`.wall`, `3px`):** twardy sufit (`124 MiB`, `180 MiB`, `5 s`,
  `1 024` tokeny).

## 3. Geometria, typografia i budżet A4 PDF

- **`viewBox="0 0 700 H"`** bez atrybutów `width`/`height` w px na `<svg>`.
- **Sufit wysokości:** `H <= 440` (maks. pół strony A4, `break-inside: avoid-page`).
  - kompaktowy pasek / przepływ: `160–220`
  - standardowy schemat (mapa pamięci, oś czasu, Roofline, maszyna stanów): `250–340`
  - warstwy / porównanie R1 → R2: `350–420`
- **Bezpieczne marginesy:** `x in [20, 680]`, `y in [14, H - 14]` (ochrona przed
  ucinaniem przez Chromium `--print-to-pdf`).
- **Typografia:** `title` `13px`, `boxlabel` `11.5px`, `mono` `11px`,
  `edgelabel` / `sub` / `legend` `10.5px` (twarda podłoga: `>= 10.5px`).
- **Gęstość tekstu:** maks. 12–16 węzłów, cel `<= 75` słów (twardy limit `95` w
  `check_site.py`). Dłuższe wyjaśnienie należy do HTML i `<figcaption>`.
- **Legenda:** pasek na dole diagramu, gdy używasz `>= 2` stylów wypełnień lub
  linii.

## 4. Dostępność i podpis

- Na `<svg>`: `xmlns="http://www.w3.org/2000/svg"`, `role="img"`,
  `aria-labelledby="t d"`.
- Pierwsze dzieci `<svg>`: `<title id="t">...</title>` (≤ 80 znaków po polsku)
  oraz `<desc id="d">...</desc>` (2–3 zdania po polsku o zależnościach i
  kluczowych liczbach).
- W `data/diagrams.json`: `caption` mówi **jeden konkretny wniosek** (co widać
  na rysunku), nie wylicza pudełek.
