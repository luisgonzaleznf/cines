package perfil

import (
	"strings"
	"testing"

	"github.com/mugar123/cines/internal/planes"
)

// Synthetic export, including remakes and missing metadata. The URI is
// deliberately unnecessary: the two providers have separate ID namespaces.
func TestWatchlistLocalMatches(t *testing.T) {
	const csv = `Name,Year
Cold Harbour,2025
The Return,1950
The Return,2023
Drácula 2000,2000
Drácula,2000
The Last Orbit,2026
Tarde de otoño,2019
Las niñas,2020
Noche: sin fin,2020
Le cœur,2017
青い空,2011
Los días,1990
Luz,1980
Luz,2010
Monte,2024
Mar,2025
The Island,2004
Mirage,2009
Les amis,2018
Waves,2026
North,2024
South,2020
East,2019
West,2018
Silent Day,2022
Spring,
Summer,2020
Autumn,
Winter,
Home,2000
Home,2000
Blade Runner 2049,2017
1984,1984
Nadie,2015
La espera,2024
`
	aliases := map[string]string{
		AliasKey("Cold Harbour (2025)"): "Puerto frío (2026)",
		AliasKey("The Return"):          "El regreso",
		AliasKey("The Return (2023)"):   "La vuelta",
		AliasKey("Drácula (2000)"):      "Conde",
		AliasKey("Drácula 2000"):        "Vampiro",
		AliasKey("The Last Orbit"):      "La última órbita",
		AliasKey("The Island (2004)"):   "cartelera:1234",
		AliasKey("Mirage"):              "Espejismo",
		AliasKey("Les amis"):            "Los amigos",
		AliasKey("Waves"):               "Olas",
		AliasKey("Autumn"):              "Otoño (2012)",
		AliasKey("Winter"):              "cartelera:2222",
		AliasKey("La espera"):           "Monte",
	}
	films, err := parseCSV(strings.NewReader(csv), aliases)
	if err != nil || len(films) != 35 {
		t.Fatal(len(films), err)
	}
	match := (planes.Watchlist{Films: films}).Matcher()
	for _, tc := range []struct {
		title, original string
		year, id        int
		want            bool
	}{
		{"Puerto frío", "", 2026, 1, true},
		{"Puerto frío", "", 2025, 1, false},
		{"Cold Harbour", "", 2025, 1, true},
		{"Cold Harbour", "", 2026, 1, false},
		{"The Return", "", 1950, 2, true},
		{"El regreso", "", 1950, 2, false},
		{"La vuelta", "", 2023, 3, true},
		{"La vuelta", "", 1950, 3, false},
		{"Conde", "", 2000, 4, true},
		{"Vampiro", "", 2000, 5, true},
		{"La última órbita", "", 2026, 6, true},
		{"Otra", "The Last Orbit", 2026, 6, true},
		{"TARDE DE OTONO", "", 2019, 7, true},
		{"Las niñas 2", "", 2020, 8, false},
		{"Noche - sin fin", "", 2020, 9, true},
		{"Título local", "Le cœur", 2017, 10, true},
		{"青い空", "", 2011, 11, true},
		{"Los días", "", 1991, 12, false},
		{"Luz", "", 1980, 13, true},
		{"Luz", "", 2010, 14, true},
		{"Luz", "", 0, 15, false},
		{"Monte", "", 2024, 16, false},
		{"Mar", "", 2025, 17, true},
		{"Isla", "", 0, 1234, true},
		{"The Island", "", 2004, 18, false},
		{"Espejismo", "", 2009, 19, true},
		{"Los amigos", "", 2018, 20, true},
		{"Olas", "", 2027, 21, false},
		{"North", "", 2024, 22, true},
		{"South", "", 2020, 23, true},
		{"East", "", 2019, 24, true},
		{"West", "", 2018, 25, true},
		{"Silent", "", 2022, 26, false},
		{"Spring", "", 2024, 27, false},
		{"Summer", "", 0, 28, false},
		{"Otoño", "", 2012, 29, true},
		{"Invierno", "", 0, 2222, true},
		{"Home", "", 2000, 30, false},
		{"Blade Runner 2049", "", 2017, 31, true},
		{"1984", "", 1984, 32, true},
		{"Nadie", "", 2015, 33, true},
		{"La espera", "", 2024, 34, true},
	} {
		show := planes.Listing{Title: tc.title, Original: tc.original, Year: tc.year, FilmID: tc.id}
		if match(show) != tc.want {
			t.Errorf("%+v: want %v", show, tc.want)
		}
	}
}

func TestAliasValidation(t *testing.T) {
	for _, target := range []string{"", "!", "cartelera:", "cartelera:0", "Cartelera:-1", "cartelera:+2", "cartelera:1.2", "cartelera:a", "cartelera:99999999999999999999999999"} {
		if ValidateAlias(target) == nil {
			t.Errorf("accepted %q", target)
		}
	}
	if _, err := parseCSV(strings.NewReader("Name,Year\nFoo,2022"), map[string]string{"foo": "cartelera:bad"}); err == nil {
		t.Error("invalid ID in configuration silently accepted")
	}
}
